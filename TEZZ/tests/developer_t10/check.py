"""Build a private T10 archive, test an extracted copy, or compare two runs."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[3]


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def archive(sdk, dest):
    paths = sorted(p for p in sdk.rglob("*") if p.is_file())
    if os.name == "nt":
        with zipfile.ZipFile(dest, "x") as z:
            for path in paths:
                entry = zipfile.ZipInfo(path.relative_to(sdk.parent).as_posix())
                z.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    else:
        with dest.open("xb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz:
            with tarfile.open(mode="w|", fileobj=gz) as tar:
                for path in paths:
                    entry = tarfile.TarInfo(path.relative_to(sdk.parent).as_posix())
                    entry.size = path.stat().st_size
                    entry.mode = 0o755 if entry.name in ("sdk/bin/tezzc", "sdk/bin/tezzstore") else 0o644
                    with path.open("rb") as stream:
                        tar.addfile(entry, stream)


def qualify(cc, guest, out):
    out.mkdir(parents=True)
    with TemporaryDirectory(prefix="tee sdk ") as tmp:
        work = Path(tmp)
        sdk = work / "sdk"
        subprocess.run([sys.executable, "-B", ROOT / "tools/stage_tezx_dev.py", "--tezzc", cc,
                        "--vm", guest, "--out", sdk], cwd=work, check=True, timeout=360)
        pin = digest(sdk / "SHA256SUMS")
        name = ("tezx-t10-windows-x64.zip" if os.name == "nt" else
                f"tezx-t10-linux-{platform.machine()}.tar.gz")
        bundle = work / name
        archive(sdk, bundle)
        archive(sdk, work / "repeat")
        assert digest(bundle) == digest(work / "repeat")
        with TemporaryDirectory(prefix="test extracted ") as extracted:
            # Only unpack our own archive, made from the staging allowlist above.
            if os.name == "nt":
                with zipfile.ZipFile(bundle) as z:
                    z.extractall(extracted)
            else:
                with tarfile.open(bundle) as tar:
                    tar.extractall(extracted, filter="data")
            subprocess.run([sys.executable, "-B", "sdk/tools/replay.py", "--sha256", pin,
                            "--out", out / "results"], cwd=extracted, check=True, timeout=900)
        path = out / "results/report.json"
        report = json.loads(path.read_bytes())
        assert report["passed"] and report["inventory"]["manifest"] == pin
        record = dict(archive=name, sha256=digest(bundle), manifest=pin, bytes=bundle.stat().st_size,
                      compiler=digest(cc), guest=digest(guest), report=digest(path))
        (out / name).write_bytes(bundle.read_bytes())
        assert digest(out / name) == record["sha256"]
        (out / "release.json").write_text(json.dumps(record, indent=2) + "\n", encoding="ascii")
        print(json.dumps(record))


def compare(directories):
    outputs = []
    systems = set()
    for directory in directories:
        release = json.loads((directory / "release.json").read_bytes())
        path = directory / "results/report.json"
        assert digest(path) == release["report"]
        assert digest(directory / release["archive"]) == release["sha256"]
        report = json.loads(path.read_bytes())
        systems.add(report["system"])
        assert report["passed"] and report["compiler"] == release["compiler"]
        assert report["inventory"]["manifest"] == release["manifest"]
        values = {"guest": report["vm"]}
        for name in ("app", "service", "textfind", "worker", "fault", "library"):
            example = report["examples"][name]
            if name in ("app", "service", "textfind"):
                values[name + ".draft"] = example["draft"]
            for mode in (["default"] if name == "library" else ["default", "optimized"]):
                for field in ("image", "archive" if name == "library" else "symbols"):
                    values[f"{name}.{mode}.{field}"] = example[mode][field]
        outputs.append(values)
    assert systems == {"Windows", "Linux"}
    different = [k for k in outputs[0] if outputs[0][k] != outputs[1][k]]
    if different:
        raise ValueError("Cross-host differences in " + ", ".join(different))
    print("PASS Windows and Linux", len(outputs[0]), "identical digests")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs=2, type=Path)
    for name in ("tezzc", "guest", "out"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if args.compare:
        compare(args.compare)
    elif args.tezzc and args.guest and args.out:
        qualify(args.tezzc.resolve(strict=True), args.guest.resolve(strict=True), args.out.absolute())
    else:
        parser.error("provide --tezzc, --guest and --out, or --compare WINDOWS LINUX")
