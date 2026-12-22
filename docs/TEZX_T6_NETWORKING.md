# T6 networking and streaming

**21 December 2026 · Verified for the bounded SDK profile.** The portable
contracts run on x86-64 PE, ELF and the unchanged TEZX guest. Live network
tests used hosted loopback servers on Windows and Linux. Build 100 remains
on hold. There was no Dell deployment or physical SSH or Wi-Fi measurement.

See the [phase plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t6-networking-and-streaming),
[network runtime checks](NETWORK_RUNTIME_CHECKS.md), [TLS guide](TLS.md)
and [T5 stream contract](TEZX_T5_IO.md).

## What callers can use

| Component | Contract |
| --- | --- |
| [core.endpoints](../TEZZ/lib/core/endpoints.tn) | Parses ASCII host names and typed IPv4 and IPv6 literals. A trusted owner controls up to four exact grants. A revoked token stays invalid after slot reuse. Offline targets deny access. Private preview permits a single HTTPS resource on port 443 per owner, without redirects, general DNS or raw sockets. |
| [net.connector](../TEZZ/lib/net/connector.tn) | Hosted resolution returns up to eight distinct numeric peers. TCP retries failed dials within the remaining budget. UDP uses the first peer. The connector checks policy identity, owner, protocol and endpoint. |
| [core.response](../TEZZ/lib/core/response.tn) | Incremental HTTP/1.1 decoder with explicit input consumption, output backpressure and EOF. Bounds include a 2 KiB line, 16 KiB aggregate header and trailer budget and 128-byte ETag. |
| [core.download](../TEZZ/lib/core/download.tn) | Streams bounded GET responses. Requires a framed body and identity content coding. Up to three same-origin redirects require independently granted destinations. Both grants remain live through publication. |
| [net.fetch](../TEZZ/lib/net/fetch.tn) | Scoped hosted queue with one interactive and one bulk request. HTTP and HTTPS reauthorize resolution and dials. TLS connects to the selected numeric address and authenticates the original authority. Only a failed TCP dial can try another address. |
| [net.browser_download](../TEZZ/lib/net/browser_download.tn) | Stages bytes through a T5 picked writer. A caller-supplied verifier checks each piece and a final zero-length call. Only a completed, verified file with live grants can be published. Use the return value of `save` for file success. `FetchStats.result` describes the transfer alone. |
| [core.websocket](../TEZZ/lib/core/websocket.tn) and [net.granted_ws](../TEZZ/lib/net/granted_ws.tn) | Portable frame reader and masked encoder plus a scoped hosted WS/WSS client. Covers fragmentation, UTF-8, ping, close, cancellation, revocation and deadlines. The client rejects redirects. |

Import the individual modules. Keep policy issuance with the trusted
provider. Hosted code with direct access to native imports must be trusted.
Build 100 continues to enforce its existing `os.net` policy. General socket
and TLS services for the guest require OS integration. HTTP/2, HTTP/3,
compression and an unrestricted browser engine are outside this profile.

## Transfer and timing contract

On interruption after receiving part of the body, one continuation is possible
if the original response supplied a strong ETag and a known total. The client
sends `Range` and `If-Range`. Before appending, it requires a 206 with the
same strong ETag, exact offset, final byte and total. Changed validators,
a fresh 200, ambiguous framing or a second interruption abort the stage.
This supports continuation within one transaction. It does not persist a
resume ticket across restarts.

One worker owns the queue and its policy. Enqueue one request of each class,
use `ready` to choose the next ticket, then `step` with the corresponding
sink. Consume borrowed bytes before returning. A turn opens a connection
or reads up to 4 KiB with a receive wait capped at 4 ms. Use `cancel`
between turns. A terminal ticket occupies its slot until `collect`. Scope
exit releases live transports. The synchronous file helper runs on a worker.

`FetchStats` exposes queue delay, cumulative resolution, TCP and TLS time,
first byte and completion in monotonic nanoseconds, plus bytes, HTTP status,
attempts, dials, redirects, retries and TLS error. First byte and completion
are elapsed from enqueue. Do not sum them with the component durations.
The receive wait is not a bound on a whole turn. Platform DNS can block
past the deadline. Connect, TLS negotiation, request writes and a slow sink
can delay a peer. Keep these operations off the GUI thread.

## Evidence

