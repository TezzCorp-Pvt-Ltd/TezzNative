# T3 portable core tests

Run from the repository root with Python 3 and assertions enabled. Start with
the [T2 prerequisites](../abi_t2/README.md) and a current x64 compiler.
Use fresh output directories. The scripts disable the build cache and keep
the package cache in each output directory.

```powershell
$cc = "build/t3/host/TEZZC/tezzc.exe"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
python -B TEZZ/tests/core_t3/check.py --tezzc $cc --runtime-dir build/t3/host/TEZZC/bin --out build/t3/full --full --guest $vm
python -B TEZZ/tests/core_t3/inventory.py --tezzc $cc --out build/t3/inventory
```

- Omit `--runtime-dir` if the SDK already contains matching hosted runtimes.
  When supplied, the directory must contain `tnrt.dll` for PE and
  `libtnrt-native.so` for Linux. A TEZX-only run needs neither library.
- Omit `--guest` for a faster run with the TEZX execution harness alone.
  Use `--target tezzos-x86_64 --case portable_transaction` to isolate
  the allocation and cleanup test. Omit `--full` to skip the individual
  IR pass configurations.
- Every one-level subdirectory's `*.tn` file contributes a program. A
  sibling `*.diag.txt` specifies the diagnostic substring for a rejected
  program. Other local programs must exit with 42 and no output. The runner
  also includes the original string probes, five scoped regressions and
  [generated Unicode cases](text/README.md).
- [Storage fixtures](memory/README.md) use local providers and counters.
  [Inventory](inventory.py) checks the SDK index, the legacy project lock,
  isolated imports and a selection of calls. Each output folder retains
  `report.json`. The checked-in [summary](results.json) records the
  input digests, expected observables and guest image digests.

## Cross-building on Windows ARM64

The recorded PE run used an x64 compiler process so the compiler could load
the x64 runtime during verification. Stage a fresh copy of the compiler
sources to keep the host SDK and its runtime binaries intact.

```powershell
$stage = "build/t3/host/TEZZC"
New-Item -ItemType Directory -Path $stage -Force
foreach ($part in 'CMakeLists.txt','src','include','tests','third_party','runtime','lib','tools') {
    Copy-Item -LiteralPath "TEZZC/$part" -Destination $stage -Recurse
}
cmake -S $stage -B build/t3/host/win -G "Visual Studio 18 2026" -A x64
cmake --build build/t3/host/win --config Release --target tezzc --parallel 6
```

For the Linux checks on this machine, the full cross-build picked up
ARM64 dependencies. The test used an x64 shared object built from the
compiler's runtime sources with only the three symbols needed here.
Keep this test library in the staging directory. Never distribute it as
a general SDK runtime.

```powershell
Set-Content -LiteralPath build/t3/host/runtime.map -Encoding Ascii -Value '{ global: tn_strcmp; tn_native_malloc; tn_native_free; local: *; };'
wsl -e sh -c 'cd build/t3/host && x86_64-linux-gnu-gcc -shared -DTN_NATIVE_X64_ABI=1 -ITEZZC/include -fPIC -O2 -ffunction-sections -fdata-sections TEZZC/src/tnrt.c TEZZC/runtime/native_alloc.c -Wl,--version-script=runtime.map,--gc-sections,-z,defs -o TEZZC/bin/libtnrt-native.so'
```

Run the two gates above after staging. See the [phase report](../../../docs/TEZX_T3_MEMORY.md)
for the related regression suites and remaining limits.
