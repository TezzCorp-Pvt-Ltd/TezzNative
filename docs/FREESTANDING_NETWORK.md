# Freestanding networking in TezzNative

The [bare_net](../TEZZ/lib/bare_net.tn) and [bare_http](../TEZZ/lib/bare_http.tn) modules run in a freestanding event loop. TEZZOS uses them for its wired network panel and text browser. They require no host sockets, Winsock or OpenSSL. Hosted programs can continue using the separate `net` module.

## Driving a request

1. Import both modules. Supply monotonic milliseconds to `bare_net.poll(now)` on every event loop iteration, including when no window has focus. Each eligible poll takes at most eight frames. The driver starts on the first enabled poll.
2. Check `bare_net.info(0)`. A value of 3 indicates a DHCP lease. Fields 1 through 4 are the IPv4 address, gateway, DNS server and subnet mask in high-octet-first order. Use `bare_net.connect(false)` to disconnect and `bare_net.connect(true)` to request a lease again.
3. Call `bare_http.get("http://example.com/", now)` once. Continue calling `bare_http.poll(now)` after the network poll and dispatch input between iterations. Check `busy()`, `revision()` and `status()` on the HTTP module for progress. Call `bare_http.stop()` to cancel.
4. When `bare_http.success()` is true, read exactly `bare_http.size()` bytes at `bare_http.data()`. Success means the response was parsed. Check the HTTP status separately. The module owns the buffer. Copy the bytes before starting another request.

## Kernel interface

Provide the NIC and TLS hooks with the target ABI. The x64 TEZZOS kernel uses the freestanding hosted-C backend and SysV ABI for these hooks.

| Hook | Contract |
| --- | --- |
| `tezz_nic_start() -> i32` | Return nonzero if a device is ready. |
| `tezz_nic_mac(out:*u8) -> void` | Copy six octets to the caller's buffer. |
| `tezz_nic_link_up() -> i32` | Return nonzero when the link is active. |
| `tezz_nic_recv(frame:*u8, capacity:u32) -> i32` | Copy one Ethernet frame without its FCS. Never exceed capacity. Return its length or zero when idle. |
| `tezz_nic_send(frame:*u8, size:u32) -> i32` | Copy the frame before returning. Return zero on queueing or a negative value on failure. Never wait for a free descriptor. |
| `tezz_tls_begin(host:*u8,n:u32,request:*u8,count:u32) -> i32` | Prepare channel zero for TLS. Copy the DNS name and request. Return zero on success or a negative error. |
| `tezz_tls_feed(src:*u8,n:u32,dst:*u8,capacity:u32) -> i32` | Process all ciphertext and queue any outgoing records. The first call supplies zero input. Return the authenticated plaintext count within capacity or a negative error. |
| `tezz_tls_output(dst:*u8,capacity:u32) -> i32` | Drain up to capacity bytes of queued ciphertext for TCP. Return the number copied. |
| `tezz_tls_closed() -> i32` | Return nonzero only after authenticated closure. |
| `tezz_tls_end() -> void` | Wipe connection state after completion, failure or cancellation. |

For HTTPS call `bare_http.get("https://example.com/", now)`. The TEZZOS driver uses BearSSL with TLS 1.2, SNI and certificate validation against embedded roots. The driver requires a UTC clock and hardware randomness. Only DNS hostnames over IPv4 are supported for HTTPS. Relative redirects preserve the scheme. Automatic redirects from HTTPS to HTTP fail. Check `bare_http.verified_https()` after completion to distinguish an authenticated result from plain HTTP. An HTTPS message framed by connection closure requires TLS close_notify.

## Concurrent TCP exchanges

The network poll advances four channels on a single event loop. Channel 0 backs the existing `start`, `size`, `data` and related methods. Leave it to `bare_http` when using the browser. Other clients can use channels 1–3 concurrently. Starting an exchange on a busy channel replaces its previous request.

- `bare_net.channel_start(s, host, n, ip, port, bytes, count, now)` uses the first `n` bytes of the host name. Set `ip` to zero for DNS A resolution or pass a numeric IPv4 address.
- `bare_net.channel_start6(s, host, n, port, bytes, count, now)` accepts an unbracketed hexadecimal link-local IPv6 literal. Check `bare_net.ipv6_ready()` first. This path works independently of DHCPv4.
- Each channel accepts 1–1024 request bytes. Channel zero can receive 1 MiB including HTTP headers and framing. Channels one through three each have 64 KiB. Each buffer reserves a separate trailing NUL. Check `channel_busy(s)`, `channel_ready(s)` and `channel_status(s)`. Read `channel_size(s)` bytes from `channel_data(s)` before reusing the channel. A peer FIN completes the exchange. Call `channel_complete(s)` for a length-delimited response, `channel_consume(s)` after reading or `channel_cancel(s)` to stop.

## IPv6 on a local link

The interface derives one link-local address from its MAC and checks for duplicates before using it. `bare_net.ipv6_address(dst)` copies the 16 network-order bytes into caller storage when ready. Drivers must receive the all-nodes and interface solicited-node Ethernet multicast groups. The implementation handles [neighbor discovery](https://www.rfc-editor.org/rfc/rfc4861.html), [duplicate address detection](https://www.rfc-editor.org/rfc/rfc4862.html), ICMPv6 echo and TCP over the IPv6 base header. A browser address looks like `http://[fe80::2]:18089/` when a peer on that link runs an HTTP server at the given address and port.

From the TEZZOS checkout, run `tezzc run scratch/test_native_network.tn --bc` and `tezzc run scratch/test_network_channels.tn --bc`. The second test uses synthetic TCP segments to check interleaved responses, checksum rejection, cancellation and independent buffers. The x64 QEMU test also exercised a browser GET over an isolated e1000 virtual link with an IPv6 peer.

## Scope

This experimental client supports ARP, DHCPv4, ICMP echo replies, DNS A queries and bounded TCP exchanges. HTTP GET supports content length, connection close and chunked responses, up to four redirects and one active page at a time. The response limit includes headers. Use public test data. TLS 1.3, general sockets, globally routed IPv6, DNS AAAA, IPv6 extension headers and Wi-Fi transport remain open.
