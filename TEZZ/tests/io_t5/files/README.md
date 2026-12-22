# T5 file picker and namespace

[core.files](../../../lib/core/files.tn) models a trusted, single-owner file
provider. Keep a zero-initialized `static let fs:FileSpace` alive for the whole
test. Volumes 1 and 2 start mounted. The space holds 16 objects shared by both
volumes, 24 grants and 16 open readers. Each volume has an implicit root.
Handles use increasing positive tickets and fail on serial exhaustion.

This is a disposable model. The provider owns its state and all unsafe pointer
arguments. The provider authenticates the positive `who` identity, authorizes
the picker and passes its approved path and rights to `file_pick`. An
application must never choose its own authenticated identity or gain raw
access to the backing store. Ticket numbers are local to one provider. The
module performs no host disk, USB or kernel operations.

## Picking and opening

Use absolute, NUL-terminated UTF-8, up to 95 bytes before the terminator. Names
are case-sensitive byte sequences. The provider copies the path. It rejects
control bytes below 32, DEL, backslashes, colons, empty components, trailing
separators other than the root, and dot or parent-directory components.
It has no aliases or symbolic links. Existing parents must be directories.

| Right | Permitted action |
| --- | --- |
| `FILE_READ` | Open a pinned reader and inspect file metadata |
| `FILE_CREATE` | Create at an absent name. Exact create-only grants also support `file_mkdir` |
| `FILE_REPLACE` | Replace an existing regular file and inspect its metadata |
| `FILE_DELETE` | Together with read, rename, trash or permanently remove the reader's current file |
| `FILE_DIRECTORY` | Enumerate the exact directory. This right is exclusive and confers no child access |

A picker may approve an absent file. Access is rechecked for each operation.
`file_access` validates the grant and requested rights. `file_open` checks
existence. `file_reader` resolves pinned content and `file_check` also checks
the original name and version. Close each reader with `file_close`.
`file_revoke` invalidates the grant and immediately closes its readers and
aborts its private staging reservations.

`file_metadata` copies a `FileInfo` record with the full path, volume, private
object index, version and kind. The stream store owns byte lengths. Use
`file_begin` with a directory grant and a caller-owned `FileCursor`. Each
`file_next` returns 1 and copies one immediate child, 0 at the end, or a
negative error. A visible namespace change on that volume invalidates the
cursor. Directories are stable containers in this model. Mutation operations
on existing entries apply to regular files only.

## Publishing and removing

1. Reserve with `file_stage`. Use `file_staged` to obtain the private backing
   index. Clear any old bytes with `stream_discard` before filling it.
2. Use [core.transfer](../../../lib/core/transfer.tn) for verified copies.
   The provider must complete the writes, flush and verify before calling
   `file_publish`. Namespace-only tests use empty objects.
3. Publication rechecks the grant, observed version and destination rights.
   It exposes the same staged object and rebinds the publishing grant.
   Competing grants for that exact name go stale, including picks made when
   the name was absent. Use `file_abort` on failure.
4. `file_matches` confirms that this grant published the current object.
   `file_stamp` captures a destination version across a delay, including
   zero for an absent entry. A same-volume `file_rename` publishes the
   original object in a single step. Cross-volume renames are rejected.
5. `file_remove` unlinks a current reader's file. Alternatively, `file_trash`
   issues a separate owner-bound Trash ticket. Restore fails on name
   conflict. Purge unlinks the trashed object. A removed or replaced object
   remains reserved until the last pinned reader closes. The trusted provider
   can reclaim unretained indices using `reclaim_files`.

`file_media` disconnects or remounts the same medium. `file_replace_media`
models a fresh blank medium. `file_restart` drops all transient handles and
staging while keeping committed records, including Trash. Use
`file_trash_pick` to authorize an owner's retained Trash entry again.
`restart_files` pairs namespace restart with stream recovery.

## Verification

Each standalone fixture returns 42 and emits no text. From the checkout,
use a fresh output path and the compiler and runtime pair from the
[T4 report](../../../../docs/TEZX_T4_CONCURRENCY.md).

```powershell
python -B TEZZ/tests/io_t5/check.py --tezzc build/t4/compiler/TEZZC/tezzc.exe --runtime-dir build/t4/final-rt --out build/t5/files/repro --case files_directory --case files_media --case files_permissions --case files_rename_trash --case files_reservations --full
```

| Program | Cases |
| --- | --- |
| [directory.tn](directory.tn) | UTF-8 and component validation, path capacity, directory rights, metadata, hidden staging, cursor invalidation |
| [media.tn](media.tn) | Removal, remount, restart, retained Trash and blank replacement media reusing the same index |
| [permissions.tn](permissions.tn) | Identity, independent rights, replacement, version checks, existing readers and revocation |
| [rename_trash.tn](rename_trash.tn) | Same-volume rename, replacement, restore conflict, purge and deferred reclamation |
| [reservations.tn](reservations.tn) | Create-delete race, stale temporary files, pool limits and release of exhausted resources |
