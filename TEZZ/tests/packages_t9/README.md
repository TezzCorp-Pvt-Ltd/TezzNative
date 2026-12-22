# T9 private SDK checks

[Results and scope](../../../docs/TEZX_T9_PACKAGES.md) ·
[Provider reference](providers/README.md) · [C and Python](bridges/README.md) ·
[Image checks](readers/README.md) · [N10 comparison](baseline/README.md) ·
[Lifecycle](lifecycle/README.md)

## Run the nine suites

Run from the TezzNative root with Python assertions enabled and a new output
directory. The complete runner targets Windows. It executes the pinned N10
Windows compiler for comparison, uses WSL for Linux x64 and boots a local
x64 QEMU guest. The individual suites describe their own requirements.

- Use the current TEZZC and TEZZ-OS development trees, including the private
  SDK, scratch fixtures, kernel sources and BearSSL. The companion Git base
  revisions alone lack some of these files. The archived Windows SDK must
  contain its original 63 files and `SHA256SUMS`. Only run trusted inputs.
- Install CMake, MSVC x64, Clang, LLVM archive tools, CPython with matching
  development headers, `setuptools`, `cryptography` and `qemu-system-x86_64`.
  Set up WSL and the two test runtimes per [T6](../network_t6/README.md#build-test-inputs).
  Use a fresh compiler built from the current sources. The installed compiler
  may lack `imports` and library-only ABI inspection.
- Use scratch space outside the original SDK. The tests stage copies, generate
  throwaway preview keys in a temporary directory and retain public fixtures
  and reports in the chosen output. Never supply an update signing key.

```powershell
$base = "build/t9/compiler"
$stage = "$base/TEZZC"
New-Item -ItemType Directory -Path $stage -ErrorAction Stop | Out-Null
foreach ($part in 'CMakeLists.txt','src','include','tests','third_party','runtime','lib','tools') {
    Copy-Item -LiteralPath "TEZZC/$part" -Destination $stage -Recurse -ErrorAction Stop
}
cmake -S $stage -B "$base/win" -G "Visual Studio 18 2026" -A x64
if ($LASTEXITCODE) { throw "CMake configuration failed" }
cmake --build "$base/win" --config Release --target tezzc --parallel 6
if ($LASTEXITCODE) { throw "Compiler build failed" }
$cc = (Resolve-Path "$stage/tezzc.exe").Path
$rt = "build/t6/rt"
$archive = "TEZZ-OS/build/tezx-n10/sdk"
$vm = "$archive/bin/sdk.iso"
$out = "build/t9/replay"
python -B TEZZ/tests/packages_t9/check.py --tezzc $cc --runtime-dir $rt --guest $vm --archive $archive --out $out
```

[The runner](check.py) stops on the first failed stage, requires matching
compiler and guest digests and writes `$out/report.json`. It indexes the
individual reports by SHA-256 and records elapsed seconds. A partial result
has `passed` set to false. Fresh keys will change signed fixture bytes.
Compare raw TEZX and unsigned package digests for reproducibility.

## Static library

[The library specification](static/library.json) lists every direct import,
including empty dependency lists, for five TezzNative modules. Version 1 of
[the packer](../../../tools/tezx_static.py) accepts trusted sources, up to
64 modules and an 8 MiB archive. The JSON archive contains UTF-8 sources
normalized from CRLF to LF and freestanding ABI documents. Code generation
runs at consumer build time. No runtime linker is needed.

```powershell
$spec = "TEZZ/tests/packages_t9/static"
$pin = "fe0b76ec0f05a36b493f5f2d73c5ade185cb6346b00b34cd4647f32d158611de"
python -B tools/tezx_static.py pack --tezzc $cc --spec "$spec/library.json" --lib TEZZ/lib --out "$out/library.json"
python -B tools/tezx_static.py link --tezzc $cc --library "$out/library.json" --sha256 $pin --entry "$spec/audio.tn" --out "$out/audio.tezx"
& $cc inspect-tezx "$out/audio.tezx" --json
```

Use an independently reviewed archive pin. To update a module, check
`tezzc imports`, review its normalized source digest and compare
`tezzc abidump module.tn module.tnx --freestanding` with the old exported
types. The source pin also covers constants omitted from the C ABI.
Review any dependent ABI changes, version the library and update pins
together. Link verifies the dependency graph and calls `abiverify` on
each module before building the consumer. The [negative checks](static/check.py)
cover a changed enum number, type drift, target mismatch, missing imports,
cycles and invalid bindings.

## Inspect the signed examples

[The cross-build](packages/check.py) uses separate project roots for
Calculator, Reminder and Text Find. It builds 1.0.0 and a 1.0.1 upgrade
with a new resource. To repeat the offline decision for Calculator after
the full run, use the generated test policy only with these disposable
fixtures.

```powershell
$pkg = "$out/packages/packages"
python -B tools/tezx_packages.py "$pkg/local.calculator.tez" --policy "$pkg/policy.json" --identity local.calculator --uid 1000 --os-version 0.1.39 --os-build 100
```

[The verifier](../../../tools/tezx_packages.py) checks against a snapshot
of an independently supplied policy and public keys. Never use a policy
supplied by an untrusted package. A successful decision applies only to
the returned digest and target. The kernel must recheck staged bytes,
the current grant and user consent before use. The command performs no
installation or launch. This test profile cannot approve a public release.
