# T9 TEZX image and stack checks

Run from the workspace root with Python assertions enabled and Clang on
`PATH`. Use a fresh output path. The runner needs the companion TEZZ-OS
development tree with its N1 and N10 fixtures and kernel sources. Append
`--image PATH` once per additional known-good raw TEZX file. No package,
host signing key, physical disk or device is required.

```powershell
$cc = "build/t9/compiler/TEZZC/tezzc.exe"
$app = "build/t9/cross/packages"
python -B TEZZ/tests/packages_t9/readers/check.py --tezzc $cc --out build/t9/repro/readers --image "$app/local.calculator.tezx" --image "$app/local.reminder.tezx" --image "$app/local.textfind.tezx"
```

The [runner](check.py) compares the complete `inspect-tezx --json` result
against [SDK inspection](../../../../TEZZ-OS/tools/tezsdk/image.py). The
[loader fixture](loader.c) compares the
[kernel parser](../../../../TEZZ-OS/kernel/tezx_image.h) segment plan, span
and entry, or the first rejection diagnostic. Rejected images must leave
the allocator and scheduler untouched.

| Inputs | Accepted | Rejected |
| --- | ---: | ---: |
| [Published SDK corpus](../../../../TEZZ-OS/docs/tezx/n10-sdk-fixtures-v1.json), all 21 error kinds | 3 | 23 |
| [N1 cases](../../../../TEZZ-OS/scratch/test_tezx_n1.py) | 5 | 54 |
| T9 limits, holes, page rounding and leaf-table transitions | 6 | 6 |
| Fresh Calculator, Reminder and Text Find | 3 | 0 |

These are 100 comparisons including repeated images across corpora.
The new cases cover the 8 MiB file and 16 MiB mapped span simultaneously,
a one-byte file excess, a one-page span excess and task layouts ending
on pages 511, 512 and 513. File size and image size have separate limits.
Stack and launch record pages sit beyond the mapped image.

For each of the 17 successful plans, the fixture compiles and calls the
kernel's [native_start and native_map](../../../../TEZZ-OS/kernel/tezx_task.h),
[native_create](../../../../TEZZ-OS/kernel/tezx_threads.h) and
[native_permissions](../../../../TEZZ-OS/kernel/tezx_selftest.h).
The generated `layout.h` and `mapping.h` retain the exact contiguous
source sections used in the test. The host supplies synthetic CPU admission,
physical memory, direct-map operations and scheduling. Checks cover
backing bytes, zero-fill, page permissions, unmapped gaps, both initial
stack pointers, child stack clearing, and two writable non-executable
64 KiB stacks each preceded by a 4 KiB unmapped guard.

The C fixture never activates the generated tables or executes input
bytes. Actual CPU fault delivery and physical isolation require separate
guest or hardware tests. The report records the compiler, SDK and kernel
input hashes, per-case image digest, size, span and result. TEZ2 package
admission and signature verification are separate from image validation.

## Stack execution in QEMU

With the compiler set above, the unchanged SDK ISO and
`qemu-system-x86_64` on `PATH`, run the separate [guest test](stack.py).

```powershell
python -B TEZZ/tests/packages_t9/readers/stack.py --tezzc $cc --guest TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso --out build/t9/repro/stacks
```

The [trusted program](stack.tn) keeps a 60 KiB local alive on the main
thread while its worker uses another 60 KiB local. Each thread checks
distinct values at both ends of every 4 KiB chunk. The default and
combined optimization builds both returned 42 without output. Both also
rejected a 64 KiB local at compile time because the frame needs additional
storage. This check uses valid stack accesses only. The hosted PTE test
above supplies the separate evidence for guard placement.
