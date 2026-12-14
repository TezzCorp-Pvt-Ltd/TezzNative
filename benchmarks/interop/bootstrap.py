"""Compare bootstrap C emission in both execution modes with native TezzNative."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ENTRY = ROOT / "TEZZ/compiler/tezz.tn"

CASES = [
    "say(2 + 3 * 4)\nret 0",
    "let n:int = -(2 + 3)\nsay(n)\nsay(n < 0)\nret 0",
    "let flag:bool = true\nsay(!flag)\nret 0",
    "let n = 10\nlet value = 1\nwhile n > 1:\n    value = value * n\n    n = n - 1\nsay(value)\nret 0",
    "let x = 11\nif x <= 10:\n    ret 4\nelse:\n    ret 7",
    "let i = 0\nwhile i < 4:\n    if i != 2:\n        let item = i + 1\n        say(item)\n    i = i + 1\nret 0",
    "let i = 9223372036854775807\nsay(i + 1)\nret 0",
]
ERRORS = [
    ("let i = missing\nret 0", "unknown name"),
    ("let i = 2\nlet i = 3\nret 0", "duplicate binding"),
    ("let i = 2\ni = true\nret 0", "assignment type mismatch"),
    ("let i:int = false\nret 0", "initializer type mismatch"),
    ("if 2:\n    ret 1\nret 0", "condition requires bool"),
    ("if true:\n    let n = 2\nret n", "unknown name"),
    ("ret 1 + true", "operand type mismatch"),
    ("ret 9223372036854775808", "integer out of range"),
    ("ret " + "(" * 80 + "1" + ")" * 80, "expression nesting"),
    ("let x = 1", "missing return"),
]


PROGRAMS = [
    """fn main() -> int:
    say(factorial(10))
    ret 0
fn factorial(n:int) -> int:
    if n < 2: ret 1
    ret n * factorial(n - 1)
""",
    """fn even(n:int) -> bool:
    if n == 0: ret true
    ret odd(n - 1)
fn odd(n:int) -> bool:
    if n == 0: ret false
    ret even(n - 1)
fn main() -> int:
    say(even(10))
    say(odd(3))
    ret 0
""",
    """fn sub(a:int, b:int) -> int:
    ret a - b
fn main() -> int:
    say(sub(sub(20, 4), sub(8, 2)))
    ret 0
""",
    """fn noisy() -> bool:
    say(100)
    ret true
fn main() -> int:
    say(false && noisy())
    say(true || noisy())
    say(true && noisy())
    ret 0
""",
    """fn main() -> int:
    let i = 0
    let n = 1
    while i < 10:
        i += 1
        if i == 2: continue
        if i == 6: break
        n *= i
    say(n)
    ret 0
""",
    """fn main() -> int:
    let x = -11
    say(x / 3)
    say(x % 3)
    say((7 & 3) | 4)
    say(1 ^ 7)
    ret 0
""",
    r'''fn main() -> int:
    let text:str = "A \"quoted\" word\\path"
    say(text)
    say(len(text))
    say(strcmp(text, text))
    ret 0
''',
    """struct Point:
    x:int
    y:int
fn point(n:int) -> Point:
    ret Point{x:n, y:n+1}
fn main() -> int:
    let a = point(19)
    let b = a
    a.x += 5
    say(a.x + b.y)
    ret 0
""",
    """struct List:
    values:[int;4]
unsafe fn set_item(items:*List, index:int, value:int):
    items.values[index] = value
fn main() -> int:
    items:List = List{}
    unsafe:
        set_item(&items, 1, 37)
    say(items.values[1])
    ret 0
""",
    """fn main() -> int:
    let x = 1
    if x == 0: say(0)
    else if x == 1: say(1)
    else: say(2)
    ret 0
""",
    """fn main() -> int:
    say("alpha", 12, true)
    ret 0
""",
    """fn main() -> int:
    say('A' + 1)
    say('\\\\' as int)
    ret 0
