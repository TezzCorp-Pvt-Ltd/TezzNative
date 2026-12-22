# T5 · Files, processes and interprocess communication

**21 December 2026 · Verified for the bounded x86-64 profile**

The [T5 plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t5-files-processes-and-interprocess-communication)
covers portable SDK behavior. The same TezzNative fixtures now exercise file
operations and process communication in Windows PE, Linux ELF and TEZX.
One additional Windows test copied a real 2 GiB + 19 byte file.

The SDK guest uses disposable providers. File picks, media changes, restart,
process launch and shared regions run inside the test application. Build 100
keeps its existing system calls, picker, storage drivers and package ABI.
The real TEZZFS, USB, process and service adapters belong to T11.

## Choosing an interface

| Task | Module and guide | Contract |
| --- | --- | --- |
| Authorize a path or enumerate children | [core.files](../TEZZ/tests/io_t5/files/README.md) | Exact path, authenticated owner, explicit rights, versioned metadata, directory cursors and revocation |
| Open or save a picked file | [core.picked](../TEZZ/tests/io_t5/picked/README.md) | Scoped reader with delayed reads, scoped writer with private staging and explicit finish |
| Implement the backing store | [core.streams](../TEZZ/tests/io_t5/streams/README.md) | Signed 64-bit positions, partial I/O, seek, sparse extents, checked views and recoverable checkpoints |
| Copy or move a regular file | [core.transfer](../TEZZ/lib/core/transfer.tn) | One step per turn, progress, cancellation, readback, publication and separate source removal |
| Port the byte loop to an I/O backend | [core.pump](../TEZZ/lib/core/pump.tn) | Positioned callback, two nonoverlapping buffers and at most two requests per turn |
| Drive app and service handlers | [core.processes](../TEZZ/tests/io_t5/processes/README.md) | Launch records, standard streams, lifecycle, timers, routed pipes, messages and bounded shared regions |

Import the required modules individually or use [core](../TEZZ/lib/core.tn).
The SDK manifest pins the component files. The root lock records the manifest.

## Ownership and file access

A trusted event-loop owner keeps a zero-initialized `FileSpace` paired with
one zero-initialized `StreamStore`. Both addresses must remain stable until
all dependent handles are dropped. Only the provider may supply the caller
identity, approve a pick, pass raw pointers or resolve a backing object ID.
The model assumes trusted code inside its address space.

A read grant can pin the selected content. Create permits a new name.
Replace permits changing an existing regular file. Delete together with
read permits a move, Trash or permanent removal. Directory access grants
enumeration of that directory alone. Paths are absolute, case-sensitive
UTF-8 with a 95-byte bound. The model excludes symlinks and aliases.

An open reader can finish reading an old version after replacement or
removal. A destructive operation checks that the original name and version
are still current. Revocation closes pins and cancels private reservations.
Readers check again at delivery so a completed request cannot leak bytes
through an expired grant. Remount, replacement media and provider restart
invalidate old tickets. Reacquire access after any such change.

The owner pumps queued positional requests and collects each completion
once. The queue copies the submitted write bytes and holds read results
until collection. A cursor advances by the actual count for sequential
operations. A read at EOF returns zero. A read-only mapped view covers
at most one page and expires on mutation. Writable or cross-page mappings
return `STREAM_UNSUPPORTED`.

## Moving data safely

After authorizing both picks, the owner can start a job in an unsafe block.
Here `fs` and `store` are provider pointers. A true final argument requests a
move. For a copy pass false.

```tn
let start = core.transfer.begin_transfer(fs,store,who,source,destination,true)
if result_is_err(start): ret result_error(start)
let job = result_value(move(start))
```

Keep the scoped job alive between turns. Call `job.step()` once per turn or
`job.cancel()` to stop. Read `job.status()` for length, logical bytes copied
and verified, phase, error, publication and removal flags. Dropping an
unfinished job releases its reservation and reader. The [sparse fixture](../TEZZ/tests/io_t5/transfer/sparse.tn)
shows a complete loop.

1. A same-volume move validates the destination stamp and renames the
   existing object in one namespace operation.
