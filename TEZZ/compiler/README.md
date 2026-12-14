# TezzNative bootstrap compiler

The bootstrap reads TezzNative source with its own lexer, resolves local
names, checks types and emits C11 for a small subset. Build the tool
with a matching SDK, then compile the generated file using a host C compiler.

```sh
tezzc buildexe TEZZ/compiler/tezz.tn bootstrap --verify
./bootstrap lex sample.tn
./bootstrap emit-c sample.tn sample.c
cc -std=c11 -O2 sample.c -o sample
./sample
```

On Windows, use `bootstrap.exe` and `sample.exe` for the executable names.
The destination for `emit-c` must be a new file.

```tn
fn main() -> int:
    let n = 10
    let value = 1
    while n > 1:
        value = value * n
        n = n - 1
    say(value)
    ret 0
```

This example prints `3628800`. The emitter supports a single
`fn main() -> int`, decimal integers, booleans, `let` with optional type,
assignment, comparisons, unary minus and negation, addition, subtraction,
multiplication, `if`, `else`, `while`, one-value `say` and `ret`. Use indented
blocks. Local names must be unique while in scope. Conditions require
booleans. All paths must return an integer. Generated temporaries use
unsigned 64-bit arithmetic with signed comparisons on the tested hosts.

The current limits are 256 live bindings, 48 nested blocks, 64 expression
levels and 1 MiB of generated C. Imports, other functions, text literals,
arrays, pointers and the rest of the language are still unsupported.
The compiler cannot compile itself.

Run [the comparison](../../benchmarks/interop/bootstrap.py) with
`--compiler PATH --cc clang`. It checks matching bytecode and native
bootstrap output, compares the resulting programs with the installed
compiler, and verifies diagnostics and preservation of the input.
