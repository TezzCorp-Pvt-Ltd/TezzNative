# Network and async runtime checks

## Using an OS-assigned port

Pass zero as the port when binding a TCP listener or UDP socket. Query the
bound socket before connecting a client. This avoids racing another process
between picking a candidate port and binding it.

```tn
import "net"

fn main() -> int:
    let listener = net.http_server_listen("127.0.0.1", 0, 4)
    if listener < 0: ret 1
    defer net.close(listener)
    let port = net.local_port(listener)
    if port <= 0: ret 2
    say port
    ret 0
```

`net.local_port` borrows the socket and returns a host-order port for IPv4
and IPv6. A local address lookup failure returns -1. A socket without an
assigned port can report zero. The caller still owns and closes the socket.
Use the matching compiler, library and runtime together. An older `tnrt`
does not export `tn_net_local_port`.

## Listener ownership

`net.tcp_listen`, `net.http_server_listen` and `net.udp_bind` reject a
second live bind of the same kind to the same loopback address and port.
Check for a negative return value before accepting traffic. Close every
successful socket. The OS can delay rebinding a recently closed TCP port.

On Windows these helpers request exclusive address use before binding.
The development server uses the same TCP helper. Linux retains TCP
address reuse for restarts and leaves UDP reuse off. For applications
that intentionally share an endpoint, create a raw socket and call
`net.set_reuse_address(socket, 1)` **before** `net.bind`. Platform rules
still apply. Setting the option on an exclusive listener can fail.

The [ownership fixture](../TEZZ/tests/regression/net/listener_ownership.tn)
tries the competing bind and then checks a byte received by the original
socket on both `127.0.0.1` and `::1`. It covers matching address families
and explicit loopback addresses. Wildcard and dual-stack overlap depend
on OS policy.

## Reading one HTTP request

`net.http_read_request(sock, max_bytes)` now returns null on an incomplete
header or body. Code that previously examined partial results should close
the connection on null or use a stream reader for incremental processing.
For a bounded wait, check that `net.set_blocking(sock, 0)` succeeds before
calling `net.http_read_request_timeout(sock, max_bytes, timeout_ms)`.

- A positive timeout gives the whole request one monotonic time budget.
  Zero polls for available data. Negative values and values above 2147483647
  are invalid. The blocking API still follows the socket's blocking policy.
- The byte limit includes the headers and wire framing. A nonpositive limit
  selects 65536 bytes. The reader rejects limits above 2147483647.
- The reader accepts complete content-length bodies and complete chunked
  transfers. Conflicting lengths, decimal overflow, combining a length with
  transfer encoding and unsupported transfer encodings return null.
- Free the returned text once. A null result can also mean timeout, allocation
  failure or a read error. The socket remains caller-owned. Header lookup
  stops at the blank line even if the body contains header-like text.
- This helper handles one text request. It preserves the chunk framing and
  can discard additional bytes received with the request. Use the streaming
  APIs for binary bodies. Do not use the helper for pipelined requests.

The [boundary fixture](../TEZZ/tests/conformance/native/http_request_boundaries.tn)
shows both modes, including a client that leaves an incomplete request open.

## Native stress results on 14 December 2026

Each cell in the middle column counts launches of **each** of four fixtures,
summed over one worker, two workers and the default worker pool. The runner
uses two concurrent processes and records failures without retrying.

| Target | Launches per fixture | Total passed | Failed |
| --- | ---: | ---: | ---: |
| Windows ARM64 | 300 | 1,200 | 0 |
| Windows x64 on Intel | 45 | 180 | 0 |
| Windows x86 on Intel | 45 | 180 | 0 |
| Linux ARM64 under WSL | 300 | 1,200 | 0 |
| Linux x64 under WSL on Intel | 60 | 240 | 0 |
| **Total** | **750** | **3,000** | **0** |

