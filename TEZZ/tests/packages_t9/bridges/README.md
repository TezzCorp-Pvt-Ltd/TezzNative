# T9 C and Python bridges

Use the [provider module](../../../lib/core/providers.tn) as a standalone
host library with no entry point. The [runner](check.py) uses the compiler's
[C header](../../../../docs/C_ABI.md) and
[CPython extension](../../../../docs/PYTHON_BRIDGE.md) generators.
These artifacts are for their matching hosts. TEZX applications retain
static TezzNative code and the SDK service bindings.

From the repository root, supply a new output directory and use CPython
with assertions enabled, setuptools, matching Python development files,
a C11 compiler for the interpreter, Clang and LLVM's archive tool.

```powershell
python -B TEZZ/tests/packages_t9/bridges/check.py --tezzc build/t9/compiler/TEZZC/tezzc.exe --out build/t9/repro/bridges
```

The test generates C and Python sources with `--emit-native --freestanding`
twice in separate directories. It compares the two sets of generated source,
headers, ABI and Python manifests, object and deterministic `llvm-ar rcsD`
archive. It then links the [C caller](caller.c) against that archive and
builds a CPython extension in place with the generated `setup.py`.
An [isolated Python process](pyclient.py) loads the exact new binary by path.
No module is installed. The report records the targets separately.

| Tested host | Observed result |
| --- | --- |
| Windows ARM64 Clang, C11 | 3,708-byte `libproviders.a`. `ProviderSession` has 48 bytes and eight-byte alignment. The caller checks every field offset, by-value passing, token preservation, role transitions and rejected lengths. |
| Windows x64 CPython 3.14.6 with x64 MSVC | Eight scalar helpers wrapped. The manifest explicitly skips `preflight` and `validate` because Python record parameters are unsupported. Wrong types and out-of-range signed integers raise exceptions. |
| Cross-bridge comparison | Service version, extension mask and rights agree across 43 values, covering the 39 assigned numbers and four unassigned or out-of-range cases. |

A reproducible generated source and archive comparison applies to the
same compiler, toolchain and host target. The linked Python binary and
executables may contain linker metadata, so binary reproducibility for
those outputs remains unqualified. No runtime library, Python interpreter,
foreign object or device access is added to the TEZX image.