| Check | Observed result |
| --- | --- |
| [T6 differential gate](../TEZZ/tests/network_t6/check.py) | 15 programs, 456 checks passed, 26 guest executions. Thirteen portable programs ran in the guest in default and combined modes. Two hosted transport programs exercised IPv4 and IPv6 TCP and UDP. |
| [HTTP and HTTPS](../TEZZ/tests/network_t6/host/check.py) | 28 cases per Windows build and 26 per WSL build. Fragmentation, short writes, redirects, disconnect and resume, content validation, cancellation, revocation, malformed framing, slow responses, stalled TLS and certificate rejection. |
| [WS and WSS](../TEZZ/tests/network_t6/ws_host/check.py) | 23 cases per build on each host. Includes malformed and fragmented messages, a slow peer, invalid upgrade, trust failure and grant changes. |
| Hosted total | 200 live cases across default and optimized builds. WSL resolved `localhost` only to IPv4 and skipped two dual-stack HTTP fallback cases per build. Both ran on Windows. |
| [Existing TLS suite](../TEZZ/tests/regression/net/check_tls.py) | 63 passed across bytecode, IR and native backends, zero skipped. |
| [T5](../TEZZ/tests/io_t5/check.py) | 704 differential checks and 44 guest executions passed. |
| [SDK inventory](STDLIB_INVENTORY.md) | 332 of 338 isolated imports built for TEZX. All six expected rejections matched. |

The download fixture reopens the disposable store and compares all 8,192
bytes after a fragmented response and after a redirect followed by a break
at byte 3,001. It checks the requested range and validator on the wire.
Failed verification must not publish the stage. Untrusted, wrong-name and
expired certificate cases must fail before the HTTP request. Test trust is
confined to the child process. No machine trust store is modified.

The bulk server paused after 4 KiB until the interactive request arrived.
Each run delivered 16 interactive bytes and 4 MiB bulk data. The queue
occupied **19,744 bytes** for two slots, independent of the response length.
That measurement excludes runtime, OS, TLS, stack and sink storage.

| HTTPS loopback run | Interactive completion | Bulk completion |
| --- | ---: | ---: |
| Windows x64 Schannel, default | 11.2 ms | 385.6 ms |
| Windows x64 Schannel, optimized | 31.2 ms | 86.1 ms |
| Linux ARM64 OpenSSL, default | 47.8 ms | 108.3 ms |
| Linux ARM64 OpenSSL, optimized | 53.5 ms | 139.3 ms |

These single runs demonstrate progress under controlled contention.
They cannot establish an optimizer speedup or predict physical latency.
Grade the Dell separately under B2–B3.

## Reproduction and rollback

The [fixture guide](../TEZZ/tests/network_t6/README.md) gives the commands.
The working tree was based on TezzNative `6f114ea6`, TEZZC `bf2ac5f` and
TEZZ-OS `0c03d9f` with local SDK changes through T6. Local reports under
`build/t6` used `matrix2`, `host5`, `host6`, `ws2`, `ws/host5`, `wsltry3`,
`wsltry4`, `tls2`, `t5` and `inventory2`. The inputs had these SHA-256 digests.

| Input | SHA-256 |
| --- | --- |
| Compiler | `ad467359ee6ff40c12b83a2988a1935f0f6a6c80d88c2454cdf387ee2ffa9f07` |
| Windows x64 runtime | `22bf447f7b7f84e5648b8d5252c12ff45a9507a5200a01b40e5cba4f953dcac0` |
| Linux x64 headless test runtime | `4524392c370f11aa33da636bec83fd66bd1053d678f7bff7eb876b7a10988e71` |
| Linux ARM64 OpenSSL test runtime | `35662d99f2a324094d825671c253e169545f0446a1edeade269eb04b5e660569` |
| Unchanged SDK ISO | `1afdf35760fc0fd852bbd12c8ae7d29944635f0c8b5a0f691e98d1d020cb78f1` |

To roll back, restore the T5 core and net module sets, package manifests
and matching lock entries together. Restore the corresponding compiler
imports and runtime, then rebuild hosted clients. T6 requires no TEZX ABI
or disk migration.

## T7 handoff

Use a worker to drive network tickets and T5 file picks. Post bounded progress
events to the GUI owner. Test cancellation on window closure, stale callbacks,
partial redraw and input responsiveness while a sink is slow. Leave live OS
provider work for T11 and keep the release hold in place.
