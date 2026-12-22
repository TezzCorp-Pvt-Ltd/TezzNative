# T5 stream contracts

[core.streams](../../../lib/core/streams.tn) provides a disposable,
single-owner sparse store for exercising the file API in PE, ELF and TEZX.
Each fixture returns 42 without printing anything on success.

## Provider boundary

Use zero-initialized `static let disk:StreamStore` or equivalent storage.
Keep the store at a stable address until all cursors, views and tickets have
been dropped. Serialize access through one owner. All calls taking raw
pointers require an unsafe block. A buffer must cover the entire requested
range and may not overlap provider state.

The namespace authorizes a request before resolving it to a provider file
ID. An ID ranges from 1 through 16 and initially represents an empty file.
Neither IDs nor cursor modes grant permission to access a real file. Keep
raw provider calls on the trusted side of that boundary.

| Resource | Bound |
| --- | --- |
| Logical offsets and lengths | 0 through 9,223,372,036,854,775,807 bytes. The exclusive end must also fit |
| Resident store | 40,000 bytes on x64, including an independent durable image |
| Live payload | 128 pages × 128 bytes shared across all files |
| Async operations | Eight outstanding requests per store, 256 copied bytes per request |
| Mapped view | One read-only page or a portion of it |

## Cursor operations

```tn
import "core.streams"

static let disk:StreamStore

fn main() -> int:
  unsafe:
    let opened = core.streams.stream_open(&disk,1,STREAM_DUPLEX)
    if result_is_err(opened): ret 1
    let h = result_value(opened)
    buf:[u8;1]
    buf[0] = 42
    if core.streams.stream_seek(&disk,&h,4294967296,STREAM_BEGIN) != 4294967296: ret 2
    if core.streams.stream_send(&disk,&h,&buf[0],1) != 1: ret 3
    if core.streams.stream_sync(&disk,&h) != 0: ret 4
    if core.streams.stream_close(&h) != 0: ret 5
  ret 42
```

Open a reader, writer or duplex cursor. Seeking from the beginning, current
position or end does not extend the file. Sending or receiving advances the
cursor by the positive byte count only. A nonempty read at EOF returns zero.
Copying a cursor creates an independent offset. Close invalidates that copy.
Use `stream_sync` before close when the durable image must change.

A read-only `stream_map` view borrows a page. Use `stream_byte` for bounded
access. Modifying the file, discarding it or restarting the store invalidates
existing views. Writable views and requests crossing a page return
`STREAM_UNSUPPORTED`. This provider exposes no OS memory mapping or raw
address into live storage.

## Provider operations and failures

* `stream_read` and `stream_write` take explicit positions. Advance by the
  returned count and retry any suffix. Hitting the page limit after partial
  progress returns the written count. The next missing page returns
  `STREAM_FULL`. Negative values indicate errors.
* `stream_limits` sets short-read, short-write and page limits. Zero removes
  the corresponding artificial limit. `stream_length` measures logical
  length and `stream_allocated` measures whole live pages. `stream_next`
  returns the next allocated byte at or after the position, or EOF. Use
  `stream_resize` to extend a trailing hole or truncate and clear hidden data.
* `stream_flush` checkpoints only one file. The entire replacement must fit
  beside all other checkpoints. On failure both old and unrelated durable
  bytes survive. `stream_restart` restores all checkpointed files, drops
  pending requests and invalidates all previously issued handles.
* `stream_discard` destroys both images of a file. Call only after its last
  open reader is gone. Compare both `stream_generation` and
  `stream_revision` across copy steps. Restart and discard advance the
  generation and reset the revision. Every successful nonempty write and
  resize advances the revision, including same-length writes.

## Async requests

`stream_submit` snapshots a positional write's payload at admission.
Reads take a destination at collection only. Sync requests use position
and length zero. The owner calls `stream_pump` to execute the oldest pending
request, with no cursor offset changes. It returns the completed ticket
or zero if idle. Check `stream_ready` to poll. A successful
`stream_cancel` prevents a queued operation and returns 1. Already completed
work returns 0. Closing a cursor does not cancel its submissions.

Call `stream_collect` once per ticket, including cancelled requests.
A premature collect returns `STREAM_PENDING`. A short destination returns
`STREAM_INVALID` and allows retry. Otherwise collection frees the slot and
returns a count, zero for successful sync, or the operation error.
Tickets belong to a specific store and never recycle within its lifetime.

## Fixtures

| File | Coverage |
| --- | --- |
| [sparse.tn](sparse.tn) | Empty files, fragmented high offsets, range overflow, last legal byte, unaligned writes, zeroed regrowth and allocation accounting |
| [cursor.tn](cursor.tn) | Short transfers, seek origins, cursor rights, sparse views, stale handles, close and restart |
| [completion.tn](completion.tn) | Write snapshot, FIFO slot reuse, flush ordering, capacity, cancellation, retained reads, recycled identity and stale completion |
| [durability.tn](durability.tn) | Short disk-full write, independent commit, atomic flush failure, full-store recovery, revisions and page reuse |
