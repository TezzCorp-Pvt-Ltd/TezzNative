# TezzNative actors

An `ActorSystem` has one owner. Serialize operations on that owner, including
handler calls and network delivery. Use separate systems in separate
processes. The library does not start a scheduler or open a listening port
on import.

## Local mailboxes

Allocate a system with `actor.system_new(actor_count, messages_per_actor, nodes)`.
Check for a null result. Spawn gives each actor a positive, stable ID.
`send`, `send_text` and `send_from` append to a bounded FIFO ring.
`receive_match` removes the first matching message and preserves the order
of the rest. Use `actor.any()` for an unconstrained field. A full mailbox
rejects the send and increments `dropped_count`.

Local string payloads are borrowed. Keep the bytes alive until the receiver
is done. A successful manual receive transfers a peer message's owned
text to the caller. Use `actor.message_release(&msg)` after processing
either kind of message and before reusing the output variable. It frees
owned text, leaves borrowed strings alone and clears the fields. Calling
it again on that cleared value is safe. Never release an uninitialized
message or make a second owning copy. A failed receive leaves output alone.

`link_parent` rejects supervisor cycles. Set a restart policy and limit
before using `mark_failed` or `supervise`. A restart retains the actor ID,
installed behavior and version. It discards queued mail, frees any owned
text and restores the current behavior's initial state. `OtpApp` groups
startup, worker supervision and shutdown around a root actor. Free the
system with `system_free`, or use `app_free` if the app owns it.

## Replacing a handler

Use `install_handler` for a named behavior with one integer state value.
The name is borrowed. Call `dispatch_one` to process a message on the
owner. A callback receives a borrowed, read-only message and writes a
candidate state. Return zero to commit it. A failed callback leaves the
message at the front of the queue and the state unchanged. External side
effects cannot be rolled back. Keep migrations pure.

```tn
import "actor"

fn add(msg:*ActorMessage, state:int, out:*int) -> int:
    unsafe: *out = state + msg.a
    ret 0

fn multiply(msg:*ActorMessage, state:int, out:*int) -> int:
    unsafe: *out = state * msg.a
    ret 0

fn migrate(state:int, out:*int) -> int:
    unsafe: *out = state + 1
    ret 0

fn main() -> int:
    let sys = actor.system_new(1, 4, 1)
    if sys == 0: ret 1
    defer actor.system_free(sys)
    let id = actor.spawn(sys, "counter")
    if actor.install_handler(sys, id, "calc", 1, 3, add) != 0: ret 2
    if actor.send(sys, id, 1, 0, 4, 0, 0) != 0: ret 3
    if actor.dispatch_one(sys, id) != 1: ret 4
    if actor.send(sys, id, 1, 0, 5, 0, 0) != 0: ret 5
    if actor.replace_handler(sys, id, 1, 2, 10, multiply, migrate) != 0: ret 6
    if actor.dispatch_one(sys, id) != 1: ret 7
    let value = 0
    unsafe:
        if actor.handler_state(sys, id, &value) != 0: ret 8
    say value
    ret 0
```

This prints 40. The first handler computes 3 + 4, migration adds one, and
the second handler processes the queued 5. A later restart resets state to
10. `replace_handler` requires the expected current version and a strictly
higher new version. Its replacement must understand the existing queued
message schema. An incompatible schema requires draining the mailbox first.

| Dispatch result | Meaning |
| --- | --- |
| 1 | One message consumed and state committed |
| 0 | No work |
| -1 | Invalid, stopped, busy or unbound actor |
| -2 | Callback rejected the message |

The library blocks recursive dispatch, receive, stop, restart, replacement
and destruction of the active actor during a callback. Version-only
`set_module` and `hot_reload` calls cannot retag bound handlers. The new
callback must already be compiled into the program. Arbitrary module
loading, preemption and automatic state migration are outside this API.

## Acknowledged TCP peers

Import `actor.peer` on both sides. Use only trusted, access-controlled
connections. The protocol has no encryption or peer authentication.
Session IDs separate histories and do not establish identity.

1. Register a remote node with `actor.node_add(sys, name, host, port, 0)`.
   Legacy `actor.node_send` still returns `remote_unsupported()` for a
   remote node. It cannot implicitly authorize a connection.
