"""Rebuild known TEZX map fixtures and check their exact bytes on a native x64 CPU."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import struct
import subprocess

CASES = ("map_scalar", "map_vector", "map_optimized", "stream_scalar", "stream_vector")


def prepare(folder, compiler, report):
    from backend import experiments, n2, n3, ROOT

    data = json.loads(report.read_text())
    if data["compiler"] != sha256(compiler.read_bytes()).hexdigest():
        raise ValueError("Compiler differs from the tested build")
    folder.mkdir(parents=True)
    os.environ.update(TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT), TEZZ_BUILD_CACHE="0",
                      TEZZ_PACKAGE_CACHE=str(folder / "cache"))
    (folder / "launch.bin").write_bytes(n2.launch_record())
    n2.assemble(folder, n3.HERE / "time.S", "timer")
    manifest = {}
    for name, source, _, expected in experiments():
        if name not in CASES:
            continue
        row = data["experiments"][name]
        (folder / "input.tn").write_bytes(source)
        (folder / "result.tezx").unlink(missing_ok=True)
        image, _ = n3.build(folder, compiler, row["flags"])
        if expected != 42 or sha256(image).hexdigest() != row["sha256"]:
            raise ValueError(name)
        n2.link_fixture(folder, image, n2.BASES[0], ["timer.o"], {})
        probe = folder / name
        (folder / "probe").rename(probe)
        manifest[name] = sha256(probe.read_bytes()).hexdigest()
    if set(manifest) != set(CASES):
        raise ValueError("Missing probe")
    (folder / "maps.json").write_text(json.dumps(manifest, indent=2) + "\n")


def measure(folder):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Requires Linux x86-64 or x86-64 WSL")
    manifest = json.loads((folder / "maps.json").read_text())
    for name in CASES:
        if sha256((folder / name).read_bytes()).hexdigest() != manifest[name]:
            raise ValueError("Probe mismatch " + name)
    samples = {name: [] for name in CASES}
    for pair in range(16):
        for name in (reversed(CASES) if pair % 2 else CASES):
            raw = subprocess.check_output([folder / name], timeout=10)
            elapsed, status = struct.unpack("<qq", raw)
            if elapsed <= 0 or status != 42:
                raise ValueError((name, elapsed, status))
            if pair:
                samples[name].append(elapsed)
    print(json.dumps(dict(host=platform.platform(), probes=manifest, run_ns=samples,
                          median_ns={k: median(v) for k, v in samples.items()})))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_subparsers(required=True, dest="action")
    build = args.add_parser("prepare")
    build.add_argument("folder", type=Path)
    build.add_argument("--tezzc", type=Path, required=True)
    build.add_argument("--report", type=Path, required=True)
    run = args.add_parser("measure", help="Run only your own freshly prepared, trusted probes")
    run.add_argument("folder", type=Path)
    options = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions")
    if options.action == "prepare":
        prepare(options.folder.resolve(), options.tezzc.resolve(strict=True), options.report)
    else:
        measure(options.folder.resolve())