The four programs exercise an async HTTP exchange, HTTP framing, reactor
suspension and cancellation, and [contended shutdown](../TEZZ/tests/conformance/native/async_contention.tn).
Each contention run joins 48 typed futures in reverse order and checks 48
async methods. Of those methods, 32 return values, eight receive explicit
cancellation and eight are cancelled by shutdown. Each method must enter
and clean up once. The test checks the cancellation result, zero pending
tasks and workers, and repeat shutdown. These are native runtime results.
They do not establish general scheduler fairness. A forced duplicate
bind reproduced the [earlier Windows HTTP error code](LANGUAGE_STABILITY.md#async-http-stress-checks).

### Follow-up after the listener change

| Target | Async HTTP | Listener ownership | Other three fixtures | Failures |
| --- | ---: | ---: | ---: | ---: |
| Windows ARM64 | 300 | 300 | 0 | 0 |
| Windows x64 | 45 | 45 | 135 | 0 |
| Windows x86 | 45 | 45 | 135 | 0 |
| Linux ARM64 under WSL | 300 | 300 | 0 | 0 |
| Linux x64 under WSL | 300 | 300 | 0 | 0 |
| **Total** | **990** | **990** | **270** | **0** |

These 2,250 launches are separate from the earlier four-fixture run.
A zero in the third workload column means that group was omitted.

## Interoperability and packaging

The [peer tests](../TEZZ/tests/regression/net/) exercise bytecode, IR and
native programs against independent HTTP and WebSocket peers, including
Python h2 4.4.1 and aioquic 1.9.3. Counts below are passing cases printed
by the indicated scripts. The separate TLS row lists skips explicitly.

| Check | Windows ARM64 | Windows x64 on ARM64 | Linux ARM64 under WSL |
| --- | ---: | ---: | ---: |
| HTTP/1.1 streaming and TLS | 6 | 6 | 6 |
| HTTP/2 and HTTP/3 clients and sessions | 57 | 57 | 57 |
| Listeners, request, response and client streaming | 63 | 63 | 63 |
| WebSocket peers, streaming and versioned clients | 96 | 96 | 102 |
| Separate TLS policy suite | 18 passed, 39 skipped | Not run | 57 passed |

The Windows x64 peer run used the extracted MSI under emulation. The
WebSocket test initially picked up the checkout's ARM64 runtime. Its
`--sdk` option now selects the same SDK as the compiler. Windows skips
the isolated OpenSSL trust cases to leave system trust unchanged. Linux
x64 under WSL separately passed all 57 TLS policy cases. Linux also ran
the WebSocket client against a peer with an isolated trusted certificate.

The Windows provider includes curl 8.23.0. Ubuntu's system curl 8.18.0
reported HTTP/2 only and failed the HTTP/3 client check. Repeating the
same test with the project's Linux curl 8.23.0, OpenSSL 3.5.5, nghttp2
1.68.0, ngtcp2 1.16.0 and nghttp3 1.12.0 passed. Check the actual provider
when deploying. A successful listener test alone cannot verify client support.

The export check found all 525 fixed import mappings on all five targets,
including the 17 generated NPU names. It compares 51 socket and TLS calling
conventions with C declarations and checks all 355 x86 ABI entries against
the corresponding runtime and CPU exports. Of the fixed import targets,
227 lack an x86 signature.
For example, a native x86 build using `net.http_versions()` produced a
diagnostic and no executable. An exported symbol alone does not establish
device support, a matching ABI or working behavior. The
[follow-up inventory](RUNTIME_DEVICE_CHECKS.md) covers 154 prefix-mapped
runtime externs and 91 CPU externs from the standard library. Complete
target and provider rejection coverage remains open.

## Reproduce

Use a matching compiler and runtime. The runner defaults to all five
fixtures. For the follow-up use `--runs 15` on Intel Windows. On ARM64
and Intel Linux use `--runs 100 --cases async_http_request listener_ownership`.
Intel Linux used `--parallel 4`. For a separate SDK pass its root with `--sdk`.

```powershell
python benchmarks/interop/async_runtime.py --compiler TEZZC/tezzc.exe --runs 100 --out build/verification/async
python benchmarks/interop/runtime_exports.py --library TEZZC/bin/tnrt.dll --out build/verification/exports.json
```

The export check uses `llvm-readobj` on Windows and `nm -D` on Linux.
Add `--x86-compiler <path-to-x86-tezzc.exe>` for the negative PE build.
For a Windows SDK containing its providers in `bin`, set `$sdk` to the
installation root and run the following with the Python peer dependencies
available.

```powershell
python TEZZ/tests/regression/net/check_http_versions.py --sdk $sdk --compiler "$sdk/bin/tezzc.exe" --require-bundled --out build/verification/http-versions
python TEZZ/tests/regression/net/check_websocket.py --sdk $sdk --compiler "$sdk/bin/tezzc.exe" --out build/verification/websocket
```
