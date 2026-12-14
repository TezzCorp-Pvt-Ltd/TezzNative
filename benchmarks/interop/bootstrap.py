"""Compare bootstrap C emission in both execution modes with native TezzNative."""
import argparse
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


def test(compiler, cc):
    with tempfile.TemporaryDirectory(prefix="bootstrap ") as directory:
        work = Path(directory)
        src = work / "test.tn"
        tool = work / "bootstrap.exe"

        def run(*args, code=0):
            r = subprocess.run(args, capture_output=True, cwd=work, timeout=60)
            if code is not None and r.returncode != code:
                raise AssertionError((args, r.returncode, r.stdout, r.stderr))
            return r

        def write(body):
            src.write_text("fn main() -> int:\n" + "".join(
                "    " + line + "\n" for line in body.splitlines()), encoding="utf8")

        run(compiler, "buildexe", ENTRY, tool, "--verify")
        commands = [[tool], [compiler, "run", "--bc", ENTRY, "--"]]
        for i, body in enumerate(CASES):
            write(body)
            outputs = []
            for j, command in enumerate(commands):
                out = work / f"generated-{i}-{j}.c"
                run(*command, "emit-c", src, out)
                outputs.append(out.read_bytes())
            if outputs[0] != outputs[1]:
                raise AssertionError(("bootstrap backends disagree", body))
            native, emitted = work / f"tn{i}.exe", work / f"c{i}.exe"
            run(compiler, "buildexe", src, native, "--verify")
            run(cc, "-std=c11", "-O2", out, "-o", emitted)
            a, b = run(native, code=None), run(emitted, code=None)
            if (a.stdout.splitlines(), a.returncode) != (b.stdout.splitlines(), b.returncode) or a.returncode not in (0, 7):
                raise AssertionError((body, a, b))
        for body, diagnostic in ERRORS:
            write(body)
            bad = work / "bad.c"
            for command in commands:
                result = run(*command, "emit-c", src, bad, code=1)
                if diagnostic.encode() not in result.stdout + result.stderr or bad.exists():
                    raise AssertionError((body, diagnostic, result.stdout, result.stderr))
        write("ret 0")
        original = src.read_bytes()
        run(tool, "emit-c", src, src, code=2)
        if src.read_bytes() != original:
            raise AssertionError("overwrote input")
        print(f"PASS {len(CASES)} generated programs, {len(ERRORS)} diagnostics in both modes, source preserved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    test(args.compiler.resolve(), args.cc)
