"""Run real TEZX fault and probe sessions in QEMU, then inspect T7 offscreen frames."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OS = ROOT / "TEZZ-OS"
TOOLS = ROOT / "tools"
sys.path[:0] = [str(TOOLS), str(OS / "scratch")]
import tezx_trace as trace
from tezsdk import guest
import test_tezx_n6_symbols as fixture


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def invoke(*options, success=True):
    cmd = [sys.executable, "-B", TOOLS / "tezx_trace.py", *options]
    p = subprocess.run(cmd, capture_output=True, timeout=30)
    assert p.returncode == (0 if success else 2), p.stderr
    if success:
        return json.loads(p.stdout)
    assert not p.stdout and b"Traceback" not in p.stderr
    return p.stderr


def reject(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError("expected rejected event or source map")


def launch(args, mode, flags, test):
    work = args.out / mode / test
    work.mkdir(parents=True)
    if test == "fault":
        (work / "main.tn").write_text(fixture.MAIN, encoding="ascii")
        (work / "lib/math").mkdir(parents=True)
        (work / "lib/math/calc.tn").write_text(fixture.LIB, encoding="ascii")
    else:
        shutil.copytree(OS / "sdk/v1/os", work / "os")
        shutil.copyfile(HERE / "probe.tn", work / "probe.tn")
        shutil.copyfile(HERE / ("nested.tn" if test == "nested" else "workload.tn"), work / "main.tn")
    cmd = [args.tezzc, "buildexe", "main.tn", "app.tezx", "--target", "tezzos-x86_64",
           "--verify", "--repro", "--tezdbg", "app.tezdbg", *flags]
    env = dict(os.environ, TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"))
    subprocess.run(cmd, env=env, cwd=work, check=True, timeout=60)
    path = work / "app.tezx"
    result = guest.run(path.read_bytes(), args.guest)
    save(work / "guest.json", result)
    return path, result


def fault_test(args, mode, flags):
    path, guest_data = launch(args, mode, flags, "fault")
    assert guest_data["reason"] == "fault" and guest_data["value"] == 0, guest_data["reason"]
    cli = ["--image", path, "--guest-result", path.parent / "guest.json"]
    actual = invoke("fault", *cli, "--local")
    assert actual == trace.diagnose(path, guest_data, local=True)
    frame, = actual["stack"]
    assert (frame["file"], frame["function"], frame["line"]) == ("lib/math/calc.tn", "quotient", 3)
    sites = invoke("breakpoints", "--image", path, "--site", "lib/math/calc.tn:3")["ranges"]
    assert len(sites) == 1 + bool(flags)
    assert sum(r["rva"] <= frame["rva"] < r["end_rva"] for r in sites) == 1
    assert all(r["function"].startswith("fn-") and r["file"].startswith("module-") for r in sites)
    invoke("breakpoints", "--image", path, "--site", "main.tn:2", success=False)

    def checked(**changes):
        return trace.diagnose(path, {**guest_data, **changes})
    # Simulate an external debugger that captured the caller's return RVA.
    caller = trace.Symbols(path).sites("main.tn", 5)[0]
    frames = checked(return_rvas=[caller["end_rva"]])["stack"]
    assert len(frames) == 2 and frames[1]["line"] == 5 and frames[1]["function"] == "main"
    assert checked(fault_rva=0)["stack"][0]["line"] is None
    for changes in (dict(return_rvas=[0]), dict(return_rvas=[1]*64), dict(fault_rva=True),
                    dict(fault_rva=2**32), dict(reason="exit"), dict(build_id="f"*32)):
        reject(lambda: checked(**changes))

    private = "UserEmail-123"
    safe = checked(stdout=private, detail=private, location={"file": "/home/" + private})
    assert safe == invoke("fault", *cli)
    assert all(s not in json.dumps(safe) for s in (private, "quotient", "calc.tn", "stdout"))
    symbols = path.with_suffix(".tezdbg")
    bad = json.loads(symbols.read_bytes())
    mismatch = path.parent / "mismatch.json"
    save(mismatch, dict(bad, image_sha256="0"*64))
    reject(trace.diagnose, path, guest_data, mismatch)
    bad["ranges"][0]["file"] = "/home/" + private
    save(mismatch, bad)
    reject(trace.diagnose, path, guest_data, mismatch)
    err = invoke("fault", *cli, "--symbols", mismatch, success=False)
    assert private.encode() not in err and str(path.parent).encode() not in err
    return dict(image=digest(path), symbols=digest(symbols), ranges=len(sites), fault=safe)


def nested_test(args, mode, flags):
    path, guest_data = launch(args, mode, flags, "nested")
    cli = ["fault", "--image", path, "--guest-result", path.parent / "guest.json", "--recorded"]
    frames = invoke(*cli, "--local")["stack"]
    assert [(r["function"], r["line"]) for r in frames] == [
        ("divide", 7), ("run_job", 10), ("app_main", 15)]
    assert [r["rva"] for r in frames] == [guest_data["fault_rva"], None, None]
    actual = invoke(*cli)
    assert [r["function"] for r in actual["stack"]] == ["fn-1", "fn-2", "app_main"]
    reject(trace.diagnose, path, dict(guest_data, stdout_hex=guest_data["stdout_hex"][:-96]),
           None, False, True)
    return dict(image=digest(path), symbols=digest(path.with_suffix(".tezdbg")), fault=actual)


def profile_test(args, mode, flags):
    path, guest_data = launch(args, mode, flags, "profile")
    assert (guest_data["reason"], guest_data["value"]) == ("exit", 42)
    cli = ["--image", path, "--guest-result", path.parent / "guest.json"]
    report = invoke("profile", *cli)
    assert report == trace.profile(path, guest_data)
    assert len(report["tasks"]) == 2 and len(report["functions"]) == 4
    assert len(report["timeline"]) == 13 and report["timeline"][0]["ns"] == 0
    for task in report["tasks"]:
        assert task["peak_depth"] == 2 and task["allocated_bytes"] == 96
        assert task["stack"] == [] and not task["waiting"]
        calls = [r for r in report["functions"] if r["task"] == task["task"]]
        assert sum(r["self_ns"] for r in calls) == task["active_ns"]
        assert all(r["calls"] == 1 and r["inclusive_ns"] >= r["self_ns"] for r in calls)
    assert [r["event"] for r in report["timeline"] if r["task"] == 2] == [
        "enter", "enter", "alloc", "exit", "exit"]
    allocation = report["allocation"]
    assert allocation["bytes"] == 192 and allocation["count"] == 2
    assert allocation["peak_bytes"] == allocation["leak_bytes"] == 96
    assert len(allocation["outstanding"]) == 1 and allocation["outstanding"][0]["task"] == 2
    snapshot = invoke("profile", *cli, "--stop-at", "8", "--local")
    assert [s["function"] for s in snapshot["stop"]["stack"]] == ["allocate", "app_main"]
    assert snapshot["allocation"]["leak_bytes"] is None
    assert "allocate\"" not in json.dumps(report) and "stdout" not in json.dumps(report)
    records = list(trace.RECORD.iter_unpack(bytes.fromhex(guest_data["stdout_hex"])))
    # A deterministic clock distinguishes active and blocked elapsed time
    # even when two guest reads occur within the same clock tick.
    def replay(items):
        stream = b"".join(trace.RECORD.pack(*r) for r in items)
        return trace.profile(path, dict(guest_data, stdout_hex=stream.hex()))
    rows = [[r[0], i*100, *r[2:]] for i, r in enumerate(records)]
    timed = replay(rows)
    assert timed["tasks"][0]["wait_ns"] == 600 and timed["tasks"][0]["active_ns"] == 600
    assert timed["tasks"][1]["active_ns"] == 400
    assert replay(rows[:9] + [[rows[8][0], 850, rows[8][2], 4, 1, 0]] + rows[9:])["allocation"]["leak_bytes"] == 0
    for items in (rows[:-1], rows[1:], rows[:2]+rows[3:], rows[:3]+rows[2:],
                  rows[:5]+rows[6:], rows[:11]+rows[12:], rows[::-1]):
        reject(replay, items)
    reject(trace.profile, path, dict(guest_data, stdout_hex="ab"))
    return dict(image=digest(path), symbols=digest(path.with_suffix(".tezdbg")), report=report)


def inspect_gui(args):
    html = args.out / "inspector.html"
    data = invoke("frames", "--report", args.frames, "--html", html)
    frames = data["frames"]
    assert len(frames) == 16 and len({(f["width"], f["height"], f["dpi"]) for f in frames}) == 4
    assert all(len(f["nodes"]) == 7 and f["focused_controls"] == 1 and f["clipped"] == 0 for f in frames)
    assert html.read_text(encoding="utf8").count("<details") == 16
    invoke("frames", "--report", args.frames, "--html", html, success=False)
    capture = json.loads(args.frames.read_bytes())
    view = capture["modes"]["default"]["views"]["desktop"]
    frame = view["frames"][0]
    frame["tree"][1][2] = -1
    frame["tree"][1][-1] = "private text <script>"
    frame["input_to_submit_ns"] = 20000000
    output = trace.layout(capture)
    first = output["frames"][0]
    assert first["clipped"] == 1 and first["over_budget"]
    stripped = trace.layout_page(capture) + json.dumps(output)
    assert all(s not in stripped for s in ("private text", "<script>", "Account", "Display name"))
    frame["tree"][1][2] = "bad coordinate"
    reject(trace.layout, capture)
    return dict(report=digest(args.frames), html=digest(html), frames=len(frames))


def main():
    if not __debug__:
        raise SystemExit("Python assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("tezzc", "guest", "frames", "out"):
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    for k in ("tezzc", "guest", "frames"):
        setattr(args, k, getattr(args, k).resolve(strict=True))
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    report = dict(passed=False, compiler=digest(args.tezzc), vm=digest(args.guest), modes={})
    try:
        report["gui"] = inspect_gui(args)
        for mode, flags in (("default", []), ("combined", ["--ir-opt=all", "--tezx-opt=all"])):
            results = report["modes"][mode] = {}
            results["fault"] = fault_test(args, mode, flags)
            results["nested"] = nested_test(args, mode, flags)
            results["profile"] = profile_test(args, mode, flags)
            print("PASS", mode, "fault, breakpoint, replay, allocation and scheduler probes", flush=True)
        assert digest(args.tezzc) == report["compiler"] and digest(args.guest) == report["vm"]
        report["passed"] = True
        print("PASS 6 guest runs, 16 offscreen GUI trees and redaction checks")
    finally:
        save(args.out / "report.json", report)


if __name__ == "__main__":
    main()
