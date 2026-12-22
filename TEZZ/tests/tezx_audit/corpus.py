"""Compile existing conformance sources and replay the accepted T0 set in the console VM."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from record import ROOT, OS, load, sha
from targets import SDK, guest

BASE = ROOT / "TEZZ/tests/conformance"
STAGED = OS / "build/tezx-n10/sdk/bin/tezzc.exe"
CONSOLE = {
    "valid": "arrays_and_indexing basic_arithmetic control_flow integer_widths sizeof_alignof struct_fields unsafe_pointer_ops",
    "parser/valid": "nested_blocks struct_array_syntax",
    "typecheck/valid": ("functions_and_returns pointer_array_roundtrip valid_struct_complex_layout "
                        "valid_struct_forward_decl valid_struct_nested_acyclic valid_struct_pointer_cycle"),
    "native": "hello int_widths loop_math many_args struct_array",
}
EXPECTED = {f"{group}/{name}.tn": "" for group, names in CONSOLE.items() for name in names.split()}
EXPECTED.update({"native/hello.tn": "hello-native\n", "native/int_widths.tn": "int-widths\n",
                 "native/many_args.tn": "many-args\n", "native/struct_array.tn": "7\n"})


def build(cc, src, temp, env):
    image = temp / "app.tezx"
    proc = subprocess.run([cc, "buildexe", src, image, "--target", "tezzos-x86_64",
                           "--verify", "--repro", "--tezx-opt=none"], env=env, cwd=temp,
                          capture_output=True, timeout=75)
    if proc.returncode == 0:
        return dict(result="emitted", size=image.stat().st_size, sha256=sha(image))
    lines = (proc.stderr + proc.stdout).decode("utf-8", "replace").strip().splitlines()
    if proc.returncode != 1 or image.exists() or not lines:
        raise RuntimeError((src.name, proc.returncode, lines[:2]))
    first = lines[0].replace("\\", "/").replace(ROOT.as_posix() + "/", "")
    if re.search(r"[A-Za-z]:/", first) or "build/t0/" in first:
        raise RuntimeError("Check diagnostic paths for " + src.name)
    return dict(result="rejected", diagnostic=first)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    compilers = (args.tezzc.resolve(strict=True), STAGED)
    iso = SDK / "bin/sdk.iso"
    if sha(iso) != load(OS / "docs/tezx/n10-sdk.json")["stage"]["vm_sha256"]:
        raise ValueError("Unexpected console guest")
    groups = ("valid", "parser/valid", "typecheck/valid", "stdlib", "abi", "native", "python_bridge")
    sources = [p for g in groups for p in sorted((BASE / g).glob("*.tn"))]
    files = {p.relative_to(BASE).as_posix(): sha(p) for p in sources}
    results = {}
    env = dict(os.environ, TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT), TEZZ_BUILD_CACHE="0")
    console = {}
    controls = {}
    for run in (1, 2):
        for cc in compilers:
            check = {}
            with TemporaryDirectory(dir=args.out.resolve()) as root:
                env["TEZZ_PACKAGE_CACHE"] = str(Path(root) / "cache")
                for src in sources:
                    name = src.relative_to(BASE).as_posix()
                    folder = Path(root) / name
                    folder.mkdir(parents=True)
                    if sha(src) != files[name]:
                        raise ValueError("Changed source " + name)
                    check[name] = build(cc, src, folder, env)
                    if cc == compilers[0] and name in EXPECTED:
                        outcome = guest.run((folder / "app.tezx").read_bytes(), iso)
                        # The parser fixture checks against 5. Even indices sum
                        # to 6 and three odd indices subtract 3, so it exits 1.
                        code = 1 if name == "parser/valid/nested_blocks.tn" else 0
                        if code:
                            for target, launch in (("x86_64", []), ("linux", ["wsl.exe", "--exec", "qemu-x86_64"])):
                                app = "control-" + target + ".exe"
                                subprocess.run([cc, "buildexe", src, app, "--target", target, "--verify", "--repro"],
                                               check=True, cwd=folder, env=env, capture_output=True, timeout=75)
                                exe = "./" + app if launch else folder / app
                                ret = subprocess.run([*launch, exe], cwd=folder, env=env, timeout=60).returncode
                                if ret != code:
                                    raise ValueError((target, name, ret))
                                controls.setdefault(target, []).append(ret)
                        if (outcome["reason"] != "exit" or outcome["value"] != code or
                                outcome["stdout_hex"] != EXPECTED[name].encode().hex() or
                                outcome["fault_rva"] is not None or console.setdefault(name, outcome) != outcome):
                            raise ValueError((name, outcome))
            print(run, sha(cc)[:12], Counter(v["result"] for v in check.values()), flush=True)
            if results and check != results:
                raise ValueError([k for k in results if results[k] != check[k]])
            results = check
    if set(console) != {k for k, v in results.items() if v["result"] == "emitted"}:
        raise ValueError("Review the accepted set and expected guest output")
    data = dict(compilers=[sha(cc) for cc in compilers], passes=2, sources=files, results=results,
                console=console, nested_blocks_host=controls)
    (args.out / "corpus.json").write_bytes((json.dumps(data, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
