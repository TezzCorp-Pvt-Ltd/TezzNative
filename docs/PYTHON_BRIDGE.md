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
Build wheels separately for each interpreter and architecture.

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

The [verification record](LANGUAGE_STABILITY.md#phase-2-verification) covers
Windows x64 CPython 3.11 through 3.14, Windows x86 and ARM64 CPython 3.14,
and Linux x64 and ARM64 CPython 3.14.
These are local platform wheels. Distribution across other Linux systems
still requires checking their shared libraries and supported platform tags.

The existing generation-only checks remain available through
`TEZZ/tests/conformance/run-python-bridge.ps1` and `run-python-bridge.sh`.
