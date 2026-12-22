"""Replay the accepted probes on the N6 console CD and check additional compiler tiers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SDK = ROOT / "TEZZ-OS/build/tezx-n10/sdk"
sys.path.insert(0, str(SDK / "tools"))
from tezsdk import guest


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(cmd, cwd, status=0, contains=""):
    res = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, timeout=60)
    if res.returncode != status or contains not in res.stdout:
        raise RuntimeError((cmd, res.returncode, res.stdout[-500:]))
    return res.stdout.strip()


def replay(cc, probes, work, run):
    records = {}
    for name, data in probes["runs"][run-1].items():
        if not name.startswith("tezzos-x86_64/") or data["result"] != "ran":
            continue
        image = work.parent / str(run) / name / "app.tezx"
        assert sha(image) == data["sha256"]
        outcome = guest.run(image.read_bytes(), SDK / "bin/sdk.iso")
        assert outcome["reason"] == "exit" and outcome["value"] == data["application_exit"]
        assert not outcome["stdout_hex"] and outcome["fault_rva"] is None
        records[name.split("/")[1]] = outcome
    assert len(records) == 10
    hardware = ROOT / "TEZZ/tests/hardware"
    ir = {}
    for target in ("arduino-uno", "raspi3b", "pc-x86_64", "riscv64-virt"):
        output = work / (target + ".c")
        args = [cc, "buildir", hardware / "core.tn", output, "--target", target, "--repro"]
        check(args, work, 1, "hardware targets require --freestanding")
        assert not output.exists()
        check([*args, "--freestanding"], work)
        assert "tn_hw_uart_write" in output.read_text()
        ir[target] = sha(output)
    check([cc, "buildir", hardware / "uno_float_rejected.tn", "uno.c", "--target",
           "arduino-uno", "--repro", "--freestanding"], work, 1,
          "floating-point runtime operations are not supported")
    assert not (work / "uno.c").exists()
    source = HERE / "cases/int_call.tn"
    check([cc, "buildir", source, "hosted.c", "--target", "hosted-c", "--repro"], work)
    for gcc, launcher in [("gcc", []), ("x86_64-linux-gnu-gcc", ["qemu-x86_64", "-L", "/usr/x86_64-linux-gnu"])]:
        check(["wsl.exe", "--exec", gcc, "-O2", "hosted.c", "-o", gcc + ".bin"], work)
        assert not check(["wsl.exe", "--exec", *launcher, "./" + gcc + ".bin"], work, 42)
    check([ROOT / "TEZZC/tezzc.exe", "buildexe", source, "old.tezx", "--target",
           "tezzos-x86_64", "--verify", "--repro"], work, 1, "unsupported target")
    assert not (work / "old.tezx").exists()
    return dict(console=records, hardware_core_c_sha256=ir,
                hardware_missing_flag_rejected=list(ir), uno_float_rejected=True,
                hosted_c_sha256=sha(work / "hosted.c"), hosted_c_exit={"linux": 42, "linux-arm64": 42},
                old_compiler_sha256=sha(ROOT / "TEZZC/tezzc.exe"), old_target_rejected=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--probes", type=Path, required=True, help="probes.py output directory")
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions must be enabled")
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT))
    probes = json.loads((args.probes / "report.json").read_text())
    reference = json.loads((ROOT / "TEZZ-OS/docs/tezx/n10-sdk.json").read_text())
    assert sha(args.tezzc) == probes["fresh"]
    assert sha(SDK / "bin/sdk.iso") == reference["stage"]["vm_sha256"]
    runs = []
    for run in (1, 2):
        with TemporaryDirectory(dir=args.probes.resolve()) as work:
            runs.append(replay(args.tezzc.resolve(), probes, Path(work), run))
        print("Additional targets passed", run, flush=True)
    assert runs[0] == runs[1]
    (args.probes / "targets.json").write_text(json.dumps(runs[0], indent=2) + "\n")


if __name__ == "__main__":
    main()
