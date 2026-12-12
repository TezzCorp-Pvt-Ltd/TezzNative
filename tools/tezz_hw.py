"""Build explicit TezzNative hardware profiles without a hosted runtime fallback."""
import argparse
import json
from pathlib import Path
import sys

from hardware.build import UEFI_ARCHES, build, build_uefi
from hardware.profiles import PROFILES, ROOT
from hardware.run import run_qemu, verify_uefi_gui


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show implemented target profiles and their limits")
    builder = commands.add_parser("build")
    builder.add_argument("source", type=Path)
    builder.add_argument("--target", choices=PROFILES, required=True)
    builder.add_argument("--compiler", type=Path, required=True)
    builder.add_argument("--out", type=Path, required=True)
    uefi = commands.add_parser("uefi-gui", help="build a freestanding graphical EFI application")
    uefi.add_argument("--arch", choices=UEFI_ARCHES, required=True)
    uefi.add_argument("--source", type=Path, default=ROOT / "TEZZ/examples/tezzos/desktop.tn")
    uefi.add_argument("--compiler", type=Path, required=True)
    uefi.add_argument("--out", type=Path, required=True)
    uefi.add_argument("--handoff", action="store_true", help="take ownership of the QEMU display and input devices")
    verify = commands.add_parser("verify-uefi-gui", help="verify the TEZZOS reference on a QEMU firmware display")
    verify.add_argument("--arch", choices=UEFI_ARCHES, required=True)
    verify.add_argument("--out", type=Path, required=True)
    verify.add_argument("--firmware", type=Path, required=True)
    verify.add_argument("--vars", type=Path, required=True)
    verify.add_argument("--timeout", type=float, default=75)
    runner = commands.add_parser("run")
    runner.add_argument("--target", choices=[name for name, profile in PROFILES.items() if "emulator" in profile], required=True)
    runner.add_argument("--out", type=Path, required=True)
    runner.add_argument("--expect", type=int, default=0)
    runner.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    if args.command == "list":
        for name, profile in PROFILES.items():
            print(name + ": " + profile["description"])
        return 0
    try:
        if args.command == "verify-uefi-gui":
            result = verify_uefi_gui(args.arch, args.out, args.firmware, args.vars, args.timeout)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "uefi-gui":
            result = build_uefi(args.arch, args.source, args.compiler, args.out, args.handoff)
            print(json.dumps({key: result[key] for key in ("target", "status", "image", "image_sha256")}, indent=2))
            return 0
        if args.command == "run":
            result = run_qemu(args.target, args.out, args.expect, args.timeout)
            print(json.dumps(result, indent=2))
            return int(result["status"] != "pass")
        result = build(args.target, args.source, args.compiler, args.out)
    except Exception as error:
        print("Hardware command failed: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps({key: result[key] for key in ("target", "status", "elf", "image", "image_sha256")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
