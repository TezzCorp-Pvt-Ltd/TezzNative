# T6 hosted connector checks

Run both programs as hosted PE and Linux executables with the matching network runtime. Each success exits with 42 and emits no output. The only network dependencies are local host resolution and IPv4 and IPv6 loopback access. No external server or fixed port is needed.

- `resolving.tn` checks resolution of `localhost`, wrong and revoked grants, rejection of preview DNS, typed endpoints and rejection of raw dials on an HTTPS grant. A listener on only the last distinct localhost address checks TCP fallback when both families are available.
- `loopback.tn` opens real TCP and UDP listeners on ephemeral ports. It checks both directions on `127.0.0.1` and `::1`, a second policy with the same token number, a wrong owner, binary UDP, bounds, timeout, cancellation and revocation.

`net.connector.resolve_all` checks the original grant before and after resolution and returns up to eight distinct numeric addresses in resolver order within 4096 bytes of resolver output. Numeric literals skip DNS. A DNS grant trusts the host resolver. Connect to a numeric result and retain the original host for TLS and HTTP. `resolve_endpoint` returns the first result. Raw TCP shares the remaining timeout budget among fallback addresses and rechecks the grant before every dial. UDP uses the first result.

`open_peer` returns a scoped connected TCP or UDP peer. Use the original provider-owned policy with `peer_send` and `peer_receive` and keep each borrowed buffer live until the call returns. Successful TCP calls return a byte count that can be short. A TCP read of zero indicates EOF. UDP sends one datagram up to 65507 bytes and requires 65535 or 65536 writable bytes on receive to avoid truncation. TCP buffers are bounded at 65536 bytes.

Timeouts are positive milliseconds per operation. System DNS uses the resolver's own timeout. A late result cannot initiate a dial. Transfer waits use the runtime's nonblocking readiness and task cancellation support. Call `cancel()` between operations to close immediately. The next operation returns `NET_CANCELLED`. Scope exit also closes the descriptor.
