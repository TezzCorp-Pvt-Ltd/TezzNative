# Freestanding networking in TezzNative

The [bare_net](../TEZZ/lib/bare_net.tn) and [bare_http](../TEZZ/lib/bare_http.tn) modules run in a freestanding event loop. TEZZOS uses them for its wired network panel and text browser. They require no host sockets, Winsock or OpenSSL. Hosted programs can continue using the separate `net` module.

## Driving a request

1. Import both modules. Supply monotonic milliseconds to `bare_net.poll(now)` on every event loop iteration, including when no window has focus. Each eligible poll takes at most eight frames. The driver starts on the first enabled poll.
2. Check `bare_net.info(0)`. A value of 3 indicates a DHCP lease. Fields 1 through 4 are the IPv4 address, gateway, DNS server and subnet mask in high-octet-first order. Use `bare_net.connect(false)` to disconnect and `bare_net.connect(true)` to request a lease again.
3. Call `bare_http.get("http://example.com/", now)` once. Continue calling `bare_http.poll(now)` after the network poll and dispatch input between iterations. Check `busy()`, `revision()` and `status()` on the HTTP module for progress. Call `bare_http.stop()` to cancel.
4. When `bare_http.success()` is true, read exactly `bare_http.size()` bytes at `bare_http.data()`. Success means the response was parsed. Check the HTTP status separately. The module owns the buffer. Copy the bytes before starting another request.

## Kernel interface

Provide these five driver hooks with the target ABI. The x64 TEZZOS kernel uses the freestanding hosted-C backend and SysV ABI for these hooks.

| Hook | Contract |
| --- | --- |
| `tezz_nic_start() -> i32` | Return nonzero if a device is ready. |
| `tezz_nic_mac(out:*u8) -> void` | Copy six octets to the caller's buffer. |
| `tezz_nic_link_up() -> i32` | Return nonzero when the link is active. |
| `tezz_nic_recv(frame:*u8, capacity:u32) -> i32` | Copy one Ethernet frame without its FCS. Never exceed capacity. Return its length or zero when idle. |
| `tezz_nic_send(frame:*u8, size:u32) -> i32` | Copy the frame before returning. Return zero on queueing or a negative value on failure. Never wait for a free descriptor. |

## Scope

Use one event loop, one interface and one active request. This experimental IPv4 client implements ARP, DHCP, ICMP echo replies, DNS A queries and a limited TCP exchange. HTTP GET supports content length, connection close and chunked responses, up to four redirects and a 64 KiB wire buffer including headers. Use public test data on an isolated network. There is no TLS, server identity verification, general sockets interface, IPv6 or Wi-Fi transport.
