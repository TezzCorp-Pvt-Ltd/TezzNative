# Network and async runtime checks

For endpoint grants, concurrent downloads and WebSocket checks, see the
[T6 fixture guide](../TEZZ/tests/network_t6/README.md) and
[tested target matrix](TEZX_T6_NETWORKING.md#evidence).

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

The [peer runner](../benchmarks/interop/network_peers.py) exercises bytecode,
IR and native programs against loopback peers including Python h2 4.4.1 and
aioquic 1.9.3. Windows tests used extracted MSIs. The Intel PC ran x86 and
x64 Windows clients and x64 Linux under WSL. The ARM64 PC ran Windows and
Linux under WSL. Counts are successful test reports, including any successful
rerun of an affected suite exactly once. A report may exercise several
exchanges. The five targets account for 1,533 reports.

| Check | Windows ARM64 | Windows x64 | Windows x86 | Linux ARM64 | Linux x64 |
| --- | ---: | ---: | ---: | ---: | ---: |
| HTTP/1.1 streaming and HTTPS | 6 | 6 | 6 | 6 | 6 |
| HTTP/2 and HTTP/3 clients and sessions | 75 | 75 | 75 | 75 | 75 |
| Listeners and request, response and client streaming | 63 | 63 | 63 | 63 | 63 |
| WebSocket peers, streaming and versioned clients | 102 | 102 | 102 | 102 | 102 |
| TLS policy | 63 | 63 | 63 | 57 | 57 |
| **Total** | **309** | **309** | **309** | **303** | **303** |

The new Windows x86 installer passed 309 reports on the Intel PC. This
replaces the previous 96-report client subset. The same x86 binaries
also ran under Windows ARM64 emulation. That repeat is excluded from
the total. The other four columns retain their earlier measurements.

The [Windows trust fixture](TLS.md#one-self-signed-endpoint-on-windows)
runs all 39 formerly skipped checks and six additional rejection cases.
The process trusts one generated self-signed endpoint for positive tests.
It also rejects a wrong name, IP address, certificate or independent pin.
The untrusted case runs with default system validation.

The 75 versioned client reports include 18 recovery cases per target.
After a rejected public key pin, a response beyond the size limit or a
timeout, the client checks the error, frees the response and submits an
asynchronous request to a second endpoint using the same session. It
checks the protocol, status and all four binary payload bytes. This is
an explicit retry. Applications still decide whether replay is safe.

The Phase 3 review reconciled the eleven suite counts for each target.
The two available full Windows log sets (ARM64 and x86 under emulation)
also passed a case-by-case audit. Twenty altered copies failed the audit
after a report was removed, duplicated, skipped or marked failed.
Historical results for other targets use the recorded suite summaries.

Full Windows and Linux runs now check the minimum case count per backend,
required TLS identity cases and each recovery mode. To audit an existing
directory of eleven detailed logs, use the target OS that produced them.
The audit reads logs only. A partial run cannot establish a full pass.

```sh
python benchmarks/interop/network_peers.py --audit-logs windows --out build/verification/peers
```

During concurrent testing an ARM64 Linux HTTP/2 peer saw no streams and a
Windows ARM64 native WebSocket client timed out. The test listeners now
allow process startup separately from connected I/O. Both affected suites
passed on rerun. The underlying cause of those first failures is unconfirmed.

### Provider packaging

The Windows x86 release uses curl 8.24.0, OpenSSL 4.1.1, nghttp2 1.71.0,
ngtcp2 1.26.0, nghttp3 1.19.0 and zlib 1.4. It includes TLS listeners,
WebSocket compression and HTTP/2 and HTTP/3 clients and listeners.
Deploy the DLLs that `buildexe` places beside the application. The native
client tests compare the deployed DLL hashes with the SDK copies.

The [x86 release script](../tools/release/build_windows_x86_network.ps1)
verifies each source archive and provider package against a pinned SHA-256.
Use an x86-targeted Visual Studio developer shell with CMake, Ninja, LLVM,
curl, a tar supporting zstd and xz, and the MSI toolchain. Supply a fresh
work directory and an x86 build of `tezzc.exe`, `tnrt.dll` and `tzcpu.dll`.
Use `-Offline` with a populated archive cache and WiX already installed.

```powershell
./tools/release/build_windows_x86_network.ps1 -NativeDir TEZZC/bin -WorkDir build/win32-release
```

After extracting the MSI, run the payload test below with `$sdk` pointing
to the directory containing `sdk-manifest.json`. Use `--previous` with an
older extracted SDK for a compatibility check. The test verified the
416-file and 436-file packages, detected both protocols with only Windows
on PATH, and rejected 19 incomplete copies with updated checksum lists.
Intel also passed same-version replacement, forced rollback, missing-file
repair and uninstall.

```powershell
python benchmarks/interop/windows_network_payload.py --sdk $sdk
```

The tested Linux bundles used curl 8.23.0, OpenSSL 3.5.5, nghttp2 1.68.0,
ngtcp2 1.16.0 and nghttp3 1.12.0. Ubuntu's system curl 8.18.0 lacked HTTP/3.
On Intel Linux, copying the curl build artifact before installation left
its dependency search path unset. The native client reported no provider.
Using the installed shared library with `$ORIGIN` and the matching sidecars
passed all 303 reports. The bundled-client check drops loader overrides and
compares the deployed curl and QUIC libraries with their source hashes.

### Windows x86 imports and network records

The semantic checker and PE32 emitter share 962 generated C signatures.
Previously 227 fixed import targets lacked an x86 signature. All 525 fixed
mappings, 154 dynamic runtime imports and 91 dynamic CPU imports now have
signatures. The Windows export checks cover all three architectures and
compare 51 socket signatures with C declarations. The x86 test builds and
runs `net.http_versions()` and rejects an unknown ABI before writing a PE.
Calling the capability query does not install a provider.

TezzNative reserves eight bytes per pointer in these records. On x86 the
C WebSocket options previously read the subprotocol four bytes too early.
The runtime now aligns HTTP and WebSocket fields and checks record sizes
during compilation. The peer verifies the origin and subprotocol on the
wire. A [separate regression](../TEZZ/tests/regression/runtime/abi_double.tn)
exercises repeated used and discarded floating-point returns on x86.

A native x86 streaming upload failed on both PCs. The listener supplied
a null body and length -1, but the high four bytes of the pointer slot
contained unspecified data. The provider now clears the whole record
before assigning fields. The [upload fixture](../TEZZ/tests/regression/net/support/http_request_stream.tn)
checks the null body, relays 98,308 binary bytes and exercises cancellation
over both protocols in bytecode, IR and native modes.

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
Use `--cpu-library` for the complete export inventory. The peer runner needs
OpenSSL for certificate generation and the Python h2, aioquic and websockets
packages. Set `$sdk` to the extracted SDK root. Only use `--client-tls-only`
for legacy SDKs lacking the external providers. Use `--x86-compiler` only
for a matching PE32 compiler.

```powershell
python benchmarks/interop/native_signatures.py
python benchmarks/interop/runtime_exports.py --library "$sdk/bin/tnrt.dll" --cpu-library "$sdk/bin/tzcpu.dll" --out build/verification/exports.json
python benchmarks/interop/network_peers.py --sdk $sdk --out build/verification/peers
```
