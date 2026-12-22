"""T4 cross-target tests and task lifetime checks inside the TEZZOS SDK VM."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "abi_t2"))
import run as t2
from limits import launch

TARGET = t2.n2.TARGET
SIGNATURE = "TEZX concurrency intrinsic signature mismatch"
MAIN = "fn main() -> int: ret 42\n"
REJECTIONS = {
    "atomic_width": ("unsafe extern fn tn_atomic_load(p:*u8) -> int\n" + MAIN, SIGNATURE),
    "atomic_safe": ("extern fn tn_atomic_store(p:*int,v:int) -> int\n" + MAIN, SIGNATURE),
    "fake_frame": ("extern fn tn_task_frame_new(x:int,y:int) -> *char\n" + MAIN, SIGNATURE),
    "callback": ("extern fn tn_async_spawn1(f:fn(int,int)->int,x:int) -> *char\n" + MAIN, "parameter 1 requires fn(int)->int"),
    "reserved": ("fn __tz4_switch() -> int: ret 0\n" + MAIN, "reserved TEZX runtime name"),
    "async_entry": ("async " + MAIN, "program entry main cannot be async"),
    "offload": ("""fn work() -> int: ret 42
fn main() -> int:
  let job = offload(work())
  let out = await job
  ret result_value(out)
""", "TEZX has no blocking worker pool"),
    "two_owners": ("""extern fn tezzos_worker() -> int
fn worker(x:int) -> int: ret x
fn main() -> int:
  tezzos_worker()
  ret sleep_ms(1)
""", "cannot combine with tezzos_worker"),
}


def portable():
    for row in json.loads((t2.AUDIT / "cases.json").read_text()):
        if row["phase"] == "T4":
            yield row["id"], (t2.AUDIT / row["source"]).read_text(), row["host"], b""
    for path in sorted((HERE / "portable").glob("*.tn")):
        yield path.stem, path.read_text(encoding="utf-8"), 42, b""
    yield "atomic_edges", (HERE / "hosted/atomic_edges.tn").read_text(), 0, b""


def guest_tasks(args, report):
    # Service 3 (monotonic time) and service 9 (sleep) need an actual kernel.
    root = args.out / "tasks"
    root.mkdir()
    modes = {"default": [], "combined": ["--ir-opt=all", "--tezx-opt=all"]}
    programs = [(p, 42, b"") for p in sorted((HERE / "tasks").glob("*.tn"))]
    programs.extend([(HERE / "support/imported.tn", 42, b""),
                     (HERE / "support/stack_limit.tn", -1, b""),
                     (HERE / "support/implicit_drain.tn", 42, b"7\n")])
    for path, status, output in programs:
        work = root / path.stem
        work.mkdir()
        if path.stem == "imported":
            shutil.copyfile(HERE / "support/jobs.tn", work / "jobs.tn")
        shutil.copyfile(path, work / "input.tn")
        for mode, flags in modes.items():
            dest = work / (mode + ".tezx")
            t2.invoke(work, [args.tezzc, "buildexe", "input.tn", dest.name,
                             "--target", TARGET, "--verify", "--repro", *flags])
            image = dest.read_bytes()
            launch(image, args.guest, status, output)
            report["tasks"][path.stem + "/" + mode] = dict(
                sha256=sha256(image).hexdigest(), bytes=len(image), exit=status, stdout_hex=output.hex())
            print("PASS task", path.stem, mode, flush=True)


def reject(args, report):
    for name, (source, message) in REJECTIONS.items():
        work = args.out / "invalid" / name
        work.mkdir(parents=True)
        (work / "input.tn").write_bytes(source.encode())
        for flags in ([], ["--ir-opt=all", "--tezx-opt=all"]):
            out, err = t2.invoke(work, [args.tezzc, "buildexe", "input.tn", "fail.tezx",
                                        "--target", TARGET, "--verify", "--repro", *flags], 1)
            assert message.encode() in out + err and not (work / "fail.tezx").exists(), (name, out, err)
        report["rejections"][name] = message


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("tezzc", "out", "guest", "runtime-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--full", action="store_true", help="also run individual IR passes")
    args = parser.parse_args()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.guest = args.guest.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    sdk = args.out / "sdk"
    shutil.copytree(t2.ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(t2.ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    report = dict(passed=False, compiler=sha256(args.tezzc.read_bytes()).hexdigest(),
                  vm=sha256(args.guest.read_bytes()).hexdigest(), runtimes={}, tasks={},
                  guest=[], rejections={}, targets={name: {} for name in t2.TARGETS})
    for name in ("tnrt.dll", "libtnrt-native.so"):
        binary = shutil.copyfile(args.runtime_dir / name, sdk / "bin" / name)
        report["runtimes"][name] = sha256(binary.read_bytes()).hexdigest()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    try:
        reject(args, report)
        guest_tasks(args, report)
        checks = failures = 0
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [(target, case[0], pool.submit(t2.verify, args, target, case))
                    for case in portable() for target in t2.TARGETS]
            for target, name, job in jobs:
                row = report["targets"][target][name] = job.result()
                checks += len(row["modes"])
                failures += sum("failure" in m for m in row["modes"].values())
        assert not failures, failures
        for name, row in report["targets"][TARGET].items():
            if "exit" in row:
                for mode in ("default", "combined"):
                    image = (args.out / TARGET / name / (mode + ".tezx")).read_bytes()
                    assert sha256(image).hexdigest() == row["modes"][mode]["sha256"]
                    launch(image, args.guest, row["exit"], b"")
                    report["guest"].append(name + "/" + mode)
        assert report["compiler"] == sha256(args.tezzc.read_bytes()).hexdigest()
        report.update(passed=True, checks=checks)
        print(f"T4 passed {checks} differential checks, {2*len(report['rejections'])} rejections,"
              f" {len(report['tasks']) + len(report['guest'])} guest launches")
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