2. A copy or cross-volume move reserves a private temporary object.
   It checks both identities and revisions between steps. Positive short
   writes advance only the accepted prefix. Zero progress before EOF or
   an excessive byte count fails the job.
3. The provider checks length, flushes and reads back the destination.
   Verification skips a hole only when both streams describe a hole.
   Publication rechecks the destination and changes its visible name
   in one operation.
4. A move revalidates both objects after publication, then removes the
   source. A late cancellation or failure leaves the source in place.

| Terminal phase | Caller action |
| --- | --- |
| `TRANSFER_DONE` | Inspect `removed` to distinguish successful move and copy |
| `TRANSFER_FAILED` | The job published nothing. Preserve the source and report the cause |
| `TRANSFER_RETAINED` | Report publication and incomplete source removal. Recheck both paths before retrying, since another writer may have changed the destination |

The provider reclaims only unretained objects. A Trash ticket belongs to
its owner. Restore refuses a conflicting name. Purge frees the bytes after
the last pin closes. `restart_files` restores flushed data and retains
published names and Trash while discarding unfinished stages and handles.
This simulates recovery at step boundaries. It cannot establish the drive's
behavior during an actual power loss.

## Processes, services and resource limits

The broker drives individual handlers, including a tested pipe echo handler.
Launch captures the image, arguments and environment before returning a
child ID. The broker may deliver a failure or cancellation. Completion
closes child endpoints, cancels timers and invalidates shared regions. The
parent can drain output, then reap the signed exit status once. A service
restart gets a fresh identity. No ambient host environment is inherited.

| Resource | Disposable provider limit |
| --- | --- |
| Namespace | Two volumes, 16 objects, 24 picks and 16 readers |
| Store | 40,000 bytes on x64 including checkpoints, 128 live pages of 128 bytes, logical length up to 2⁶³ − 1 |
| Async I/O | Eight requests of up to 256 bytes each, one pending read per picked reader |
| Copy working buffers | Two 128-byte buffers in the model, two 64 KiB buffers for the hosted test |
| Children | Four including unreaped exits, four arguments and two environment pairs, each span up to 32 bytes |
| Pipes and messages | 16 directional 32-byte rings, two 32-byte messages per inbox, explicit peer routes |
| Time and sharing | One monotonic timer per live child, two revocable regions of up to 128 bytes with checked reads and writes |

These limits deliberately make exhaustion and slot reuse easy to test.
They do not define deployed file sizes, process counts or disk throughput.

## Evidence

The [portable runner](../TEZZ/tests/io_t5/check.py) verified 22 programs
against exit 42 and empty output. The host was Windows ARM64 running
x86-64 PE binaries. Linux x86-64 used QEMU user mode under WSL. The full
run covered default settings,
disabled and combined shared optimization, each shared pass alone, and
two extra TEZX backend configurations. It also booted the default and
combined TEZX images in the unchanged SDK guest.

| Target | Passed |
| --- | ---: |
| Windows x86-64 PE | 220 |
| Linux x86-64 ELF via QEMU user mode | 220 |
| TEZX projected execution | 264 |
| **Total differential checks** | **704** |
| Separate TEZZOS guest executions | 44 |

- [Transfer faults](../TEZZ/tests/io_t5/transfer/interruption.tn) exercised 13 interruptions before publication and five after it. Checks include full storage, lost or replaced media, same-size edits, cancellation, competing publications, revoked access, restart and backing-slot reuse.
- [Rename and Trash](../TEZZ/tests/io_t5/transfer/rename.tn) checked an old reader, concurrent destination replacement, repeated abandonment, restore after restart and purge with a pin.
- [Chunk checks](../TEZZ/tests/io_t5/transfer/chunk.tn) rejected invalid ranges, overlapping buffers, stalls, impossible counts and mismatching bytes. [Scheduled reads](../TEZZ/tests/io_t5/transfer/scheduled.tn) used the [T4 pool](TEZX_T4_CONCURRENCY.md) to delay delivery, cancel a wait, revoke a completed read and accept a short read.
- [Sparse transfers](../TEZZ/tests/io_t5/transfer/sparse.tn) covered lengths 0, 1, 2,147,483,667, 4,294,967,311 and 9,223,372,036,854,775,807. The unaligned 257-byte span starts at byte 123. Injected read and write limits were 29 and 13 bytes. Each target occupied at most 512 payload bytes.
- The [hosted runner](../TEZZ/tests/io_t5/large/check.py) generated 2,147,483,667 dense bytes in a private temporary directory. The [Windows adapter](../TEZZ/tests/io_t5/large/dense.tn) copied and reread them through the same chunk loop. Python independently verified both complete lengths and SHA-256 values. Both files matched `929da4258a131bf011032ba0f2c61af87e4cabc8c2929bd9c4e1d9cf3a69d4fc`. This checks buffered host I/O and byte integrity. It makes no power-loss guarantee.

