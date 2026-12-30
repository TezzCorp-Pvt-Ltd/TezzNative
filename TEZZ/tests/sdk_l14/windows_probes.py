"""Clean Windows host. Stage the four TN fixtures, uia-r11-x64.exe and kit.zip
in a new directory and pass the pinned archive SHA-256 as the sole argument.
No checkout, shell driver, desktop input or privilege change is needed.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


def main(pin):
    here = Path.cwd()
    if Path("probes.json").exists():
        raise FileExistsError("probes.json")
    if hashlib.sha256(Path("kit.zip").read_bytes()).hexdigest() != pin:
        raise ValueError("archive hash mismatch")
    report = {}
    with tempfile.TemporaryDirectory(prefix="Tezz Verify ") as temp:
        d = Path(temp)
        with zipfile.ZipFile("kit.zip") as z:
            z.extractall(d)
        sdk = d / "TEZZOS-SDK"
        env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                   TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(d / "cache"))
        cc = sdk / "bin/tezzc.exe"
        shutil.copy2(sdk / "bin/tnrt.dll", d)
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0

        def check(key, cmd):
            proc = subprocess.run(cmd, cwd=d, env=env, capture_output=True,
                                  startupinfo=startup, timeout=70)
            report[key] = dict(status=proc.returncode)
            if proc.returncode or key == "listener":
                report[key]["output"] = (proc.stdout + proc.stderr)[-500:].decode("utf8", "replace")
            print(key, proc.returncode, flush=True)
            return proc.returncode == 0

        flags = ["--target", "x86_64", "--verify", "--repro"]
        for name in ("hostglyph", "group_parallel", "full_frame"):
            for opt in ("none", "all"):
                key = name + "-" + opt
                exe = d / (key + ".exe")
                if check("build-" + key, [cc, "buildexe", here / (name + ".tn"), exe,
                                         *flags, "--ir-opt=" + opt]):
                    check(key, [exe])
        app = d / "kitnotify.exe"
        if check("build-notify", [cc, "buildexe", here / "kitnotify.tn", app,
                                  "--windows-gui", *flags]):
            with subprocess.Popen([app], cwd=d, env=env, startupinfo=startup) as sample:
                try:
                    check("listener", [here / "uia-r11-x64.exe", str(sample.pid), "--kit-access"])
                    report["notify"] = dict(status=sample.wait(timeout=15))
                finally:
                    if sample.poll() is None:
                        sample.terminate()
    Path("probes.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return int(any(item["status"] for item in report.values()))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
