# Portable storage and native resource ownership

Import [core.memory](../../../lib/core/memory.tn) for single-task, bounded storage.
The same code runs with a caller-provided buffer on PE, ELF and TEZX. A host can
instead supply allocation and release callbacks. This module has no global heap
or implicit fallback. Native adapters provide the actual handles and mappings.

## Sizes and storage

On x64, lengths and counts are nonnegative signed 64-bit `int` values.
`checked_add(left, right)` and `checked_size(count, width)` return
`Result<int,int>` and validate operands before arithmetic. Width must be
positive. `contains_range(total, start, count)` accepts an empty range at
the end. It checks by subtraction to avoid computing a wrapping end offset.

```tn
import "core.memory"

fn answer() -> Result<int,int>:
  buffer:[char;256]
  unsafe:
    let pool = core.memory.memory_arena(&buffer[0], 256)?
    let values = core.memory.bounded_vector<int>(&pool, 8)?
    let status = values.push(42)
    if status != 0: ret Err<int,int>(status)
    ret values.get(0)
```

The allocator is a scoped owner. Each vector independently retains the stable
allocator state, so the owner can move or drop before the last vector. One
allocator can serve multiple vectors. The caller owns the backing buffer or
provider context. Keep it exclusively reserved until the last owner drops.
Returning a vector backed by a dead stack frame and sharing these owners
across tasks violate the unsafe construction contract.

- `memory_arena(buffer, bytes)` borrows a contiguous span of known size.
  Reserve `sizeof(AllocationState)` bytes plus at most seven bytes of alignment
  padding at the start. The constructor requires at least one payload byte
  after that prefix. Allocation charges alignment padding. Release updates
  logical usage. Call `rewind()` to reuse the payload once `drained()` reports
  true.
- `memory_provider(context, obtain, release, budget)` accepts callbacks
  `obtain(context, bytes) -> *char` and `release(context, pointer, bytes)`.
  Supply a fresh, nonoverlapping span aligned to eight bytes or return null.
  The first callback request obtains `sizeof(AllocationState)` bytes for the
  control block outside the payload budget. The final owner releases this
  block after all payloads.
  Release must accept every non-null result once, including a misaligned
  result rejected by the allocator. Keep the context alive throughout.
  Callbacks must be synchronous and must avoid reentering the allocator.
- `bounded_vector<T>(&allocator, limit)` is a scoped owner for `Sized + Copy`
  values. Its limit counts elements. It starts empty and grows geometrically
  up to the checked limit. `reserve`, `push` and `set` return zero on success.
  `get` and `pop` return a checked value. Growth charges both old and new
  storage during the copy. A failed request preserves length, capacity and
  elements. Reserve the final capacity up front for a tightly sized arena.
- `snapshot()` reports allocation attempts, failures, live blocks, live bytes
  and peak live bytes. Attempts and failures saturate. Byte counters measure
  payload allocations including reserved space. Padding and discarded arena
  spans are excluded. `drained()` checks that no live block or byte remains.
  `fail_on(n)` injects failure on the nth valid allocation request from now.
  Use zero to cancel injection.

## Native resources

1. `adopt_handle(context, token, destroy)` accepts a valid opaque native token
   and a synchronous `destroy(context, token) -> int` callback. Token zero is
   allowed. The caller retains responsibility on adoption failure. On success
   only the scoped owner may close the token. Use `move(owner)` to transfer it.
2. `use_handle(&owner, visit)` lends the token for one synchronous callback.
   Never retain, close or publish it from the callback. Avoid reentrancy.
3. `map_handle(move(owner), bytes, writable, map, unmap)` consumes the owner
   even if validation or mapping fails. The callback
   `map(context, token, bytes, writable)` must return a usable span of that
   size, or null after cleaning up any partial work. A successful mapping
   offers checked byte copies through `read` and `write`. Use a read-only
   mapping for borrowed reads. No raw view or independent shared owner is
   created. Keep the provider context alive through cleanup.
4. `close()` marks the resource closed before invoking callbacks. Mapping
   cleanup runs `unmap(context, address, bytes)` and then closes the handle
   even if unmapping failed. Explicit close returns the first nonzero
   provider status. Further closes return zero. Drop performs the same
   cleanup automatically and ignores the returned status. Providers should
   record cleanup errors that need reporting during automatic drop.

| Status | Meaning |
| --- | --- |
| `MEM_RANGE` | Invalid length, overflow, or invalid index |
| `MEM_LIMIT` | Element or live-byte limit exceeded |
| `MEM_EXHAUSTED` | Arena exhausted, callback returned null, or failure injected |
| `MEM_BUSY` | Live allocations prevent rewinding |
| `MEM_CLOSED` | Handle or mapping already closed |
| `MEM_PROVIDER` | Missing callback, misalignment, mapping failure, or unsupported rewind |
| `MEM_READ_ONLY` | Write attempted on a read-only mapping |

## Reproduction

Run from the repository root with an isolated compiler and a fresh output directory.

```powershell
python -B TEZZ/tests/core_t3/check.py --tezzc build/t3/ms/TEZZC/tezzc.exe --out build/t3/memory/check --case memory_arena --case memory_provider --case memory_mapping --case memory_allocator_copy --case memory_handle_copy --case memory_handle_forge --case memory_unsafe_arena --full
```

Each positive fixture returns 42 silently. [arena.tn](arena.tn) injects failure at each
growth point, checks 64-bit arithmetic and verifies reusable storage.
[provider.tn](provider.tn) checks callback counts, release sizes and error
paths. [mapping.tn](mapping.tn) records close order on success and failure,
including propagation through `?`. The diagnostic fixtures reject copying
the allocator or handle, forging a handle, and constructing an arena outside
an unsafe block. The test providers are in-memory doubles.
Physical device and kernel adapter validation remain separate.
