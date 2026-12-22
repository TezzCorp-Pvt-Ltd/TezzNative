# T5 process and IPC contracts

[core.processes](../../../lib/core/processes.tn) provides a disposable
`ProcessHost` for a trusted, single-owner event loop. Its records and byte
queues live in the scoped host. The broker supplies the authenticated actor
identity on every call and drives the selected app or service handler.
A child receives only its own launch record and authorized data. A broker
must never accept a caller-supplied actor number as authentication or give
an untrusted program a pointer to the host.

The provider models launch and delivery in memory. It does not start a host
executable, interpret a command line, inherit a system environment, open an
OS descriptor, or grant any TEZZOS permissions. The [echo fixture](process_pipes.tn)
demonstrates driving a handler until it blocks or exits. Physical process
isolation and kernel service integration belong to the OS phases.

## Launch and cleanup

```tn
import "core.processes"

fn main() -> int:
  let host = core.processes.open_host()
  let spec = ProcessSpec{image:core.processes.packet("local.find",10),role:PROC_APP}
  let job = host.launch(PROC_HOST,spec)
  if job.pid <= 0: ret 1
  if host.finish(job.pid,job.pid,PROC_EXITED,42) != 0: ret 2
  ret host.reap(PROC_HOST,job.pid).code
```

* `PROC_HOST` is the broker. It can launch up to four children, including
  unreaped exits. A role is either `PROC_APP` or `PROC_SERVICE`. The image
  is a logical name selected by the broker. A service restart is a new
  launch. IDs are scoped to one host instance and never reused within it.
* Each launch copies the image, up to four argument values excluding the
  image, and two distinct environment key/value pairs. These are NUL-free
  UTF-8 spans of up to 32 bytes each. The image and keys must have content.
  A key cannot contain `=`. Key comparisons are exact and case-sensitive.
  `describe` returns a copy to the child or broker. Unused capacity is
  cleared when transferring a record.
* `packet(data,count)` copies a readable span of at least `count` bytes.
  Binary payloads allow embedded zeros. The caller supplies a valid source
  and an explicit length. Errors are negative values in the returned
  integer, `pid`, `state`, `count`, `sender` or `Result` error branch.
  A signed application exit code is separate from the provider status.
* `finish` allows a child to exit itself. The broker can also inject
  `PROC_FAILED` and `PROC_CANCELLED`. Completion cancels timers, discards
  incoming messages, closes child endpoints and invalidates shared regions.
  The parent drains stdout and stderr before `reap`, which consumes the
  terminal state and releases all remaining standard endpoints. `shutdown`
  and scope exit discard all provider state.

## IPC and time

| Operation | Bounds and behavior |
| --- | --- |
| `pipe`, `read`, `write`, `close_pipe` | 16 directional pipes, each a 32-byte ring. A successful launch reserves three for stdin, stdout and stderr. Additional pipes are explicitly routed by the broker. Endpoints enforce direction. A full write or empty live read returns `PROC_AGAIN`. Partial transfers return the actual count. A positive-length read drains buffered bytes before EOF (zero). A missing reader yields `PROC_BROKEN_PIPE`. Ordinary pipes survive a peer's reap until both endpoints close. |
| `route`, `send`, `receive` | Two whole messages per inbox, each with a sender, nonnegative tag and up to 32 bytes. The broker and each child can communicate in either direction. Child-to-child delivery requires the broker to grant one sender per receiving inbox. Routing peer zero revokes future delivery. Already queued messages retain their original identity. |
| `advance`, `arm`, `poll_timer` | One timer per live child. The broker advances a monotonic signed 64-bit tick count. Arming checks for overflow. Polling before expiry returns `PROC_AGAIN`. Expiry or explicit cancellation consumes the ID once. |
| `share`, `store`, `load`, `revoke` | Two zero-initialized regions of 1–128 bytes, accessible through checked spans up to 32 bytes. The owner can write and the peer has read-only or read/write access. The broker or owner can revoke. A region ends immediately if either endpoint exits. |

## Tests

Each standalone file returns 42 without output on success.

| Fixture | Checks |
| --- | --- |
| [process_launch](process_launch.tn) | Argument and environment validation, owned snapshots, role checks, signed exits, service loss, restart, cancellation and shutdown |
| [process_pipes](process_pipes.tn) | Echo handler, short I/O, wraparound, backpressure, EOF, denied endpoints and both failure directions |
| [process_limits](process_limits.tn) | Pipe saturation, all-or-nothing launch, unreaped limits and 128 further launch/reap cycles |
| [process_mail](process_mail.tn) | Timer boundaries, cancellation, mail ordering, route revocation and a service fault with pending work |
| [process_regions](process_regions.tn) | Permission checks, arithmetic boundaries, revocation, zeroing on reuse and peer loss |
