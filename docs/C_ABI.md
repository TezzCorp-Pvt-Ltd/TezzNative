# TezzNative C ABI

Use `cheader` for layout checks. Add `--emit-native` to generate an implementation
that C code can call. The [stability record](LANGUAGE_STABILITY.md#phase-2-verification)
lists the tested compiler and platform combinations.

`cheader`, `abidump` and `abiverify` accept standalone library modules
without a `main` function. Executable builds still require an entry point.
`tezzc imports file.tn` lists explicit direct imports, one per line,
without loading the imported modules. The [T9 static library build](../TEZZ/tests/packages_t9/README.md#static-library)
checks these edges before loading the dependency graph and verifying its ABI.

## Pointer layout on Windows x86

The current compiler uses eight-byte TezzNative pointer slots on x86, x64
and ARM64. Direct `--link` calls and generated C adapters repack the
supported by-value record fields for Windows x86. Raw runtime imports
convert individual pointer arguments only. Do not reinterpret a
pointer-bearing TezzNative record as a C record in memory. A record with
a byte tag, pointer and i32
count occupied 24 bytes in all three tested TezzNative backends on x86.

## Passing records by value

From the repository root, with `tezzc` and Clang on PATH, run the complete
[TezzNative example](../TEZZ/tests/conformance/abi/support/by_value.tn)
with its [C caller](../TEZZ/tests/conformance/abi/support/by_value.c).

```sh
tezzc cheader TEZZ/tests/conformance/abi/support/by_value.tn records.h --emit-native records.c --freestanding
clang -std=c11 -O2 -I. records.c TEZZ/tests/conformance/abi/support/by_value.c -o records-test.exe
```

Run `./records-test.exe`. The caller passes a packet with a byte pointer,
two points, three samples, a double and a boolean. It checks both the
transformed return value and the unchanged original. The C packet occupies
56 bytes under Windows x86 MSVC and 64 bytes on the tested 64-bit targets.

- Place the generated `.h` and `.c` together or add the header directory
  to the compiler's include path. Regenerate both when signatures change.
  The host compiler supplies its normal C calling convention and layout.
- A library needs no `main`. The generator exposes concrete synchronous free
  functions in the root module. It skips `main`, externs, unsafe functions,
  methods, kernels, async functions and generic declarations or instances.
  Use distinct names valid in C and avoid collisions with the C headers.
- Supported signatures use fixed-width integers, `bool`, `f32`, `f64`,
  pointers to those scalars and plain records. Records may nest and may
  contain one-dimensional fixed arrays. Functions may also return `void`.
  The generator rejects pointer-to-record parameters and unsupported fields.
- Arguments and results copy by value. A pointer field copies the address
  only. Keep the pointee alive while either side uses it. Supply valid lengths
  and check null pointers before dereferencing. Never return pointers into
  a temporary argument or keep pointers to the generated scratch storage.
- The ordinary header and ABI manifest describe TezzNative storage.
  Generate the implementation too when crossing the host C ABI.

Use `python benchmarks/interop/records.py --compiler TEZZC/tezzc.exe --cc clang --out build/verification/records`
to test both optimization levels and rejected signatures. Use `--cc cl` in a
Visual Studio developer shell or `--cc gcc` with a Linux compiler.

## Calling C from a generated library

Declare each external function in the root module with `@abi("c")` and
`extern fn`. Call it inside `unsafe`. The generated header declares the
imports alongside the exports. Compile the provider against that header
and link the two translation units together.

```sh
tezzc cheader TEZZ/tests/conformance/abi/support/external.tn link.h --emit-native link.c --freestanding
clang -std=c11 -O2 -I. link.c TEZZ/tests/conformance/abi/support/external.c -o link-test.exe
./link-test.exe
```

In the [library](../TEZZ/tests/conformance/abi/support/external.tn),
`link_roundtrip` calls the [C provider](../TEZZ/tests/conformance/abi/support/external.c)
twice. The record is copied in each direction. Both copies still point to
the same caller-owned bytes. The host compiler chooses how to pass and
return the C record, including on Windows x86.

Pass a named exported function directly for a callback. Parameters can be
scalars, borrowed scalar pointers or plain records. Results can be scalar,
a plain record or `void`. For example, `link_install` accepts a
`fn(LinkPacket)->LinkPacket` callback. C stores the typed adapter address
and invokes it after registration returns. Each call gets a fresh record
copy. The pointer fields still borrow the original buffers. Keep those
buffers alive and unregister the function before unloading the library.
Closures and callbacks returning a pointer directly are unsupported.

This path uses the host C linker for `cheader --emit-native` and
`pyext --emit-native`. To import an existing shared library from a native
executable, use the direct linker below.

## Direct shared libraries

Use `--link` with `tezzc buildexe` or `tezzc run` to bind a reachable C
function to a specific DLL or Linux shared object. The compiler writes the
executable imports itself. You need a C compiler only to build the provider
if you do not already have one.

For example, save this provider as `values.c`.

```c
#ifdef _WIN32
__declspec(dllexport)
#endif
int add_pair(int left, int right) {
    return left + right;
}
```

Save the caller as `sample.tn`. Here C `int` corresponds to TezzNative
`i32`. TezzNative `int` is 64 bits.

```tn
@abi("c")
extern fn add_pair(left:i32, right:i32) -> i32

fn main() -> int:
    unsafe:
        let sum = add_pair(40 as i32, 2 as i32)
        say(sum as int)
    ret 0
```

In a Windows developer shell for the same architecture as the SDK, run

```powershell
cl /LD values.c /Fe:values.dll
tezzc run --native --link add_pair=values.dll sample.tn
tezzc buildexe sample.tn sample.exe --verify --link add_pair=values.dll
.\sample.exe
```

On Linux, run

```sh
cc -O2 -fPIC -shared values.c -o libvalues.so
tezzc run --native --link add_pair=./libvalues.so sample.tn
tezzc buildexe sample.tn sample --verify --link add_pair=./libvalues.so
./sample
```

Both the development run and the built executable print `42`. Use
`--link first,second=path` for multiple symbols from one provider. Repeat
the option for other libraries. Quote the whole binding when a path
contains spaces. Place program arguments after `--`. Explicit bindings
select native execution and require bytecode fallback to be off.

### Calling and deployment rules

- The tested targets are Windows x86 (cdecl), x64 and ARM64, plus Linux
  x64 and ARM64. Match the target architecture, calling convention and
  exact exported C names. The compiler checks that the exports are
  callable. It cannot infer parameter types or ownership from the binary.
- Use fixed-width integers, `bool`, `f32`, `f64`, borrowed pointers or a
  `void` result. Keep the pointee alive for the entire synchronous call.
  Memory allocated by a library must be freed with its matching allocator.
- Plain records may contain integers, booleans, `f32`, `f64`, scalar
  pointers, nested records and fixed arrays. Use the default C layout.
  The TezzNative record size must be 1, 2 or a multiple of 4 bytes through
  256 bytes. On Windows x86 the compiler repacks eight-byte pointer slots
  into four-byte C addresses, including pointers inside arrays. Copying a
  record leaves the pointed-to storage shared. Pointers to records,
  pointer-to-pointer fields, packed C layouts and unions are unsupported.
- On ARM64 homogeneous floating-point records of up to four members use
  floating-point registers when available. Linux x64 classifies each
  eight-byte part separately and spills the whole record when either
  register bank lacks room. Use the generated library path above for
  callbacks. Wrap variadic functions in fixed-signature C functions.
- Each binding must name a reachable extern. SDK symbols are reserved.
  Up to eight distinct providers share the 256-import budget with the
  runtime. Each call supports up to 126 lowered argument slots, including
  any result address and x86 record expansion.
- The compiler places the named providers beside the executable. Keep
  those files and the SDK runtime files together when deploying. Supply
  any transitive dependencies separately. Use a fresh output directory
  when changing a provider with the same filename. A conflicting file
  causes an error. Explicit links recheck providers on every build.
- The [direct-link test](../benchmarks/interop/direct_link.py) builds two
  providers, checks arguments and return values, verifies failed builds
  leave an existing executable intact and tests immediate rebuilds.

## Hosted runtime declarations

The compiler checks declarations of known hosted runtime functions against
the [C signature inventory](https://github.com/TezzCorp-Pvt-Ltd/TEZZC/blob/main/src/native_signatures.h). Both
`@abi("c")` and `@abi("C")` select the C convention. Repeated or unsupported
conventions are errors. A conflicting declaration produces a diagnostic
at the declaration before execution or output generation.

For example, the correct local-port declaration is
`extern fn tn_net_local_port(sock:int) -> int`. A floating-point parameter
would pass the socket in the wrong register on ARM64.

- Use `i32` for C functions returning a signed 32-bit status, including
  the GGUF quantization functions. Widen it to `int` at the call site when
  needed. The error value `-1` stays negative.
- Pass `*f32` buffers to `ai_kernels` functions ending in `_f32`. Use
  `as f32` for scalar alpha and epsilon arguments. TezzNative `float` is
  binary64. Existing `tznum` matrix and normalization APIs keep their
  `*float` parameters and use binary64 kernels with native acceleration.
- Most pointers share one ABI class. The checks cannot prove that a pointer
  refers to enough live storage. The GGUF bridge also accepts integer
  addresses from the existing buffer API. Color arguments accept `int`
  and use the low 32 bits.

After changing exported runtime declarations, regenerate the table from
the repository root and review the changes.

```sh
python benchmarks/interop/native_signatures.py --write
python benchmarks/interop/native_signatures.py
python benchmarks/interop/check_runtime_abi.py --compiler TEZZC/tezzc.exe
```

The inventory covers declarations in the runtime sources. It does not
enable an import on a target without a matching provider. Freestanding
modules and user-defined C providers have separate contracts.

## Current Contract

- `int` lowers to signed 64-bit integer (`int64_t` in generated C headers).
- Fixed-width signed integers lower exactly: `i8` -> `int8_t`, `i16` ->
  `int16_t`, `i32` -> `int32_t`, `i64` -> `int64_t`.
- Fixed-width unsigned integers lower exactly: `u8` -> `uint8_t`, `u16` ->
  `uint16_t`, `u32` -> `uint32_t`, `u64` -> `uint64_t`.
- `float` lowers to 64-bit floating point (`double`).
- `char` lowers to unsigned 8-bit integer (`uint8_t`).
- `str` lowers to `uint8_t *`.
- Pointers are pointer-sized and aligned to 8 bytes on the current x64 release
  targets.
- Fixed arrays are inline storage in structs and keep the element alignment.
- Struct fields are laid out in declaration order with C-style alignment and
  tail padding to the maximum field alignment.
- Aggregate layouts are finalized after imports and forward declarations are
  complete, including nested fixed arrays and embedded base structs. `sizeof`
  and `alignof` use these completed layouts. Recursive pointer fields are legal;
  recursive by-value fields are rejected because they have no finite size.
- Function pointers are represented as native C function pointers when used
  through pointer types.

Packed or custom-aligned structs are not part of the stable contract yet. Use
the generated header and ABI manifest as the source of truth for every exported
layout.

## Tooling

Generate a C header:

```bash
tezzc cheader TEZZ/tests/conformance/abi/starter_abi.tn build/starter_abi.h
```

Generate a structured ABI manifest:

```bash
tezzc abidump TEZZ/tests/conformance/abi/starter_abi.tn build/starter_abi.tnx
```

Verify a program against a saved manifest:

```bash
tezzc abiverify TEZZ/tests/conformance/abi/starter_abi.tn build/starter_abi.tnx
```

The manifest uses schema `tezznative.abi.v1` and records:

- struct size and alignment
- every field name, offset, size, alignment, and type shape
- global value type shapes
- function names, extern flags, return type shapes, and parameter type shapes

## Calling C From TezzNative

Declare C functions with `extern fn` and `@abi("c")`:

```tn
@abi("c")
extern fn strlen(s:*char) -> int

fn main() -> int:
  ret strlen("hello")
```

The current ABI tests cover pointer parameters, by-value struct parameters,
fixed arrays inside structs, nested structs, scalar mixes, all fixed-width
integer C mappings, and `void` returns.

## Being Called From C

For TezzNative functions that should be called from C, generate a header with
`cheader` and include it from the C side. The header emits `_Static_assert`
checks for exported struct size and alignment so a C compiler catches layout
drift early.

Example TezzNative API:

```tn
struct AbiPair:
  left:int
  right:int

fn pair_add(p:AbiPair) -> int:
  ret p.left + p.right
```

Generated C callers should use the emitted `AbiPair` definition from
`tezzc cheader` instead of duplicating the layout manually.

## Release Gate

Before a C ABI surface is treated as release-ready:

- `TEZZ/tests/conformance/run-abi.ps1` must pass on Windows.
- `TEZZ/tests/conformance/run-abi.sh` must pass on Linux.
- Run both lanes locally with full `abiverify`.
- The public SDK archive must include the matching compiler, tests, docs, and
  source used to generate the ABI manifest.