### Compatibility checks

| Existing suite | Result with the T5 SDK |
| --- | --- |
| [T1 optimizer](../TEZZ/tests/optimizer_t1/run.py) | 261 program and mode checks passed with timing disabled |
| [T2 ABI](../TEZZ/tests/abi_t2/run.py) and [loader](../TEZZ/tests/abi_t2/limits.py) | 1,344 checks and C bridges passed. The loader suite passed 100 expected rejections, ten provider checks, ten archived images checked against T0 hashes and 26 current guest launches |
| [T3 lifetime and core](../TEZZ/tests/core_t3/check.py) | 1,408 checks and 44 guest runs passed |
| [SDK inventory](../TEZZ/tests/core_t3/inventory.py) | 324 imports built and six returned expected diagnostics. Three reachable calls built and ten returned expected diagnostics |
| [T4 concurrency](../TEZZ/tests/concurrency_t4/check.py) | The first guest run returned 3 at the timer fixture's 1 ms wait. An unchanged full rerun passed 320 checks, 16 expected rejections and 56 guest launches |
| [T4 hosted](../TEZZ/tests/concurrency_t4/hosted/README.md) | 214 Windows and 134 Linux executions passed, plus ten expected rejections per host |
| [T4 guest workers](../TEZZ/tests/concurrency_t4/guest/README.md) | 54 launches passed with one, two and four virtual CPUs. The application still runs on the boot CPU |

The [timer fixture](../TEZZ/tests/concurrency_t4/tasks/timer.tn) depends
on guest scheduling. The initial failure remains an observed timing
variation. No timeout or pass criterion changed during the rerun.

## Reproduce

Use the [T4 prerequisites](TEZX_T4_CONCURRENCY.md) and fresh output
directories. The dense test requires about 4.5 GiB of free space including
headroom. Add `--small` for a smoke test only.

```powershell
$cc = "build/t4/compiler/TEZZC/tezzc.exe"
$rt = "build/t4/final-rt"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
python -B TEZZ/tests/io_t5/check.py --tezzc $cc --runtime-dir $rt --guest $vm --out build/t5/repro --full
python -B TEZZ/tests/io_t5/large/check.py --tezzc $cc --runtime-dir $rt --out build/t5/repro-dense
python -B TEZZ/tests/core_t3/inventory.py --tezzc $cc --out build/t5/repro-inventory
```

Each runner writes a local `report.json`. This run used `build/t5/final`,
`build/t5/dense-real` and `build/t5/inventory` respectively. The compiler digest was
`0fa1aff4c50847b2dd9ba3b8da239f8ecfeac2fe950cea29857b0b5c4335d694`.
The guest ISO digest was
`1afdf35760fc0fd852bbd12c8ae7d29944635f0c8b5a0f691e98d1d020cb78f1`.
The portable report records both runtime digests, component hashes,
per-mode inputs and images. The dense report records the adapter, byte
loop and generated executable hashes.

## T6 handoff

Reuse the short-I/O, ticket, grant and bounded work contracts for networking
and streaming. Treat an interrupted download as a private stage until length
and integrity checks pass. Keep a network request responsive alongside a
bulk stream. Require an explicit trusted provider for endpoint grants and
TLS. T7 can use the picked handles once its event interface is ready.

For rollback, restore the T4 core module set, matching umbrella manifest and
lock entry together, then rebuild dependent applications. There is no disk
format or TEZX ABI migration. Keep the Build 100 release on hold.
