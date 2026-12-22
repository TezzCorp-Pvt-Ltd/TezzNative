# T6 endpoint checks

Each program exits with 42 and no output on success. Run these fixtures through the T6 portable gate for PE, Linux and TEZX. They require no network access.

| Program | Coverage |
| --- | --- |
| `address.tn` | IPv4 and IPv6 bytes in network order, zero compression, embedded IPv4, bare literals, ASCII DNS labels, rejected ambiguous addresses and unchanged output on failure |
| `grants.tn` | Exact authorization, redirect to a separately granted resource, stale token rejection after reuse, capacity and hosted resolution |
| `preview.tn` | One trusted HTTPS resource per owner on port 443, no redirect, raw transport or resolver, offline denial |

The trusted provider owns a scoped `NetPolicy` and supplies the target and owner. Never accept a caller-selected target, owner, identity issuer or grant. A policy has four live slots. Positive tokens are unique within that policy. Serialize operations on the same policy. Revocation invalidates the token even if the same slot or endpoint is granted again.

Hosts use at most 253 ASCII bytes and DNS labels of at most 63 bytes. Supply IPv6 without brackets or scope IDs. Host comparison ignores ASCII case. Ports range from 1 to 65535. Supply an empty resource for TCP and UDP. HTTP and WebSocket resources start with a single slash and include the exact query. The bound is 511 bytes. A redirect authorizes a new request only after the caller checks its destination grant.

The portable policy models authority. The existing Build 100 kernel enforces the preview grant through `os.net`. These tests neither issue network calls nor enlarge that grant. For hosted dial and transfer checks see [transport](../transport/README.md).
