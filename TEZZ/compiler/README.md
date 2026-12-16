# TezzNative bootstrap compiler

The experimental compiler in this directory can rebuild itself from
`tezz.tn` and its local imports. It emits portable C11. A host C compiler
still creates the executable. The production `tezzc` compiler, SDK and
language features outside this subset still depend on TEZZC.

## GPU kernels

The bootstrap compiler also accepts `emit-ptx <kernel.tn> <new-file.ptx>`.
The [PTX backend and NVIDIA driver guide](../../docs/NATIVE_PTX.md) covers
offline compilation, native memory transfers, in-memory launches and tests.
The optional driver module stays outside the compiler's import tree.

## Rebuild from source

Run these commands from the repository root with fresh output names. The emitter refuses an existing destination.

```sh
tezzc buildexe TEZZ/compiler/tezz.tn seed --verify
./seed emit-c TEZZ/compiler/tezz.tn first.c
cc -std=c11 -O2 first.c -o first
./first emit-c TEZZ/compiler/tezz.tn second.c
cc -std=c11 -O2 second.c -o second
./second emit-c TEZZ/compiler/tezz.tn third.c
cmp first.c second.c
cmp second.c third.c
```

On Windows, use executable names ending in `.exe` and run from a
developer shell with Clang or Visual Studio. For example, in PowerShell
with MSVC available, run the following in a fresh checkout.

```powershell
tezzc buildexe TEZZ/compiler/tezz.tn seed.exe --verify
.\seed.exe emit-c TEZZ/compiler/tezz.tn first.c
cl /nologo /std:c11 /O2 /Brepro first.c /Fe:first.exe /link /Brepro
.\first.exe emit-c TEZZ/compiler/tezz.tn second.c
Get-FileHash first.c, second.c
```

The published library archive includes the generated
`TEZZ/compiler/bootstrap.c`. To start without an installed SDK,
compile that file with your C compiler and use the executable in place
of the seed. No TezzNative runtime DLL is required by the rebuilt stages.
The generated program uses the host C runtime for memory, files,
command-line arguments and printing.

## Compile an example

Save this as `sample.tn`.

```tn
fn main() -> int:
    say(factorial(10))
    ret 0

fn factorial(n:int) -> int:
    if n < 2:
        ret 1
    ret n * factorial(n - 1)
```

```sh
./second lex sample.tn
./second emit-c sample.tn sample.c
cc -std=c11 -O2 sample.c -o sample
./sample
```

The example prints `3628800`. The declaration pass resolves the forward
reference to `factorial`. The second pass checks the body and emits
numbered C temporaries, preserving argument order and short-circuit logic.

## Scope and limits

- Each entry file defines `fn main() -> int`. Other functions can take
  typed parameters and return a value or omit the return type. Forward
  calls, recursion, record parameters and record results are supported.
- Put imports first. Use `import "./lib/helper.tn"` and call
  `helper.name(...)`. Dependency paths must begin with `./` and use
  identifier components. Calls use the filename stem of a direct import.
  Cycles and ambiguous aliases are rejected. Record names and integer
  constants share a translation unit. Keep those names unique.
- Types include `int`, `u64`, byte values, `bool`, `str`, records, fixed
  array fields and single-level pointers. Use decimal integer literals.
  Arithmetic wraps in 64 bits. Signed division truncates toward zero.
  Division by zero and invalid fixed-array indices terminate with an error.
  Raw pointers and strings require valid storage and lifetimes.
- The statement subset includes local declarations, assignment, integer
  compound updates with `+=`, `-=` and `*=`, `if`, `else if`, `else`,
  `while`, `break`, `continue`, `unsafe`, `say` and `ret`. Record
  initializer fields follow declaration order. Use `strcmp` for string
  content comparisons.
- The host interface includes `len`, `strcmp`, `arg`, `args_count`,
  `to_str`, `malloc` and `free`. Import `io` for `read_all`,
  `file_size_bytes`, `file_exists` and `write_all_bytes`. This is a
  limited interface. It does not implement the complete standard library.
- One compilation supports 32 modules, 128 functions, 16 parameters per
  function, 64 record types, 512 fields, 128 constants, 256 live bindings,
  48 nested blocks and 64 expression levels. Combined input and generated C
  each have a 1 MiB limit. Fixed array fields allow 1 to 65,536 elements.
  Large records and deep recursion can still exhaust the host stack.
- Full SDK compilation needs additional language support, including
  floating point, general arrays, ownership and cleanup, generics, classes,
  asynchronous operations, externs and the production package resolver.

## Reproducibility and comparison

Run [the comparison](../../benchmarks/interop/bootstrap.py) with
`python benchmarks/interop/bootstrap.py --compiler PATH --cc clang`.
Use `--cc cc` for GCC or `--cc cl` from an MSVC developer shell.

The runner builds the seed from the checked-out sources and compares
native and bytecode C output. It builds two successive standalone
compilers at identical paths with the same flags. Each reads the actual
entry file, resolves imports and regenerates the compiler. All four
compilers then process the same positive and negative corpus. Successful
programs are compiled and compared with the SDK for stdout and exit code.
The runner also checks runtime errors and preservation of the input.

On 14 December 2026, Windows ARM64, x64 and x86 and Linux ARM64 and
x64 under WSL each passed 21 program comparisons, 36 diagnostics and two
runtime error cases. Both rebuilt executables matched byte for byte within
each target. The five targets emitted identical C with SHA-256
`3a985a79d6d4b9f05b042f32a50605ad48778c907d3932489996c41a67bd7bb1`.
Compiler versions, target and link options affect executable hashes.
The Linux ARM64 build also regenerated the same C with AddressSanitizer
and UndefinedBehaviorSanitizer enabled. GCC with `-Wall` reports unused
temporaries in the generated translation unit.
