"""Check the SDK inventory separately from the runtime and guest execution gates."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import subprocess

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / "TEZZ/lib"
HARDWARE = "hardware module requires its matching --target profile and --freestanding"
RESTRICTED = {
    "hardware": HARDWARE, "arduino.uno": HARDWARE, "raspi.pi3": HARDWARE,
    **{name: f"module '{name}' is unavailable: its legacy API is not implemented"
       for name in ("arduino", "raspi", "kernel")},
}

# Compile reachable calls. Editing an expectation requires reviewing the adapter.
CALLS = {
    "core": ("result_value(core.numbers.isqrt(9))", ""),
    "str": ('str.str_cmp("a","b")', ""),
    "math": ("math.atan2(1.0,2.0) as int", ""),
    "str.dup": ('str.str_dup("a") != 0', "malloc"),
    "regex": ('regex.regex_compile("foo") != 0', "malloc"),
    "vec": ("vec.vec_new(8) != 0", "malloc"),
    "arena": ("arena.arena_new(64) != 0", "malloc"),
    "io": ('io.file_open("file","r") != 0', "fopen"),
    "tezzdb": ('tezzdb.db_open("data") != 0', "free"),
    "time": ("time.now()", "time_now"),
    "tls": ("tls.last_error()", "tls_last_error"),
    "otp": ("otp.random_u32(0)", "external function imports ('tn_security_otp_random_u32')"),
    "json": ('json.json_parse("true") != 0', "external function imports ('tn_decimal_f64')"),
}


def checksum(content):
    value = 5381
    for b in content.replace(b"\r\n", b"\n"):
        value = (33 * value + b) & 0x7fffffff
    return f"{value:08X}"


def check_index():
    index = (LIB / "core.tn").read_bytes()
    rows = index.decode().splitlines()
    expected = [f"// package-file core/{p.name} {checksum(p.read_bytes())}"
                for p in sorted((LIB / "core").glob("*.tn"))]
    assert expected and [x for x in rows if x.startswith("// package-file")] == expected
    assert [x for x in rows if x.startswith("import")] == [
        f'import "core.{p.stem}"' for p in sorted((LIB / "core").glob("*.tn"))]
    header, payload = (ROOT / "tezz.lock").read_bytes().split(b"\n", 1)
    assert f"payload={checksum(payload)}".encode() in header
    assert f"lines={len(payload.splitlines())} ".encode() in header
    core = [r for r in payload.decode().splitlines() if r.startswith("core@")]
    assert len(core) == 1 and core[0].startswith(f"core@0.1.0 {checksum(index)} ")
    assert "dep.core = 0.1.0" in (ROOT / "tezz.mod").read_text().splitlines()


def main():
    if not __debug__:
        raise SystemExit("Remove -O to enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    check_index()
    exe = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT))
    version = json.loads((ROOT / "version.json").read_text())["version"]
    manifest = f"name = inventory\nversion = 0.1.0\nmodule_root = lib\nsdk_version = {version}\n"

    def check(item):
        category, name = item
        work = out / category / name
        (work / "lib").mkdir(parents=True)
        (work / "tezz.mod").write_text(manifest)
        module, expression, needed = name, "42", RESTRICTED.get(name, "")
        if category == "calls":
            module = name.split(".")[0]
            expression, needed = CALLS[name]
        text = f'import "{module}"\nfn main() -> int:\n  unsafe:\n    ret {expression}\n'
        (work / "main.tn").write_text(text, encoding="utf-8")
        result = subprocess.run([exe, "buildexe", "main.tn", "probe.tezx", "--target",
                                 "tezzos-x86_64", "--verify", "--repro"],
                                cwd=work, env=env, capture_output=True, timeout=90)
        log = (result.stdout + result.stderr).decode("utf-8", "replace")
        (work / "build.log").write_text(log, encoding="utf-8")
        image = work / "probe.tezx"
        if not needed:
            ok = result.returncode == 0 and image.is_file() and image.stat().st_size
        else:
            marker = needed if " " in needed else f"cannot resolve '{needed}'"
            ok = result.returncode == 1 and marker in log and not image.exists()
        if not ok:
            print("FAIL", category, name, log[:230], flush=True)
        return category, name, (needed or "built") if ok else "failed"

    jobs = [("imports", ".".join(path.relative_to(LIB).with_suffix("").parts))
            for path in sorted(LIB.rglob("*.tn"))] + [("calls", name) for name in CALLS]
    report = dict(compiler=sha256(exe.read_bytes()).hexdigest(), imports={}, calls={})
    failures = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        for category, name, result in pool.map(check, jobs):
            report[category][name] = result
            failures += result == "failed"
    assert len(report["imports"]) + len(report["calls"]) == len(jobs)
    report.update(passed=not failures)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(report['imports'])} SDK imports, {len(CALLS)} calls, {failures} failures")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
