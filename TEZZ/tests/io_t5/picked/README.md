# Picked files

[core.picked](../../../lib/core/picked.tn) joins the trusted
[namespace](../files/README.md) and [stream store](../streams/README.md).
One event-loop owner supplies the authenticated identity and previously
approved picker grant. Keep both providers paired at stable addresses
until every scoped reader and writer has closed. Only the trusted provider
may use the raw store APIs. The in-memory adapter does not provide a kernel
security boundary.

## Opening and saving

A provider calls `open_picked_reader(fs,store,who,grant)` or
`open_picked_writer(fs,store,who,grant)` in an unsafe block. Check the
result before moving out the scoped handle. For example, an approved
destination can receive a byte as follows.

```tn
import "core.picked"

unsafe fn save_byte(fs:*FileSpace,store:*StreamStore,who:int,grant:int) -> int:
  let opened = core.picked.open_picked_writer(fs,store,who,grant)
  if result_is_err(opened): ret result_error(opened)
  let writer = result_value(move(opened))
  let buf = PickedBuffer{}
  buf.bytes[0] = 42
  let count = writer.write(&buf,1)
  if count < 0: ret count
  ret writer.finish()
```

A writer needs create rights for a missing name and replace rights for an
existing name. The destination remains unchanged until `finish()` flushes
the private stage and publishes its name. `write(&buf,n)` retries short
writes up to the 256-byte buffer limit. `seek(delta,origin)` accepts the
stream origins and permits sparse writes. Failure, explicit `abort()` or
leaving scope without finishing discards the private stage. A competing
publisher invalidates the stale save.

A reader needs read rights. `read(&buf,n)` returns up to 256 bytes and
advances by the actual count. Check the returned count before consuming
the buffer. Only the returned prefix is valid. Use `seek(delta,origin)`
to change position and `length()` to read the logical size. The reader
pins the original object across replacement or unlink until `close()`
or scope exit. Revoking access or removing the medium closes that path
even if the backing ID has been reused.

## Positional async reads

1. Call `reader.submit(position,count)`. Keep the positive ticket. Each
   reader allows one outstanding request. Submission leaves its cursor alone.
2. The owner advances its queue with `core.streams.stream_pump(store)`.
3. Call `reader.poll(ticket,&buf)`. Retry on `STREAM_PENDING`. An expired
   grant discards even a completed result without modifying the caller's
   buffer. A different or consumed ticket returns `STREAM_STALE` and cannot
   consume a newer request.
4. To abandon the result, call `reader.cancel(ticket)` or close the reader.
   Either operation releases the request slot, even after the read completed.

## Fixtures

| Program | Coverage |
| --- | --- |
| [replace.tn](replace.tn) | Identity and rights checks, short writes above 4 GiB, old-reader pinning, successful async delivery and restart |
| [abandon.tn](abandon.tn) | Scope cleanup, a short write followed by a full store, revoked stages, backing ID reuse and a competing save |
| [revoke.tn](revoke.tn) | Cancelled and stale tickets, revocation after completion, removal before dispatch, queue cleanup and unchanged caller buffers |
