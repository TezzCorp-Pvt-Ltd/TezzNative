"""T9 three-reader and guarded-stack qualification. No fixture code is executed."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OS = HERE.parents[3] / "TEZZ-OS"
KERNEL = OS / "kernel"
DOC = OS / "docs/tezx"
sys.path[:0] = [str(OS / "tools"), str(OS / "scratch")]
from tezsdk import image
from test_tezx_n1 import cases, changed, literal

PAGE = 4096
FILE = 8 << 20
SPAN = 16 << 20
FIXTURES = "e74fa1442b5a883b9c0c31d7e8b861d0c9058000e2badc8e25a3884fa498e4ca"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def section(name, start, end="\n}", through=None):
    """Copy a contiguous kernel fragment, rejecting moved or ambiguous anchors."""
    source = (KERNEL / name).read_text(encoding="utf-8")
    assert source.count(start) == 1, (name, start)
    first = source.index(start)
    if through:
        assert source.count(through) == 1, (name, through)
    last = source.index(end, source.index(through, first) if through else first) + len(end)
    line = source.count("\n", 0, first) + 1
    return f'#line {line} "{name}"\n' + source[first:last] + "\n"


def build_loader(cc, out):
    # Isolate the page-table builder from privileged CPU operations. Compile
    # the actual allocation arithmetic, task and context types and entry paths.
    layout = [
        section("tasks.c", "enum { PAGE=", "static Task jobs[SLOTS];"),
        section("tezx_task.h", "#define TZX_ADDR", '"native guard and stack");'),
        section("tezx_threads.h", "enum { N5_TIMEOUT=", "};"),
    ]
    mapping = [
        section("tasks.c", "static void wipe("),
        section("tezx_task.h", "static uint64_t *native_leaves(", through="static uint64_t native_phys("),
        section("tezx_task.h", "static void native_u32(", through="static Task *native_start("),
        section("tezx_threads.h", "static int64_t native_create("),
        section("tezx_selftest.h", "static int native_permissions("),
    ]
    for filename, pieces in (("layout.h", layout), ("mapping.h", mapping)):
        (out / filename).write_text("".join(pieces), encoding="utf-8")
    exe = out / ("loader.exe" if os.name == "nt" else "loader")
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", KERNEL, "-I", out, HERE / "loader.c", "-o", exe],
                   cwd=out, timeout=60, check=True)
    return exe


def sdk_cases(base):
    source = (DOC / "n10-sdk-fixtures-v1.json").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(source).hexdigest() == FIXTURES
    spec = json.loads(source)
    assert spec["schema"] == 1 and spec["base_sha256"] == sha256(base).hexdigest()
    assert len(spec["images"]) == 26
    for row in spec["images"]:
        size = row.get("size", len(base))
        assert 0 <= size <= FILE + 1
        blob = base[:size].ljust(size, b"\0")
        for at, patch in row["patches"]:
            value = bytes.fromhex(patch)
            assert 0 <= at < at + len(value) <= size
            blob[at:at+len(value)] = value
        yield row["case"], blob, row["expect"]


def sparse(base, size, span):
    # Leave the first page unmapped. Place the entry on the final RX byte
    # and a zero-fill RW segment after the last file-backed page.
    blob = base.ljust(size, b"\0")
    code = size - PAGE
    bss = (size + PAGE - 1) // PAGE * PAGE
    struct.pack_into("<H", blob, 14, 2)
    struct.pack_into("<QQQ", blob, 32, size, span, size-1)
    struct.pack_into("<QQQQII", blob, 80, PAGE, code, PAGE, code, PAGE, 5)
    struct.pack_into("<QQQQII", blob, 120, 0, 0, bss, span-bss, PAGE, 3)
    blob[-1] = 0xa5
    return blob


def boundaries(base):
    # Adding the record, two stacks and two guards to these spans places
    # the end of the second stack on either side of a leaf-table boundary.
    for pages in (511, 512, 513):
        yield f"task-pages-{pages}", sparse(base, len(base), (pages-35)*PAGE), "OK"
    yield "one-under-both", sparse(base, FILE-1, SPAN-PAGE), "OK"
    yield "exact-both", sparse(base, FILE, SPAN), "OK"
    yield "file-plus-one", sparse(base, FILE+1, SPAN), "TOO_LARGE"
    yield "span-plus-page", sparse(base, FILE, SPAN+PAGE), "SIZE"
    short = sparse(base, len(base), SPAN)
    yield "span-minus-byte", changed(short, (40, 8, SPAN-1)), "SIZE"
    yield "bss-last-byte-unclaimed", changed(short, (144, 8, SPAN-2*PAGE-1)), "OK"
    yield "bss-one-past-end", changed(short, (144, 8, SPAN-2*PAGE+1)), "MEMORY_RANGE"
    yield "entry-first-hole", changed(short, (48, 8, PAGE-1)), "ENTRY"
    yield "entry-rounded-tail", changed(short, (48, 8, len(base))), "ENTRY"


def compare(out, compiler, loader, name, data, expected):
    assert len(data) <= FILE+1
    parsed = image.inspect(data)
    actual = parsed if isinstance(parsed, str) else "OK"
    assert actual == expected, (name, "SDK", actual, expected)
    target = out / "case.tezx"
    target.write_bytes(data)
    result = subprocess.run([compiler, "inspect-tezx", target, "--json"], cwd=out,
                            capture_output=True, timeout=15)
    assert result.returncode == int(expected != "OK"), (name, result.returncode, result.stderr)
    assert json.loads(result.stdout) == parsed, (name, "compiler", result.stdout, parsed)
    plan = subprocess.run([loader, target], cwd=out, capture_output=True, timeout=15)
    assert plan.returncode == 0, (name, "loader", plan.returncode, plan.stderr)
    lines = plan.stdout.decode("ascii").splitlines()
    if expected == "OK":
        segments = parsed["segments"]
        oracle = [f"OK {len(segments)} {parsed['image_bytes']} {parsed['entry_rva']}"]
        oracle.extend(f"{f} {n} {r} {m} {p}" for f, n, r, m, _, p in segments)
    else:
        oracle = [expected]
    assert lines == oracle, (name, "kernel plan", lines, oracle)
    assert digest(target) == sha256(data).hexdigest()
    target.unlink()
    return dict(result=actual, file_bytes=len(data), sha256=sha256(data).hexdigest(),
                span=parsed["image_bytes"] if actual == "OK" else None)


def examples(paths):
    for index, path in enumerate(paths):
        name = path.stem if path.stem in ("local.calculator", "local.reminder", "local.textfind") else f"example-{index+1}"
        with path.open("rb") as source:
            yield name, source.read(FILE+1), "OK"


def main():
    if not __debug__:
        raise SystemExit("Python assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cc", default="clang")
    parser.add_argument("--image", action="append", type=Path, default=[],
                        help="additional known-good raw TEZX fixture, repeatable")
    args = parser.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    report = dict(passed=False, compiler=digest(compiler), fixtures=FIXTURES,
                  sdk=digest(Path(image.__file__)), kernel={}, cases={})
    try:
        assert (image.SPEC["max_file_bytes"], image.SPEC["max_image_bytes"],
                image.SPEC["page_bytes"]) == (FILE, SPAN, PAGE)
        sources = ("tasks.c", "worker.h", "d3_types.h", "task_context.h", "tezx_image.h",
                   "tezx_task.h", "tezx_threads.h", "tezx_selftest.h")
        report["kernel"] = {p: digest(KERNEL / p) for p in sources}
        loader = build_loader(args.cc, out)
        report["loader_fixture"] = digest(HERE / "loader.c")
        base = literal()
        for group, inputs in (("sdk", sdk_cases(base)), ("n1", cases(base)),
                              ("boundaries", boundaries(base)), ("examples", examples(args.image))):
            rows = report["cases"][group] = {}
            for name, data, expected in inputs:
                assert name not in rows
                rows[name] = compare(out, compiler, loader, name, bytes(data), expected)
            print("PASS", group, len(rows), flush=True)
        assert len(report["cases"]["n1"]) == 59
        results = {r["result"] for r in report["cases"]["sdk"].values()}
        assert results == {"OK", *image.SPEC["errors"]}
        assert report["compiler"] == digest(compiler)
        assert report["kernel"] == {p: digest(KERNEL / p) for p in sources}
        successes = sum(r["result"] == "OK" for rows in report["cases"].values() for r in rows.values())
        report.update(passed=True, mapped=successes, stacks_per_mapping=2,
                      stack_bytes=65536, guard_bytes=PAGE)
        print("PASS", successes, "hosted mappings with two guarded stacks each")
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
