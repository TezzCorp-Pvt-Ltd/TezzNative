"""Compile a separate C caller against the C record adapters at two optimization levels."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import time

FIXTURE = Path(__file__).resolve().parents[2] / "TEZZ/tests/conformance/abi/support/by_value.tn"


def check(compiler, cc, out):
    compiler = compiler.resolve(strict=True)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="record calls ", dir=out.resolve()) as tmp:
        folder = Path(tmp)
        for source, diagnostic in (
            ("struct Item:\n    x:int\n\nfn bad(p:*Item) -> int:\n    ret 0\n",
             "plain records by value"),
            ("struct Item:\n    volatile:int\n\nfn bad(p:Item) -> int:\n    ret 0\n",
             "reserved C identifier"),
            ('struct Item:\n    x:int\n\n@abi("c")\nextern fn use_cb(cb:fn(Item)->int) -> int\n'
             'fn entry() -> int:\n    ret 0\n', "C callbacks require scalar parameters"),
            ('struct Item:\n    x:int\n\n@abi("c")\nextern fn use_cb(cb:fn(int)->Item) -> int\n'
             'fn entry() -> int:\n    ret 0\n', "C callbacks require scalar or void results"),
        ):
            (folder / "bad.tn").write_text(source, encoding="utf8")
            run = subprocess.run([compiler, "cheader", "bad.tn", "bad.h", "--emit-native",
                                  "bad.c", "--freestanding"], cwd=folder, capture_output=True,
                                 text=True, timeout=60)
            if not run.returncode or diagnostic not in run.stderr + run.stdout:
                raise RuntimeError((run.returncode, run.stdout, run.stderr))
            if any((folder / name).exists() for name in ("bad.h", "bad.c")):
                raise RuntimeError("rejected export left an output file")
        for fixture, stem in ((FIXTURE, "records"), (FIXTURE.with_name("external.tn"), "link")):
            generated = stem + ".c"
            subprocess.run([compiler, "cheader", fixture, stem + ".h", "--emit-native",
                            generated, "--freestanding"], cwd=folder, check=True, timeout=60)
            caller = fixture.with_suffix(".c")
            for optimized in (False, True):
                binary = folder / ("release.exe" if optimized else "debug.exe")
                if Path(cc).stem.lower() in ("cl", "clang-cl"):
                    args = ["/std:c11", "/nologo", "/O2" if optimized else "/Od", "/I.",
                            generated, caller, "/Fe:" + binary.name]
                else:
                    args = ["-std=c11", "-O2" if optimized else "-O0", "-I.", generated,
                            caller, "-o", binary]
                subprocess.run([cc, *args], cwd=folder, timeout=90, check=True)
                subprocess.run([binary], cwd=folder, timeout=30, check=True)
                # Windows can retain the image mapping briefly after the process exits.
                for attempt in range(10):
                    try:
                        binary.unlink()
                        break
                    except PermissionError:
                        if attempt == 9:
                            raise
                        time.sleep(0.05)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cc", default="cc")
    options = parser.parse_args()
    check(options.compiler, options.cc, options.out)
