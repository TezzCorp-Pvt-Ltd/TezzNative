# Calling TezzNative from Python

Use `tezzc pyext` to build an extension for CPython. With `--emit-native`,
the compiler generates the native implementation and the wrapper from the
same source. A library can omit `main`. A program can keep its `main`,
which is excluded from the Python API.

## Build a working example

Install Python development headers, setuptools and a compatible C11 toolchain.
Match the C compiler to the Python interpreter architecture. For example,
Windows x64 Python on an ARM64 computer needs an x64 extension.

Run these commands from the repository root with the SDK on PATH.

```sh
tezzc pyext TEZZ/tests/conformance/python_bridge/native_values.tn build/values --module tn_values --emit-native --freestanding
cd build/values
python setup.py build_ext --inplace
python -c "import tn_values as m; print(m.call_helper(40))"
```

The last command prints `42`. The example uses `--freestanding` to omit
the default prelude. Callers that rely on prelude modules can omit this flag.
Run `python -m pip install .` in the output directory to install into the
active environment.

```python
import tn_values

data = bytearray(b"abc")
previous = tn_values.exchange(data, len(data), 90)
assert previous == 99
assert data == b"abZ"
```

## Generated files and external objects

| File | Purpose |
| --- | --- |
| `tn_values_pyext.c` | CPython argument conversion, buffer lifetime and return conversion |
| `tn_values.h` | Public C signatures for wrapped functions |
| `tn_values_native.c` | Optimized IR lowered to C and typed entry points, generated with `--emit-native` |
| `setup.py` | setuptools extension definition |
| `pyext_manifest.tnx` | Wrapped signatures and skip reasons |
| `README.md` | Build and ownership notes |

The native emitter starts at every wrapped function and includes reachable
helpers. The generated C implementation requires definitions for any external
libraries it calls. The verified example is self-contained. Keep exported
names valid in both Python and C and avoid names reserved by the C runtime.

For an existing implementation, omit `--emit-native` and set
`TEZZ_NATIVE_OBJECTS` to matching object paths or `TEZZ_NATIVE_LIBRARIES`
to library names. Separate entries with the platform's path separator.
Avoid linking two definitions of the same function.

## Ship an extension with a native dependency

Declare the provider's [C imports](C_ABI.md#calling-c-from-a-generated-library)
in the root module. Use absolute paths for build inputs. Separate multiple
entries with `;` on Windows or `:` on Linux.

| Setting | What to supply |
| --- | --- |
| `TEZZ_NATIVE_LIBRARIES` | Linker names such as `tezz_external_fixture` |
| `TEZZ_NATIVE_LIBRARY_DIRS` | Directories holding the import library or linker symlink |
| `TEZZ_NATIVE_RUNTIME_FILES` | Redistributable DLLs or Linux shared objects to copy beside the extension |
| `TEZZ_PY_ABI3` | Set to `1` for the CPython 3.11 limited API. The default `0` builds for the current interpreter. |

For example, from the repository root on Linux with pip, setuptools and
wheel installed, build the [sample provider](../TEZZ/tests/conformance/python_bridge/support/external.c)
and a wheel that calls it.

```sh
(
    dir="$PWD/build/provider"
    mkdir -p "$dir"
    export TEZZ_NATIVE_LIBRARY_DIRS="$dir"
    export TEZZ_NATIVE_LIBRARIES=tezz_external_fixture
    export TEZZ_NATIVE_RUNTIME_FILES="$dir/libtezz_external_fixture.so.1"
    cc -shared -fPIC -Wl,-soname,libtezz_external_fixture.so.1 \
        TEZZ/tests/conformance/python_bridge/support/external.c -o "$TEZZ_NATIVE_RUNTIME_FILES"
    ln -sf libtezz_external_fixture.so.1 "$dir/libtezz_external_fixture.so"
    tezzc pyext TEZZ/tests/conformance/python_bridge/support/external.tn "$dir/extension" \
        --module tn_external --emit-native --freestanding
    cd "$dir/extension" || exit 1
    TEZZ_PY_ABI3=1 python -m pip wheel --no-deps --no-build-isolation .
)
```

On Windows, link against the matching `.lib` and list the `.dll` as the
runtime file. On Linux, the extension looks beside itself using `$ORIGIN`.
Match each file name to its SONAME. Include transitive libraries explicitly
and set their own search paths as needed. Give the libraries project-specific
names to avoid collisions with other installed wheels. Missing files and
duplicate runtime names stop the build.

Use a GIL-enabled CPython 3.11 or newer to build `cp311-abi3` wheels.
Each wheel still targets one operating system and CPU architecture.
Check the ABI of any additional native objects separately. A local Linux
build does not certify a manylinux tag.

## Supported values and ownership

