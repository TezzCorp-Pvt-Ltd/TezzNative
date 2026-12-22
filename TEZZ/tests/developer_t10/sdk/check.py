"""Rehearse the T10 guide on a clean host with only the staged SDK."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / "tools/tezx_dev.py"
CLI = ROOT / "tools/tezsdk"
EXAMPLES = {"app": "local.calculator", "service": "local.reminder", "textfind": "local.textfind"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def replay(work, expected, report):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("TEZZ", "TN_", "PYTHON"))}
    env.update(HOME=str(work), USERPROFILE=str(work), PYTHONDONTWRITEBYTECODE="1")
    env.pop("VIRTUAL_ENV", None)

    def invoke(tool, *args, error=None):
        result = subprocess.run([sys.executable, "-B", "-E", "-s", tool, *args],
                                cwd=work, env=env, capture_output=True, timeout=210)
        message = result.stderr.decode(errors="replace")
        if error:
            assert result.returncode != 0 and error in message, (args[0], message)
            report["refused"].append(error)
            return
        if result.returncode:
            raise ValueError(f"{tool.name} {args[0]} failed: {message}")
        return json.loads(result.stdout)

    def dev(*args, **opts):
        return invoke(DEV, *args, **opts)

    def sdk(*args, **opts):
        return invoke(CLI, *args, **opts)

    report["inventory"] = dev("verify-sdk", expected)
    dev("verify-sdk", "0"*64, error="SDK manifest differs")
    with TemporaryDirectory() as tmp:
        private = Path(tmp) / "test-private"
        public = Path(tmp) / "test-public"
        other = Path(tmp) / "other-public"
        sdk("keygen", "--preview", private, public)
        sdk("keygen", "--preview", Path(tmp) / "other-private", other)
        for kind in (*EXAMPLES, "worker", "fault", "library"):
            path = work / ("project " + kind)
            dev("new", kind, path)
            dev("fmt", path)
            dev("fmt", path, "--check")
            row = report["examples"][kind] = {}
            for optimized in (False, True):
                if optimized and kind == "library":
                    continue
                flags = ["--optimized"] if optimized else []
                build = dev("test", path, *flags)
                assert build.get("guest_exit") == 42 or kind == "fault"
                if kind == "fault":
                    assert build["fault"]["stack"][0]["line"] == 3
                key = "optimized" if optimized else "default"
                row[key] = build
                binary = path / "out/app.tezx"
                assert sdk("inspect", binary)["sha256"] == build["image"]
                clean = dev("build", path, "--clean", *flags)
                assert not clean.get("hit") and clean["image"] == build["image"]
                assert digest(binary) == build["image"]
                if kind == "library":
                    assert digest(path / "out/library.json") == build["archive"]
                    continue
                assert not build["hit"] and digest(path / "out/app.tezdbg") == build["symbols"]
                cached = dev("build", path, *flags)
                assert cached["hit"] and cached["image"] == build["image"] and cached["symbols"] == build["symbols"]
            if kind in EXAMPLES:
                name = EXAMPLES[kind]
                draft = path / "out/app.unsigned.tez"
                signed = work / (name + ".tez")
                packaged = dev("package", path)
                assert packaged["draft"] == digest(draft) and packaged["image"] == row["default"]["image"]
                assert dev("package", path, "--clean")["draft"] == packaged["draft"]
                row["draft"] = packaged["draft"]
                sdk("sign", "--preview", draft, private, signed)
                assert sdk("inspect", signed)["id"] == name
                checked = sdk("verify", signed, public, "--id", name, "--os-version", "0.1.39", "--os-build", "100")
                assert checked["image_sha256"] == packaged["image"]
                dev("install", signed, "--id", name, "--public", other, error="untrusted publisher")
                installed = dev("install", signed, "--id", name, "--public", public)
                assert installed["package"] == digest(signed)
                assert all(installed[k] for k in ("installed", "removed", "remounted"))
                row["installation"] = installed
            if kind == "app":
                lock = path / "sdk.lock"
                saved = lock.read_bytes()
                lock.write_bytes(saved.replace(b"tezzos-x86_64", b"foreign-target"))
                dev("build", path, error="SDK lock mismatch")
                lock.write_bytes(saved)
                binding = path / "os/abi.tn"
                saved = binding.read_bytes()
                binding.write_bytes(saved + b"\n// modified\n")
                dev("build", path, error="incompatible SDK binding")
                binding.write_bytes(saved)
            print("PASS", kind, row["default"]["image"][:12], flush=True)
    assert dev("verify-sdk", expected) == report["inventory"]


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    args = p.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        p.error("choose a fresh output outside the SDK")
    out.mkdir(parents=True)
    cc = ROOT / "bin" / ("tezzc.exe" if os.name == "nt" else "tezzc")
    report = dict(passed=False, system=platform.system(), machine=platform.machine(),
                  compiler=digest(cc), vm=digest(ROOT / "bin/sdk.iso"), examples={}, refused=[])
    try:
        with TemporaryDirectory(prefix="clean tezz ") as tmp:
            replay(Path(tmp), args.sha256, report)
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
