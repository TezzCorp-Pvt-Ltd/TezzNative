"""Exercise Linux native import validation with small, locally linked DSOs."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def check(compiler, cc, work):
    (work / "bin").mkdir()
    (work / "lib").symlink_to(Path(__file__).resolve().parents[2] / "TEZZ/lib",
                              target_is_directory=True)
    output = work / "output"
    output.mkdir()
    env = dict(os.environ, TEZZ_SDK_ROOT=str(work))
    source = work / "probe.tn"
    binary = output / "probe"
    name = "tn_security_import_probe"
    source.write_text(f"extern fn {name}() -> int\nfn main() -> int:\n    ret {name}()\n")
    build = [compiler, "buildexe", source, binary, "--verify"]
    runtime = work / "bin/libtnrt-native.so"
    api = """#include <stdlib.h>
void* tn_native_malloc(long long size) { return malloc(size); }
void tn_native_free(void* p) { free(p); }
"""
    function = f"long long {name}(void) {{ return 0; }}"
    variants = {
        "missing": "",
        "hidden": '__attribute__((visibility("hidden"))) ' + function,
        "undefined": f"extern long long {name}(void); long long call(void) {{ return {name}(); }}",
        "data": f"long long {name} = 1;",
    }

    def library(style, text):
        subprocess.run([cc, "-shared", "-fPIC", "-Wl,--hash-style=" + style,
                        "-x", "c", "-", "-o", runtime], input=api + text, cwd=work,
                       text=True, check=True, timeout=30)

    def compile_probe():
        return subprocess.run(build, env=env, cwd=work, capture_output=True,
                              text=True, timeout=30)

    for style in ("gnu", "sysv", "both"):
        for kind, text in variants.items():
            library(style, text)
            if binary.exists():
                binary.unlink()
            for previous in (False, True):
                if previous:
                    binary.write_bytes(b"previous output")
                result = compile_probe()
                if not result.returncode or f"does not export '{name}'" not in result.stderr:
                    raise AssertionError((style, kind, result))
                if previous:
                    assert binary.read_bytes() == b"previous output"
                else:
                    assert not binary.exists()
            print("PASS", style, kind, "fresh and existing output")
        for kind, text in (("global", function), ("weak", "__attribute__((weak)) " + function)):
            library(style, text)
            # The loader needs program headers only. Remove the section directory.
            with runtime.open("r+b") as stream:
                stream.seek(40)
                stream.write(bytes(8))
                stream.seek(58)
                stream.write(bytes(6))
            result = compile_probe()
            if result.returncode:
                raise AssertionError((style, kind, result))
            assert (output / runtime.name).read_bytes() == runtime.read_bytes()
            subprocess.run([binary], cwd=output, check=True, timeout=10,
                           env=dict(env, LD_LIBRARY_PATH=str(output)))
            print("PASS", style, kind, "sectionless runtime")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    if not shutil.which(args.cc):
        parser.error("a host C compiler is required")
    with TemporaryDirectory(prefix="tezz-elf-imports-") as tmp:
        check(args.compiler.resolve(strict=True), args.cc, Path(tmp))


if __name__ == "__main__":
    main()
