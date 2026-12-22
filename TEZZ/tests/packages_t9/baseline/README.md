# T9 image comparison with N10

The three current TEZX image digests differ from the archived Build 100
examples. Both sets reproduce from identical TezzNative application files
and SDK bindings when built with their respective compiler.

## Evidence

The [comparison runner](check.py) checks the original Windows SDK's
`SHA256SUMS` against the hash recorded in [N10 qualification](../../../../TEZZ-OS/docs/tezx/n10-sdk.json)
and verifies every one of its 63 files before use and after the builds.
It uses the archived SDK's project builder and the same `--repro --verify
--tezdbg` settings for both compilers. Both builds use copies of the T9
projects. All source and binding hashes must match the archive.

The original compiler (`44019c695abf`) reproduces the complete image
hashes in the [published fixture set](../../../../TEZZ-OS/docs/tezx/n10-sdk-fixtures-v1.json).
The current compiler (`c28e19d84753`) reproduces the T9 raw images.
The new [IR builder](../../../../TEZZC/src/ir.c) lowers root definitions
first in `ir_build_graph`. It then follows call and address references to
imported functions in `ir_follow_dependencies`. Unreferenced imported
functions disappear from these images.

| Example | Mapped function identities N10 → T9 | RX bytes N10 → T9 | File bytes N10 → T9 | Mapped span saved |
| --- | ---: | ---: | ---: | ---: |
| Calculator | 59 → 52 | 70,063 → 69,057 | 81,976 → 77,880 | 4,096 |
| Reminder | 21 → 6 | 12,409 → 2,335 | 20,567 → 8,279 | 12,288 |
| Text Find | 45 → 37 | 78,795 → 76,113 | 86,519 → 82,423 | 4,096 |

For each retained source file and function pair, the sequence of source
lines and mapped byte lengths matched. The omitted imported ranges account
for exactly 1,006, 10,074 and 2,682 executable bytes respectively. For
example, Reminder no longer includes the 6,907-byte `os/gui.tn` item
function. Page alignment reduces the aggregate file sizes and mapped
spans by 20,480 bytes each. The read-only and writable data payloads,
memory lengths, alignment, permissions, entry RVA and ABI matched.

Equal range lengths do not prove identical instructions or runtime behavior.
The new images require their own verification and approval. Keep the N10
fixtures and signed artifacts intact. The runner never signs, deploys or
executes a TEZX image.

## Reproduction

First run the [T9 example builds](../packages/check.py). On Windows,
use a fresh output directory separate from the archived SDK and those
build results. Run from the repository root with Python assertions enabled.

```powershell
python -B TEZZ/tests/packages_t9/baseline/check.py --tezzc build/t9/compiler/TEZZC/tezzc.exe --cross build/t9/cross --sdk TEZZ-OS/build/tezx-n10/sdk --out build/t9/repro/baseline
```

The output contains the local comparison builds and `report.json` with
the two sets of hashes, segment descriptions and every removed function.
This is a regression check for this pair of compilers. Keep the original
SDK available to reproduce it. Without that archive the comparison cannot
be verified.