| TezzNative signature | Python contract |
| --- | --- |
| `int`, `i8` through `i64`, `u8` through `u64` | Integers must fit the declared width. Invalid ranges raise `ValueError` or `OverflowError`. |
| `bool` | Accepts Python `bool` and returns `bool`. |
| `f32`, `float`, `f64` | Python float, rounded to the declared precision. |
| `*char` or `*u8` followed by an integer count | Contiguous buffer and explicit byte count. The count must be between zero and the available byte length. |
| `void` return | Python `None`. |

Writable buffers are borrowed for the duration of the call. Read-only input
is copied into temporary storage, so writes to that copy are discarded.
The wrapper releases acquired views and copies on normal return and on
argument conversion failures. Never retain the pointer after returning or
access bytes outside the supplied count. Native code still runs in the
interpreter process and must respect its own memory and arithmetic contracts.

**Migration.** Unpaired byte pointers are now skipped. Add an integer byte
count immediately after each pointer and pass it at the Python call site.
For example, `fn first(data:*char, count:int) -> int` takes two arguments.
Check the manifest for skipped functions before upgrading callers.

The bridge excludes pointer returns, by-value structs, function parameters
of callback type, narrow floating formats, asynchronous functions, generic
templates, methods, unsafe functions, external declarations and kernels.
These exclusions apply to Python-visible signatures. A wrapped function
can call a C provider internally.

## Reproduce the integration checks

From the repository root, use a Python environment with setuptools and
the matching development headers. This command builds a fresh extension
and checks it in three isolated CPython processes.

```sh
python benchmarks/interop/pyext.py --compiler TEZZC/tezzc.exe --out build/verification/pyext --cc clang
```

On Linux, supply the Linux compiler path and `--cc gcc`. The optional `--cc`
argument also compiles the hosted C callback and buffer-ownership test.
The benchmark checks reference counts, view release after conversion errors,
mutable and immutable inputs, integer boundaries, floating-point precision,
negative zero, NaN and infinity. Its timing includes Python loop overhead.

Add `--wheel` to build a wheel with the current interpreter, install it into
an empty temporary directory and run the same checks against the installed
extension. Install pip, setuptools and wheel in the build environment first.
The test disables network package lookup, dependency installation and the
pip cache. It verifies the imported module's path in each isolated process.
The JSON report records the wheel filename and interpreter version.

Test an external provider on Windows or Linux with the matching compiler path.

```sh
python benchmarks/interop/external_wheel.py --compiler TEZZC/tezzc.exe --abi3 --keep-wheel --out build/verification/external
```

The test deletes the build inputs, installs the wheel offline, checks that
removing the provider breaks import, then restores it for three isolated
processes. Omit `--abi3` to exercise the interpreter-specific build.

The [verification record](LANGUAGE_STABILITY.md#phase-2-verification) covers
Windows x64 CPython 3.11 through 3.14, Windows x86 and ARM64 CPython 3.14,
and Linux x64 and ARM64 CPython 3.14.
The generation-only checks remain available through
`TEZZ/tests/conformance/run-python-bridge.ps1` and `run-python-bridge.sh`.

## Linux distribution wheels

A local `linux_*` wheel records the build platform. To distribute a limited-API
extension, build once per architecture from a clean generated directory.
Set up any external libraries using the variables above. Check the policy
before and after repair.

```sh
TEZZ_PY_ABI3=1 python3 -m pip wheel --no-deps --no-build-isolation -w local .
python3 -m auditwheel show local/*.whl
python3 -m auditwheel repair --only-plat --plat manylinux_2_28_$(uname -m) -w dist local/*.whl
python3 -m auditwheel show dist/*.whl
```

If the requested policy fails, rebuild with compatible dependencies and a
suitable toolchain. Renaming a file does not change its binary requirements.
Check redistribution terms for bundled libraries.

### Reproduce the offline installs

Run the [distribution check](../benchmarks/interop/linux_distribution.py)
as an ordinary user on Linux x64 or ARM64. It needs a C compiler, Python
development headers, pip, setuptools, wheel, auditwheel, patchelf, APT,
dpkg-deb, debian-archive-keyring, chroot and unprivileged user and network
namespaces. Use a Linux filesystem for temporary files. Run from the checkout.

```sh
python3 benchmarks/interop/linux_distribution.py --compiler TEZZC/tezzc --out build/verification/linux-wheels
```

APT downloads Debian 12 and 13 packages into temporary directories.
The check extracts them without installing them on the host. It verifies
archive checksums and wheel tags, disables networking for the target,
and installs both wheels with pip using `--no-index --no-deps`. A missing
provider must produce an import error naming the library. After restoration,
each extension runs in three fresh Python processes. The output includes
both wheels and a JSON report with SHA-256 hashes and target versions.

The [tested matrix](LANGUAGE_STABILITY.md#phase-2-verification) covers
Debian glibc 2.36 and 2.41 under WSL. It leaves runtime testing on glibc
2.28, other distributions, musl and free-threaded CPython open.
