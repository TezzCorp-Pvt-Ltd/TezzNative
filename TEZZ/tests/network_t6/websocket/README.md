# T6 WebSocket client

## Portable frames

Import `core.websocket` to process uncompressed RFC 6455 frames after a successful upgrade. This module requires no socket, TLS provider or heap. The two programs in this directory exit 42 with empty output on success. The portable tests alone make no claims about a live connection on TEZX.

1. Keep one zero-initialized `WsReader` per stream. Call `ws_start` with a data limit from 1 to 4,096 bytes and an absolute monotonic deadline in milliseconds. Restarting discards outstanding work. Use a new stream after a terminal error.
2. Supply unmasked server bytes to `ws_push`. A zero result consumes the byte. A positive opcode consumes the byte and makes one packet ready. Pause reads and call `ws_take` to copy that packet. `WS_BUSY` from push leaves the offered byte unconsumed.
3. The reader keeps a 4,096-byte message buffer and 125 control bytes. The cap spans all fragments, including fragments separated by a ping. UTF-8 validation runs on complete text. Both text and binary use explicit byte lengths and preserve embedded zeros.
4. Call `ws_tick` while idle. A backwards clock, deadline, cancellation or malformed input ends the stream and prevents further delivery. An over-limit 64-bit length is rejected before reading the full header.
5. Reply to a ping with a pong carrying the same bytes. Echo a peer close once if a close has yet to be sent, then shut down the transport. Close packets include a two-byte network-order status when present. `ws_encode` writes one complete masked frame into `WsFrame`. The transport **must** supply a fresh unpredictable 32-bit mask on every call. The predictable test masks are fixtures only.

`frames.tn` exercises fragmentation, interleaved ping, backpressure, masking, the exact size boundary and close. `reject.tn` exercises invalid headers, bad control frames, malformed UTF-8, aggregate overflow, cancellation and timeout.

## Hosted connections

Import `net.granted_ws` on a socket-capable host. The trusted provider supplies the policy, owner, grant, protocol, unbracketed host, port and exact path including query to `open_client`. Only hosted WS and WSS grants are eligible. Every open checks the endpoint before DNS and derives the authority. Redirects are rejected. The scoped client checks policy identity, owner and revocation before send, receive and delivery.

The client uses the runtime HTTP/1.1 upgrade, masking and TLS implementation. It services pings and echoes a peer close internally. To initiate a graceful close, send a close packet and receive the peer's close. `cancel`, `close` and dropping the owner release the transport immediately between calls. Use a single owner and avoid racing a blocking operation. The timeout applies to individual runtime phases and an entire message read, including fragmented data. DNS follows platform resolver timing. Open failures return `NET_FAILED` for the underlying transport, trust or handshake failure. No HTTP/2, HTTP/3 or compression is negotiated here.

Run the hosted suite from the checkout root with Python 3 and OpenSSL on PATH. Use a fresh output directory and a matching x64 runtime containing WebSocket and TLS exports.

```powershell
python -B TEZZ/tests/network_t6/ws_host/check.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --runtime-dir build/t6/rt --out build/t6/ws-check
```

The suite creates a temporary certificate for localhost, verifies rejection before trusting it in the test client process, and exercises 11 cases each over WS and WSS. The local peer checks masked output, fragmented text, ping and both close directions. Negative cases cover identity and grant changes, revocation, cancellation, redirects, a bad upgrade, server masking, size, UTF-8, truncated payload and slow delivery. The drip test sends data every 150 ms with a 500 ms total receive budget. It catches deadline restarts between TLS reads. See the [TLS guide](../../../../docs/TLS.md) for fixture trust details.

## Linux ARM64 and OpenSSL under WSL

The [WSL runner](../check_wsl.py) exercises both the HTTP/HTTPS and WS/WSS suites. It requires a Windows checkout accessible and executable from the default ARM64 WSL distribution, Python 3 on both hosts and a Windows compiler with the `linux-arm64` target. Linux needs GCC, OpenSSL with headers and CLI, and Python's `cryptography` package. All network fixtures run on Linux loopback.

```powershell
python -B TEZZ/tests/network_t6/check_wsl.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --out build/t6/linux-arm64
python -B TEZZ/tests/network_t6/check_wsl.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --out build/t6/linux-arm64-opt --combined
```

Use a fresh output directory below `build/t6` for each run. The runner stages the source libraries, builds a test-only OpenSSL runtime exporting just the required symbols and verifies both ELF clients against the staged runtime. The second command enables `--ir-opt=all`. The top-level `report.json` records client, compiler and runtime hashes, OpenSSL version and pass counts. The suite folders contain individual case reports.

The HTTP suite skips its two dual-stack fallback cases if the Linux resolver returns only one address family for `localhost`.
