"""T10 incremental equivalence tests and clean, cold and warm build measurements."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from threading import Barrier
from unittest.mock import patch

from measure import FLAGS, HERE, ROOT, TARGET, compile_pair, image, project, tezx_cache
from tezx_examples import N9_EXAMPLES


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inputs(out, compiler, sdk, report):
    base = out / "inputs"
    root = base / "project"
    (root / "deep").mkdir(parents=True)
    main = root / "main.tn"
    main.write_bytes(b'import "./first"\nfn main() -> int:\n  ret first.answer()+1\n')
    direct = root / "first.tn"
    direct.write_bytes(b'import "./deep/value"\nfn answer() -> int:\n  ret deep.value.item()+1\n')
    nested = root / "deep/value.tn"
    nested.write_bytes(b'fn item() -> int:\n  ret 40\n')
    lock = root / "deps.lock"
    lock.write_bytes(b"locked\n")
    tool = base / "test-tool.py"
    tool.write_bytes(b"# v1\n")
    cache = base / "cache"
    common = dict(project=root, compiler=compiler, sdk=sdk, tools=[tool], flags=FLAGS)
    rows = report["invalidation"] = {}

    def exercise(name, **options):
        config = common | options
        folder, flags = config["project"], config["flags"]

        def produce():
            return compile_pair(compiler, folder, flags)

        def forbidden():
            raise AssertionError("unexpected producer call")

        clean, debug = produce()
        info = image.inspect_image(clean)
        assert project.source_map(info, folder / "out/app.tezdbg")
        result = tezx_cache.build(cache, produce, **config)
        assert result == (clean, debug, False), name
        assert tezx_cache.build(cache, forbidden, **config) == (clean, debug, True), name
        rows[name] = dict(image=info["sha256"], symbols=sha256(debug).hexdigest())
        return clean, debug

    baseline = exercise("baseline")
    record, = cache.glob("*.tezcache")
    relocated = base / "moved"
    shutil.copytree(root, relocated, ignore=shutil.ignore_patterns("out"))
    assert tezx_cache.build(cache, None, **(common | {"project": relocated})) == (*baseline, True)
    assert not (relocated / "out").exists()
    assert str(base).encode() not in record.read_bytes()

    previous = baseline
    for name, src, before, after in (
            ("entry", main, b"+1", b"+2"), ("direct", direct, b"+1", b"+3"),
            ("transitive", nested, b"40", b"41"), ("lock", lock, b"locked", b"edited"),
            ("tool", tool, b"v1", b"v2"), ("sdk", sdk / "target.json", b"97", b"98")):
        stat = src.stat()
        original = src.read_bytes()
        updated = original.replace(before, after)
        assert updated != original and len(updated) == len(original)
        src.write_bytes(updated)
        os.utime(src, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        result = exercise(name)
        if name in ("entry", "direct", "transitive"):
            assert previous[0] != result[0]
        else:
            assert previous == result
        previous = result

    # These labels describe separate cache identities. The compiler has only
    # one supported TEZX target and ABI. Never store a mislabeled image.
    class Unsupported(Exception):
        pass

    def refused():
        raise Unsupported

    other = base / "other-compiler"
    other.write_bytes(b"unavailable toolchain")
    for name, value in (("compiler", other), ("abi", "2.0"), ("target", "tezzos-arm64"),
                        ("cpu", "x86-64-v2")):
        try:
            tezx_cache.build(cache, refused, **(common | {name: value}))
        except Unsupported:
            rows[name] = "miss, producer refused"
        else:
            raise AssertionError("mismatched build reused for " + name)

    exercise("flags", flags=FLAGS + ("--ir-opt=all", "--tezx-opt=all"))
    exercise("simd", flags=FLAGS + ("--vectorize", "--tezx-simd=sse2-tested"), cpu="sse2-tested")

    def fail(name, action, reason):
        try:
            action()
        except ValueError as exc:
            assert reason in str(exc), exc
            rows[name] = "refused"
            return
        raise AssertionError(name)

    count = len(list(cache.glob("*.tezcache")))
    broken = root / "broken.tn"
    nested.write_bytes(b"fn item() -> int:\n  ret unknown_value\n")
    fail("compile_error", lambda: tezx_cache.build(cache, lambda: compile_pair(compiler, root),
                                                  **common), "unknown_value")
    fail("mixed_pair", lambda: tezx_cache.build(cache, lambda: (baseline[0], previous[1]),
                                               **common), "does not match")

    def racing():
        broken.write_bytes(b"// generated during compile\n")
        return baseline

    fail("input_race", lambda: tezx_cache.build(cache, racing, **common), "inputs changed")
    assert len(list(cache.glob("*.tezcache"))) == count

    # Exercise recovery in a separate directory using the moved copy.
    fallback = base / "recovery"
    config = common | {"project": relocated}

    def repair():
        return tezx_cache.build(fallback, lambda: compile_pair(compiler, relocated), **config)

    assert repair() == (*baseline, False)
    target, = fallback.glob("*.tezcache")
    good = target.read_bytes()
    for name, bad in (("truncated", good[:6]), ("wrong_key", record.read_bytes()),
                      ("altered", good[:-1] + bytes([good[-1] ^ 1])),
                      ("trailing", good + b"!")):
        assert good != bad
        target.write_bytes(bad)
        assert repair() == (*baseline, False) and target.read_bytes() == good
        assert repair() == (*baseline, True)
        rows[name] = "repaired"

    sync = Barrier(2)
    concurrent = base / "concurrent"

    def simultaneous():
        sync.wait(timeout=15)
        return baseline

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(tezx_cache.build, concurrent, simultaneous, **config) for _ in range(2)]
        assert all(job.result() == (*baseline, False) for job in jobs)
    assert list(concurrent.iterdir()) == [concurrent / target.name]
    assert tezx_cache.build(concurrent, None, **config) == (*baseline, True)
    rows["concurrent"] = "one complete pair"

    # Force the exact race even on filesystems that allow replacing an
    # open file. A completed identical publication must be usable at once.
    key = bytes.fromhex(target.stem)
    with patch.object(Path, "replace", side_effect=PermissionError("destination busy")) as rename:
        tezx_cache._store(target, key, *baseline)
        assert rename.call_count == 1
    assert target.read_bytes() == good
    rows["locked_winner"] = "accepted identical pair"

    # A denial alone cannot establish a cache hit. Reject a stale key and
    # preserve the original error if the destination stays inaccessible.
    target.write_bytes(record.read_bytes())
    with patch.object(Path, "replace", side_effect=PermissionError("persistent denial")), \
            patch.object(tezx_cache, "sleep"):
        try:
            tezx_cache._store(target, key, *baseline)
        except PermissionError as error:
            assert str(error) == "persistent denial"
        else:
            raise AssertionError("unexpected success with the wrong record")
    assert target.read_bytes() == record.read_bytes()
    rows["locked_wrong_key"] = "refused"

    original = Path.replace
    attempts = []

    def transient(src, dst):
        attempts.append(dst)
        if len(attempts) == 1:
            raise PermissionError("transient denial")
        return original(src, dst)

    with patch.object(Path, "replace", transient):
        tezx_cache._store(target, key, *baseline)
    assert attempts == [target, target] and target.read_bytes() == good
    assert list(fallback.iterdir()) == [target]
    rows["locked_recovery"] = "retried stale pair"

    # Readers can see a sharing violation between stat and open.
    original_open = Path.open
    failed = []

    def transient_read(path, *args, **kwargs):
        if not failed:
            failed.append(path)
            raise PermissionError("replacing destination")
        return original_open(path, *args, **kwargs)

    with patch.object(Path, "open", transient_read):
        assert tezx_cache._load(target, key) == baseline
    assert failed == [target]
    rows["locked_read"] = "retried open"

    def publish_and_read(path, barrier):
        barrier.wait(timeout=15)
        tezx_cache._store(path, key, *baseline)
        assert tezx_cache._load(path, key) == baseline

    stress = base / "stress"
    stress.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for n in range(16):
            barrier = Barrier(4)
            jobs = [pool.submit(publish_and_read, stress / str(n), barrier) for _ in range(4)]
            for job in jobs:
                job.result()
    assert len(list(stress.iterdir())) == 16
    rows["parallel_reads"] = "64 publications with readback"
    print("PASS", len(rows), "invalidation and integrity cases, relocated hit", flush=True)


def example(out, app, name, role, rights):
    root = out / app
    spec = project.new(root, "console", app)
    spec["manifest"].update(name=name, app_version="1.0.0", role=role, rights=rights)
    spec["expect"] = {"exit": 0, "stdout": ""}
    (root / "tezz.json").write_text(json.dumps(spec), encoding="utf-8")
    src = ROOT / "TEZZ-OS/apps" / app.split(".")[1]
    shutil.copyfile(src / "native/main.tn", root / "main.tn")
    helper = {"local.calculator": "calculator.tn", "local.textfind": "matcher.tn"}.get(app)
    if helper:
        shutil.copyfile(src / helper, root / helper)
    project.load(root, "0.1.39", 100)
    return root


def sample(cc, root, sdk, cache):
    args = [sys.executable, "-B", HERE / "measure.py", cc, root, sdk, cache or "-"]
    result = subprocess.run(args, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf8", "replace"))
    return json.loads(result.stdout)


def summarize(rows):
    durations = sorted(r["ns"] / 1_000_000 for r in rows)
    def milliseconds(field):
        return round(median(r[field] for r in rows) / 1_000_000, 3)

    return dict(median_ms=round(median(durations), 3),
                p95_ms=round(durations[ceil(len(rows) * 0.95) - 1], 3),
                p99_ms=round(durations[ceil(len(rows) * 0.99) - 1], 3),
                maximum_ms=round(durations[-1], 3),
                lookup_ms=milliseconds("lookup_ns"), producer_ms=milliseconds("producer_ns"),
                validation_and_publish_ms=milliseconds("validation_and_publish_ns"),
                driver_peak_bytes=max(r["driver_peak_bytes"] for r in rows),
                compiler_peak_bytes=max(r["compiler_peak_bytes"] or 0 for r in rows))


def benchmark(out, cc, sdk, trials, report, reference):
    # Alternate the clean and incremental runs. A warm lookup always follows
    # publication to a distinct cold cache for that project and trial.
    for details in N9_EXAMPLES:
        app = details[0]
        root = example(out, *details)
        data = report["benchmarks"][app] = {}
        rows = data["runs"] = {"clean": [], "cold": [], "warm": []}
        if reference:
            rows["reference"] = []
        for i in range(trials):
            cold = out / "artifacts" / app / str(i)
            assert not cold.exists()
            direct = ["clean"] + (["reference"] if reference else [])
            order = ["cold", "warm", *reversed(direct)] if i % 2 else [*direct, "cold", "warm"]
            for mode in order:
                compiler = reference if mode == "reference" else cc
                use = cold if mode in ("cold", "warm") else None
                item = sample(compiler, root, sdk, use)
                assert item["hit"] == (mode == "warm")
                rows[mode].append(item)
        for key in ("image_sha256", "symbols_sha256", "image_bytes", "symbols_bytes", "mapped_bytes"):
            values = {r[key] for run in rows.values() for r in run}
            assert len(values) == 1, (app, key, values)
            data[key] = values.pop()
        summary = data["summary"] = {name: summarize(run) for name, run in rows.items()}
        clean = summary["clean"]["median_ms"]
        for mode in ("cold", "warm"):
            data[mode + "_vs_clean_pct"] = round(100 * (summary[mode]["median_ms"]/clean - 1), 2)
        if reference:
            data["clean_vs_reference_pct"] = round(100 * (clean / summary["reference"]["median_ms"] - 1), 2)
        print("PASS", app, data["image_bytes"], "image bytes, median ms",
              {k: v["median_ms"] for k, v in summary.items()}, flush=True)


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--reference-tezzc", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if args.trials < 3:
        parser.error("at least three trials required")
    cc = args.tezzc.resolve(strict=True)
    reference = args.reference_tezzc.resolve(strict=True) if args.reference_tezzc else None
    out = args.out.resolve()
    out.mkdir(parents=True)
    sdk = shutil.copytree(project.SDK, out / "sdk/v1")
    shutil.copyfile(ROOT / "version.json", out / "version.json")
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "packages"),
                      TEZZ_SDK_ROOT=str(out), TEZZ_SDK_DIR=str(out))
    report = dict(passed=False, system=platform.system(), machine=platform.machine(),
                  compiler=digest(cc), cache_tool=digest(Path(tezx_cache.__file__)),
                  reference=digest(reference) if reference else None, flags=FLAGS, target=TARGET,
                  trials=args.trials, benchmarks={})
    try:
        inputs(out, cc, shutil.copytree(sdk, out / "inputs/sdk"), report)
        benchmark(out, cc, sdk, args.trials, report, reference)
        assert report["compiler"] == digest(cc)
        assert report["cache_tool"] == digest(Path(tezx_cache.__file__))
        if reference:
            assert report["reference"] == digest(reference)
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