2. Choose a fresh positive session ID for each directed source and target.
   Create `actor.peer.sender(session, source_id, target_id)` on the sending
   side and `actor.peer.receiver(sys, node, session, source_id, target_id)`
   on the receiving side. Check both pointers. The receiver borrows its
   system. It records the configured local node ID in `msg.source_node`.
3. The receiver accepts a connected stream. Connect on the sender with
   `actor.peer.connect_node(sys, node, timeout_ms)` or supply an existing
   socket. Use one owner per endpoint and one outstanding frame per stream.
4. Call `actor.peer.prepare(tx, version, kind, tag, a, b, c, payload)` once.
   On success it owns a snapshot. Call `actor.peer.exchange(tx, sock, ms)`
   while the other process runs `actor.peer.receive_one(rx, sock, ms)`.
   For a manually pumped event loop, split exchange into `write_pending`
   and `finish`. Each call has its own positive millisecond deadline.
5. The caller owns and closes sockets. The API sets them nonblocking.
   On interruption, malformed data or a local error, close the stream.
   If `pending(tx)` is true, reconnect with the same endpoints and retry
   the existing snapshot with a bounded retry policy. Do not prepare new
   mail until the result is known. Use `free_sender` and `free_receiver`
   before destroying the system.

| Result | Meaning and action |
| --- | --- |
| 0 | Mailbox admission succeeded. This does not promise handler completion. |
| 1 | Receiver replayed a cached outcome. The sender gets the original result. |
| -1 | Invalid argument, allocation or local setup failure. Check endpoint and socket state. |
| -2 | Deadline or I/O failure. Delivery is uncertain until the sender receives a valid acknowledgement. |
| -3 | The actor version differs. Agree on a version before preparing another message. |
| -4 | Mailbox full. Drain it before preparing another message. |
| -5 | Target stopped. Check supervision before preparing another message. |
| -6 | Invalid frame, sequence or acknowledgement. Close the connection and check session state. |

A valid acknowledgement of admission, version rejection, overflow or stop
consumes one sequence number. A retry of the latest byte-identical request
gets the same outcome even after a handler change. Reusing the sequence
with altered bytes, a gap, a stale request or a different route fails.
Ordering is per directed session. Separate sessions share mailbox admission
order. An actor restart can discard already acknowledged work. History
lives in memory. If either endpoint loses history, start a fresh session
and reconcile any outstanding effect at the application level.

### Wire version 1

All fields are signed 64-bit integers in network byte order. The request
header contains twelve fields in this order.

```text
0x544E4131 session sequence source target version kind tag a b c byte_count
```

The header is followed by zero to 65,536 non-NUL bytes. Empty and absent
payloads have the same representation. The receiver checks all lengths
before allocation. The 32-byte acknowledgement carries four fields.

```text
0x544E5231 session sequence outcome
```

Sessions, sequences, actor IDs and versions are positive. Sequence starts
at one. Start a new session before reaching the signed 64-bit maximum.
Each receiver retains the last complete request and its outcome. Mailbox
payloads have independent allocations. Rebuild applications that rely on
the layout of `Actor` or `ActorMessage`.

## Reproduce the checks

Run these commands from the repository root with the matching compiler
and SDK. The independent Python peer binds only to loopback.

```powershell
TEZZC/tezzc.exe run --native TEZZ/tests/regression/async/actor_handler.tn
TEZZC/tezzc.exe run --native TEZZ/tests/regression/async/actor_peer.tn
python benchmarks/references/check_actor_peers.py --compiler TEZZC/tezzc.exe --sdk-root TEZZ
```

## TEZX supervision

For a bounded owner-driven event loop, [core.supervisor](../TEZZ/lib/core/supervisor.tn)
uses the actor restart policy numbers. A failed attempt releases its resources
before a replacement is admitted. The logical worker ID stays stable while the
future ticket changes. Success and explicit cancellation are terminal. A
permanent or transient worker can retry a failure up to its limit. Temporary
and never-restart workers stop on failure. Exhaustion or readmission failure
returns the original error and drains managed siblings in the same group.

Use [the portable example](../TEZZ/tests/concurrency_t4/portable/supervision.tn)
for the distinction between logical IDs and tickets. The owner reports
provider loss explicitly. The adapter provides local supervision only.
Mailbox transport, remote actors and a faulted OS process require separate
providers.