""",
    """fn main() -> int:
    max:u64 = 18446744073709551615
    let d:u64 = 9223372036854775808
    say((max / d) as int)
    ret 0
""",
    """import "./alpha.tn"
import "./beta.tn"
fn main() -> int:
    say(alpha.left(3) + beta.right(5))
    ret 0
""",
]

BAD_PROGRAMS = [
    ("fn test(a:int) -> int: ret a\nfn main() -> int: ret test()", "missing arguments"),
    ("fn test(a:int) -> int: ret a\nfn main() -> int: ret test(false)", "argument type mismatch"),
    ("fn test(a:int) -> int: ret a\nfn main() -> int: ret test(1, 2)", "too many arguments"),
    ("fn test(a:int, a:int) -> int: ret a\nfn main() -> int: ret 0", "duplicate parameter"),
    ("fn test() -> bool: ret 0\nfn main() -> int: ret 0", "return type mismatch"),
    ("fn test() -> int: ret 0", "missing main"),
    ("fn main(n:int) -> int: ret n", "expected fn main"),
    ("fn main() -> int: ret main()", "cannot call main"),
    ("fn main() -> int: ret 1\nfn main() -> int: ret 0", "duplicate function"),
    ("fn main() -> int:\n    i:u64 = 18446744073709551616\n    ret 0", "64-bit range"),
    ("fn main() -> int: break", "loop control"),
    ("fn main() -> int: continue", "loop control"),
    ("fn main() -> int: ret true && 2", "logical operator"),
    ("fn main() -> int: ret 4 / false", "operand type mismatch"),
    ("fn main() -> int: ret 1 as bool", "unsupported cast"),
    ("struct A:\n    x:int\n    x:bool\nfn main() -> int: ret 0", "duplicate field"),
    ("struct A:\n    x:A\nfn main() -> int: ret 0", "recursive field"),
    ("struct A:\n    x:[int;0]\nfn main() -> int: ret 0", "invalid array"),
    ("struct A:\n    x:int\nfn main() -> int:\n    a:A\n    ret a.y", "unknown field"),
    ("unsafe fn test() -> int: ret 1\nfn main() -> int: ret test()", "call requires unsafe"),
    ('import "./missing.tn"\nfn main() -> int: ret 0', "missing module"),
    ('import "./cycle.tn"\nfn main() -> int: ret 0', "cyclic module"),
    ('import "./alpha.tn"\nfn main() -> int: ret alpha.missing()', "unknown module function"),
    ('import "./alpha.tn"\nfn main() -> int: ret shared.identity(2)', "unknown name"),
    ('import "./../missing.tn"\nfn main() -> int: ret 0', "expected relative"),
    ('fn main() -> int: ret io.file_exists("test.tn")', "unknown name"),
]


def main_source(body):
    return "fn main() -> int:\n" + "".join(
        "    " + line + "\n" for line in body.splitlines())


def test(compiler, cc):
    with tempfile.TemporaryDirectory(prefix="bootstrap ") as directory:
        work = Path(directory)
        modules = work / "lib"
        modules.mkdir()
        src = modules / "test.tn"
        tool = work / "bootstrap.exe"

        def run(*args, code=0, timeout=60):
            r = subprocess.run(args, capture_output=True, cwd=work, timeout=timeout)
            if code is not None and r.returncode != code:
                raise AssertionError((args, r.returncode, r.stdout[:2000], r.stderr[:2000]))
            return r

        def compile_c(source, exe):
            if Path(cc).name.lower() in {"cl", "cl.exe"}:
                run(cc, "/nologo", "/std:c11", "/O2", "/Brepro", source,
                    f"/Fe:{exe}", "/link", "/Brepro", timeout=120)
                return
            flags = ["-std=c11", "-O2", "-Werror=implicit-function-declaration"]
            if os.name == "nt":
                flags.append("-Wl,--no-insert-timestamp")
            run(cc, *flags, source, "-o", exe, timeout=120)

        def compare(commands, source, name):
            previous = None
            for i, command in enumerate(commands):
                output = work / f"{name}-{i}.c"
                run(*command, "emit-c", source, output)
                contents = output.read_bytes()
                if previous is not None and contents != previous:
                    raise AssertionError(("C emission differs", name, command))
                previous = contents
            return contents

        run(compiler, "buildexe", ENTRY, tool, "--verify")
        commands = [[tool], [compiler, "run", "--bc", ENTRY, "--"]]
        translation = work / "compiler.c"
        initial = compare(commands, ENTRY, "seed")
        translation.write_bytes(initial)
        # Use identical paths, flags and inputs, and isolate rebuilt compilers
        # from the seed DLL. No source rewriting or compiler calls by a stage.
        binary = None
        for stage in (1, 2):
            exe = work / "standalone" / f"stage{stage}.exe"
            exe.parent.mkdir(exist_ok=True)
            build = work / "rebuilt.exe"
            compile_c(translation, build)
            if binary is not None and build.read_bytes() != binary:
                raise AssertionError("rebuilt executable bytes differ")
            binary = build.read_bytes()
            build.replace(exe)
            commands.append([exe])
            emitted = compare([[exe]], ENTRY, f"stage{stage}")
            if emitted != initial:
                raise AssertionError(("compiler did not reproduce itself", stage))
            translation.write_bytes(emitted)
        print("PASS two standalone rebuilds, identical C and local executable bytes",
              hashlib.sha256(initial).hexdigest(), hashlib.sha256(binary).hexdigest(), flush=True)

        (modules / "shared.tn").write_text("fn identity(n:int) -> int:\n    ret n\n")
        for name, function, op in (("alpha", "left", "+"), ("beta", "right", "-")):
            (modules / f"{name}.tn").write_text(
                f'import "./shared.tn"\nfn {function}(n:int) -> int:\n    ret shared.identity(n) {op} 1\n')
        (modules / "cycle.tn").write_text('import "./cycle.tn"\n')
        good = [main_source(body) for body in CASES] + PROGRAMS
        for i, body in enumerate(good):
            src.write_bytes(body.encode())
            out = work / "output.c"
            out.write_bytes(compare(commands, src, f"good{i}"))
            native, emitted = work / f"tn{i}.exe", work / f"c{i}.exe"
            run(compiler, "buildexe", src, native, "--verify")
            compile_c(out, emitted)
            a, b = run(native, code=None), run(emitted, code=None)
            if (a.stdout.splitlines(), a.returncode) != (b.stdout.splitlines(), b.returncode) or a.returncode not in (0, 7):
                raise AssertionError((body, a, b))
        errors = [(main_source(body), msg) for body, msg in ERRORS] + BAD_PROGRAMS
        for body, diagnostic in errors:
            src.write_bytes((body + "\n").encode())
            bad = work / "bad.c"
            for command in commands:
                result = run(*command, "emit-c", src, bad, code=1)
                if diagnostic.encode() not in result.stdout + result.stderr or bad.exists():
                    raise AssertionError((body, diagnostic, result.stdout, result.stderr))
        for i, (body, diagnostic) in enumerate([
            ("fn main() -> int: ret 5 / 0", b"division by zero"),
            ("struct S:\n    data:[int;2]\nfn main() -> int:\n    s:S\n    ret s.data[2]", b"index out of range"),
        ]):
            src.write_text(body + "\n")
            out.write_bytes(compare(commands, src, f"runtime{i}"))
            compile_c(out, emitted)
            if diagnostic not in run(emitted, code=1).stderr:
                raise AssertionError(body)
        src.write_text(main_source("ret 0"))
        original = src.read_bytes()
        for command in commands:
            run(*command, "emit-c", src, src, code=2)
            if src.read_bytes() != original:
                raise AssertionError("overwrote input")
        print(f"PASS {len(good)} generated programs, {len(errors)} diagnostics in four modes, two runtime errors, source preserved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    test(args.compiler.resolve(), args.cc)
