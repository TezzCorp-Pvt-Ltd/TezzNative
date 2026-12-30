"""Offline Windows SDK acceptance test. Copy this script and the ZIP to a clean host."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check(args):
    if os.name != "nt":
        raise RuntimeError("This kit requires Windows x64 execution support")
    if args.out.exists():
        raise FileExistsError(args.out)
    archive = args.archive.resolve(strict=True)
    if digest(archive) != args.sha256.lower():
        raise ValueError("SDK archive hash mismatch")
    qemu = shutil.which("qemu-system-x86_64")
    if not qemu and not args.host_only:
        raise RuntimeError("Install QEMU for the guest tests")
    system = Path(os.environ["SystemRoot"])
    python = Path(sys.executable).parent
    folders = [str(python), str(system / "System32"), str(system)]
    if not args.host_only:
        folders.append(str(Path(qemu).parent))
    if shutil.which("tezzc", path=os.pathsep.join(folders)):
        raise ValueError("An installed compiler would be visible on the test PATH")
    report = dict(archive=digest(archive), os=platform.platform(), machine=platform.machine(),
                  processor=platform.processor(), python=platform.python_version(), roots=[])
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        report["cpu"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    for prefix in ("Kit A ", "Relocated SDK B "):
        with TemporaryDirectory(prefix=prefix) as folder:
            root = Path(folder)
            env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "COMSPEC",
                   "PATHEXT", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS") if k in os.environ}
            env.update(PATH=os.pathsep.join(folders), USERPROFILE=folder, TEMP=folder, TMP=folder,
                       HOME=folder, APPDATA=folder, LOCALAPPDATA=folder, TEZZ_BUILD_CACHE="0")
            with ZipFile(archive) as z:
                z.extractall(root)
            kit = root / "TEZZOS-SDK"
            launcher = kit / "tezz-dev.cmd"
            def dev(*argv, cwd=root):
                r = subprocess.run([launcher, *argv], cwd=cwd, env=env, check=False,
                                   capture_output=True, timeout=150)
                if r.returncode:
                    raise RuntimeError((argv, r.returncode, r.stderr[-800:], r.stdout[-800:]))
                return json.loads(r.stdout)

            doctor = dev("doctor", "--pin", args.pin)
            if not Path(doctor["compiler"]).samefile(kit / "bin/tezzc.exe") or not doctor["vm"] or (not args.host_only and not doctor["qemu"]):
                raise ValueError("kit is incomplete or resolves to a different compiler")
            app = root / "Audio control"
            dev("new", app.name, "--template", "panel", "--id", "local.offline")
            if args.host_only:
                dev("build", ".", "--optimize", "--repro-check", cwd=app)
                result = json.loads((app / "out/app.tezdbg").read_bytes())
            else:
                result = dev("test", ".", "--optimize", "--event", "1004", "--repro-check", cwd=app)
                if not result["passed"] or result["preview"]["frames"] != 2 or result["preview"]["items"][2]["text"] != "Playing":
                    raise ValueError("guest did not handle Play")
            dev("package", ".", "--optimize", "--repro-check", cwd=app)
            draft = app / "out/app.unsigned.tez"
            if "local.offline" not in json.dumps(dev("inspect", str(draft))):
                raise ValueError("wrong application identity")
            host = root / "Windows example"
            host.mkdir()
            shutil.copyfile(kit / "bin/tnrt.dll", host / "tnrt.dll")
            code = kit / "examples/kit_backdrop.tn"
            exe = host / "backdrop.exe"
            native = dict(env, TEZZ_SDK_ROOT=str(kit), TEZZ_SDK_DIR=str(kit))
            subprocess.run([kit / "bin/tezzc.exe", "buildexe", code, exe, "--target", "x86_64",
                            "--verify", "--repro", "--ir-opt=all"], cwd=host, env=native, check=True, timeout=120)
            subprocess.run([exe], cwd=host, env=env, check=True, timeout=30)
            dev("doctor", "--pin", args.pin)
            report["roots"].append(dict(inventory=doctor["inventory"], files=doctor["checked_files"],
                                        compiler=digest(kit / "bin/tezzc.exe"), native_exit=0,
                                        guest=None if args.host_only else "Playing", build=result["build_id"],
                                        image=digest(app / "out/app.tezx"), draft=digest(draft)))
    if report["roots"][0] != report["roots"][1]:
        raise ValueError(("relocation drift", report["roots"]))
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print("Both clean installations passed", args.out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--pin", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--host-only", action="store_true",
                        help="Build and compare both TEZX images and run the native test without QEMU")
    check(parser.parse_args())
