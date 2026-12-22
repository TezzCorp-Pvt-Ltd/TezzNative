"""Explain the TEZX byte changes between the archived N10 compiler and T9."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = ROOT / "TEZZ-OS/build/tezx-n10/sdk"
# SHA256SUMS of the original Windows SDK, recorded in docs/tezx/n10-sdk.json.
MANIFEST = "9aff05508bd01255d157bd9de27d022e564a0cb4fcc3c35a3e9508c74e1df8b7"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_stage(sdk):
    sums = sdk / "SHA256SUMS"
    assert digest(sums) == MANIFEST, "expected the original N10 Windows SDK manifest"
    entries = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        path = sdk / name
        assert path.resolve() == path and name not in entries
        assert digest(path) == expected, name
        entries[name] = expected
    assert len(entries) == 63
    assert {p.relative_to(sdk).as_posix() for p in sdk.rglob("*") if p.is_file()} == {
        "SHA256SUMS", *entries}
    return entries


def sources(folder, app, entries):
    """Require the same main file, helper modules and full set of OS bindings."""
    expected = {key.removeprefix("sdk/v1/"): value for key, value in entries.items()
                if key.startswith("sdk/v1/os/") and key.endswith(".tn")}
    prefix = "apps/" + app.removeprefix("local.") + "/"
    for key, value in entries.items():
        if key.startswith(prefix) and key.endswith(".tn"):
            expected[key.removeprefix(prefix).removeprefix("native/")] = value
    actual = {p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob("*.tn")}
    assert actual == expected, (app, "application or OS binding differs from N10")
    return expected


def build(project, src, work, files, compiler):
    work.mkdir(parents=True)
    (work / "resources").mkdir()
    for name in [*files, "tezz.json"]:
        dst = work / name
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(src / name, dst)
        if name in files:
            assert digest(dst) == files[name]
    project.load(work, "0.1.39", 100)
    data, info, symbols = project.build(work, str(compiler))
    mapped = defaultdict(list)
    for s in symbols:
        mapped[(s["file"], s["function"])].append((s["line"], s["end_rva"] - s["start_rva"]))
    segments = info["segments"]
    assert [s[-1] for s in segments] == [5, 1, 3]
    summary = {k: info[k] for k in ("sha256", "build_id", "file_bytes", "image_bytes",
                                     "format", "abi", "machine", "features", "entry_rva")}
    summary.update(rx_bytes=segments[0][1], functions=len(mapped), ranges=len(symbols),
                   segments=segments, data_digests=[sha256(data[f:f+n]).hexdigest()
                                                   for f, n, *_ in segments[1:]])
    return summary, mapped


def data_layout(segments):
    # Ignore offsets and virtual addresses shifted by code size.
    return [(size, memory, align, flags) for _, size, _, memory, align, flags in segments[1:]]


def compare(a, b):
    before, old = a
    after, new = b
    for field in ("format", "abi", "machine", "features", "entry_rva", "data_digests"):
        assert before[field] == after[field], field
    assert data_layout(before["segments"]) == data_layout(after["segments"])
    assert new.keys() < old.keys()
    assert all(old[k] == new[k] for k in new), "retained line or byte length changed"
    removed = []
    for key in sorted(old.keys() - new.keys()):
        assert key[0] != "main.tn", "root function removed"
        removed.append(dict(file=key[0], function=key[1], bytes=sum(n for _, n in old[key])))
    rx_delta = before["rx_bytes"] - after["rx_bytes"]
    assert rx_delta == sum(row["bytes"] for row in removed)
    return dict(n10=before, current=after, removed=removed, code_bytes_saved=rx_delta,
                file_bytes_saved=before["file_bytes"] - after["file_bytes"],
                span_saved=before["image_bytes"] - after["image_bytes"])


def duplication(cross, examples):
    """Compare debug-covered SDK code by source and by actual linked bytes."""
    groups = defaultdict(dict)
    for app, row in examples.items():
        work = cross / "first" / app
        info = row["current"]
        data = (work / "out/app.tezx").read_bytes()
        symbols = json.loads((work / "out/app.tezdbg").read_bytes())
        assert symbols["image_sha256"] == sha256(data).hexdigest() == info["sha256"]
        start, size, rva, *_ = info["segments"][0]
        end = rva
        for line in symbols["ranges"]:
            a, b = line["start_rva"], line["end_rva"]
            assert end <= a < b <= rva + size
            end = b
            file = line["file"]
            if file.startswith("os/"):
                key = (file, row["sources"][file], line["function"])
                groups[key].setdefault(app, bytearray()).extend(data[start + a - rva:start + b - rva])
    shared = [g for g in groups.values() if len(g) > 1]
    exact = 0
    for group in shared:
        total = sum(map(len, group.values()))
        exact += total - sum(map(len, set(map(bytes, group.values()))))
    return dict(repeated_functions=len(shared), repeated_bytes=sum(
        sum(map(len, g.values())) - max(map(len, g.values())) for g in shared),
        identical_bytes=exact, rx_bytes=sum(r["current"]["rx_bytes"] for r in examples.values()))


def main():
    if not __debug__:
        raise SystemExit("Python assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=ARCHIVE)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--cross", type=Path, required=True, help="T9 packages/check.py output")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    cross = args.cross.resolve(strict=True)
    compiler = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    assert not out.is_relative_to(sdk) and not out.is_relative_to(cross)
    entries = verify_stage(sdk)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(sdk / "tools"))
    from tezsdk import project
    assert Path(project.__file__).resolve() == sdk / "tools/tezsdk/project.py"
    golden = project.document(sdk / "docs/tezx/n10-sdk-fixtures-v1.json")
    assert golden["profile"] == project.PROFILE and len(golden["examples"]) == 3
    out.mkdir(parents=True)
    os.environ.update(TEZZ_SDK_ROOT=str(out), TEZZ_SDK_DIR=str(out),
                      TEZZ_PACKAGE_CACHE=str(out / "cache"), TEZZ_BUILD_CACHE="0")
    report = dict(passed=False, manifest_sha256=MANIFEST, archived_files=len(entries),
                  archived_compiler=entries["bin/tezzc.exe"], compiler=digest(compiler), examples={})
    original = shutil.copyfile(sdk / "bin/tezzc.exe", out / "archived.exe")
    try:
        assert digest(original) == report["archived_compiler"]
        for app, (_, match) in golden["examples"].items():
            src = cross / "first" / app
            expected = sources(src, app, entries)
            before = build(project, src, out / "n10" / app, expected, original)
            after = build(project, src, out / "current" / app, expected, compiler)
            assert before[0]["sha256"] == match, (app, "archived compiler mismatch")
            assert after[0]["sha256"] == digest(cross / "packages" / (app + ".tezx")), app
            row = report["examples"][app] = compare(before, after)
            row["sources"] = expected
            print("PASS", app, len(row["removed"]), "imported functions account for",
                  row["code_bytes_saved"], "RX bytes")
        report["duplication"] = duplication(cross, report["examples"])
        print("SDK code comparison", report["duplication"])
        assert digest(compiler) == report["compiler"] and verify_stage(sdk) == entries
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
