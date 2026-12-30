"""Compare Windows SDKs with the same three inputs and Linux reference answers."""
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import tempfile
import time
import winreg
from zipfile import ZipFile


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(old, new):
    expected = {"arithmetic": "324156433", "callbacks": "11436033", "layout": "234180257"}
    inputs = Path(__file__).resolve().parent
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    report = dict(cpu=cpu, cases={})
    with tempfile.TemporaryDirectory(prefix="TezzPair ") as folder:
        work = Path(folder)
        for version, (archive, pin) in zip(("old", "new"), (old, new)):
            if sha(archive) != pin:
                raise ValueError("archive hash mismatch")
            with ZipFile(archive) as package:
                package.extractall(work / version)
            sdk = work / version / "TEZZOS-SDK"
            cc = sdk / "bin/tezzc.exe"
            report[version] = dict(archive=pin, compiler=sha(cc))
            shutil.copyfile(sdk / "bin/tnrt.dll", sdk / "tnrt.dll")
            env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                       TEZZ_PACKAGE_CACHE=str(work / version / "cache"), TEZZ_BUILD_CACHE="0")
            for name, checksum in expected.items():
                source = inputs / (name + ".tn")
                if name == "layout" and not source.exists():
                    source = inputs.parent / "gui/row_layout/layout.tn"
                exe = sdk / (name + ".exe")
                subprocess.run([cc, "buildexe", source, exe, "--target", "x86_64", "--verify",
                                "--repro", "--ir-opt=all"], env=env, cwd=sdk, check=True, timeout=120)
                case = report["cases"].setdefault(name, dict(expected=checksum, input=sha(source)))
                case[version] = dict(exe=sha(exe), ns=[])
        for name, case in report["cases"].items():
            for trial in range(-2, 24):
                order = ("old", "new") if trial % 2 else ("new", "old")
                for version in order:
                    cwd = work / version / "TEZZOS-SDK"
                    exe = cwd / (name + ".exe")
                    start = time.perf_counter_ns()
                    p = subprocess.run([exe], cwd=cwd, capture_output=True, check=True, timeout=20)
                    elapsed = time.perf_counter_ns() - start
                    if p.stderr or p.stdout.decode("ascii").strip() != case["expected"]:
                        raise ValueError((name, p.stdout, p.stderr))
                    if trial >= 0:
                        case[version]["ns"].append(elapsed)
            for version in order:
                case[version]["median_ms"] = median(case[version]["ns"]) / 1e6
            print(name, case["old"]["median_ms"], case["new"]["median_ms"], flush=True)
    return report


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("windows_pair.py OLD.zip OLD_SHA256 NEW.zip NEW_SHA256 RESULT.json")
    dest = Path(sys.argv[5])
    if dest.exists():
        raise FileExistsError(dest)
    result = run((Path(sys.argv[1]), sys.argv[2]), (Path(sys.argv[3]), sys.argv[4]))
    dest.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
