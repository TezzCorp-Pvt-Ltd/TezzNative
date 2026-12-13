"""Verify library manifests, recursive archives, and isolated local installs."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT.parent / "tools"))
import library_package as package
import tezz_lib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build/verification/library-packaging")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    compiler = args.compiler.resolve()
    sources = package.verified_library_sources(ROOT.parent)
    oversized = {}
    for library in (ROOT / "lib", ROOT.parent / "TEZZC/lib"):
        for source in sorted(library.rglob("*")):
            if source.is_file() and source.suffix in {".tn", ".c", ".cu", ".cuh", ".h"}:
                count = len(source.read_text(encoding="utf-8").splitlines())
                if count > 1000:
                    oversized[source.relative_to(ROOT.parent).as_posix()] = count
    assert "nn/core.tn" in sources and "tensor/state.tn" in sources
    assert "tztensor.tn" in sources, "SDK libraries must be distributed"
    checks = []
    with tempfile.TemporaryDirectory(prefix="library-package-", dir=out) as temporary:
        work = Path(temporary)
        library = work / "TEZZ/lib"
        library.mkdir(parents=True)
        (work / "tezz.mod").write_text("dep.sample = 1.0.0\n", encoding="utf-8")
        sample = library / "sample.tn"
        sample.write_bytes(b"// sample\r\n")
        metadata = package.package_metadata(work, library)
        for filename, content in metadata.items():
            (work / filename).write_bytes(content.encode("utf-8"))
        sample.write_bytes(b"// sample\n")
        package.verified_library_sources(work)
        for path in (sample, work / "tezz.lock", work / "registry.tnx"):
            original = path.read_bytes()
            path.write_bytes(original + b"// modified\n")
            try:
                package.verified_library_sources(work)
            except ValueError as error:
                assert "--metadata-only" in str(error), error
            else:
                raise AssertionError(f"release accepted stale metadata for {path}")
            path.write_bytes(original)
        checks.append("release rejects drift in facades, lockfile and registry across line endings")
        archive = work / "libraries.zip"
        with zipfile.ZipFile(archive, "w") as writer:
            for name, source in sources.items():
                writer.write(source, "lib/" + name)
        with zipfile.ZipFile(archive) as reader:
            assert len(reader.namelist()) == len(sources)
            for name, source in sources.items():
                assert reader.read("lib/" + name) == source.read_bytes()
        checks.append("recursive archive contains every library source")
        project = work / "project"
        project.mkdir()
        for name in ("io", "nn", "tensor", "tensor_bridge", "net", "hardware", "arduino", "raspi", "runtime",
                     "vec", "arena", "json", "time"):
            assert tezz_lib.add_library(name, project)
        checks.append("local installation includes complete import closures")
        assert (project / "lib/vector.tn").is_file()
        assert (project / "lib/tzoptim.tn").is_file()
        assert tezz_lib.add_library("tzcss", project)
        assert tezz_lib.package_versions(project / "tezz.mod")["tzcss"] == "1.0.0"
        assert "tzcss@1.0.0 " in (project / "tezz.lock").read_text(encoding="utf-8")
        checks.append("relative imports and first-party package versions survive installation")
        (project / "lib/nn/core.tn").unlink()
        assert tezz_lib.add_library("nn", project, overwrite=False)
        assert (project / "lib/nn/core.tn").is_file()
        checks.append("sync repairs missing components with matching source checksums")
        env = dict(os.environ)
        env["TEZZ_SDK_ROOT"] = str(project)
        env["TEZZ_SDK_DIR"] = str(project)
        # A relative entry can reach lib/vector.tn via both an absolute
        # manifest root and a source-relative import, in either order.
        other = project / "other/lib/vector.tn"
        other.parent.mkdir(parents=True)
        other.write_text("fn distinct() -> int:\n  ret 1\n", encoding="utf-8")
        entry = project / "mixed_paths.tn"
        for relative in ("./lib/vector.tn", "./other/lib/vector.tn"):
            imports = ['import "vector"', f'import "{relative}"']
            for order in (imports, imports[::-1]):
                entry.write_text("\n".join(order) + "\nfn main() -> int:\n  ret 0\n", encoding="utf-8")
                result = subprocess.run([str(compiler), "check", entry.name], cwd=project,
                                        env=env, capture_output=True, text=True, timeout=60)
                if relative == "./lib/vector.tn":
                    assert result.returncode == 0, result.stdout + result.stderr
                else:
                    assert result.returncode != 0 and "ambiguous module name 'vector'" in result.stderr, result.stderr
        checks.append("relative and named imports share a source but reject distinct modules in either order")
        for module, target in (("hardware", "pc-x86_64"), ("arduino.uno", "arduino-uno"), ("raspi.pi3", "raspi3b")):
            source = project / "hardware_import.tn"
            source.write_text(f'import "{module}"\nfn main() -> int:\n  ret 0\n', encoding="utf-8")
            result = subprocess.run([str(compiler), "check", str(source), "--target", target, "--freestanding"],
                                    cwd=project, env=env, capture_output=True, text=True, timeout=60)
            assert result.returncode == 0, result.stdout + result.stderr
            checks.append("isolated hardware module installation: " + module)
        def exercise(case):
            # Preserve the fixture's source-relative imports as well as package names.
            source = project / case
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes((ROOT / case).read_bytes())
            executable = project / ("fixture.exe" if os.name == "nt" else "fixture")
            for command in ([compiler, "run", source, "--bc"],
                            [compiler, "buildexe", source, executable, "--verify"],
                            [executable]):
                result = subprocess.run([str(arg) for arg in command], cwd=project,
                                        env=env, capture_output=True, text=True, timeout=60)
                assert result.returncode == 0, (case, command, result.returncode, result.stdout, result.stderr)
            checks.append("isolated VM/native execution: " + case)

        for case in ("tests/conformance/native/io_stream_api.tn",
                     "tests/regression/conversions/library_numbers.tn",
                     "tests/conformance/native/net_http_url.tn",
                     "tests/regression/nn/cross_entropy_extreme.tn",
                     "tests/regression/tensor/gradient_finite_difference.tn",
                     "tests/regression/tensor_bridge/roundtrip.tn",
                     "tests/regression/sdk_ai/nn_model_inference.tn",
                     "tests/regression/io/copy_errors.tn",
                     "tests/regression/json/limits.tn",
                     "tests/regression/runtime/time_exit.tn"):
            exercise(case)
        if sys.platform.startswith("linux") and Path("/dev/full").is_char_device():
            exercise("tests/regression/package/support/device_full.tn")

        for owner, field in (("Module", "kind"), ("Parameter", "references"), ("InferencePlan", "rank")):
            source = project / "private.tn"
            source.write_text(f'import "nn.model"\nfn inspect(m:*{owner}) -> int:\n    ret m.{field}\n'
                              'fn main() -> int:\n    ret 0\n', encoding="utf-8")
            result = subprocess.run([str(compiler), "check", str(source)], cwd=project, env=env,
                                    capture_output=True, text=True, timeout=60)
            diagnostic = f"cannot access private field '{field}' of struct '{owner}' outside its module"
            assert result.returncode == 1 and diagnostic in result.stderr, result.stderr
            checks.append(f"isolated nn.model blocks access to {owner}.{field}")

        # Inject faults only in disposable installed sources. Keep the release
        # archive and the application's public allocator and IO APIs unchanged.
        def inject(name, original, replacement, suffix=""):
            path = project / "lib" / name
            code = path.read_text(encoding="utf-8")
            assert original in code, (name, original)
            path.write_text(code.replace(original, replacement) + suffix, encoding="utf-8")

        for module in ("vec", "vector"):
            inject(module + ".tn", "malloc(", "_test_alloc(", """
let _fail_next:int = 0
fn fail_once():
    _fail_next = 1

fn _test_alloc(n:int) -> *char:
    if _fail_next != 0:
        _fail_next = 0
        ret 0 as *char
    unsafe:
        ret malloc(n)
""")
        inject("io/filesystem.tn", "if rename(src, dst) == 0:", "if false:")
        inject("io/streams.tn", "fwrite((*sw).buf, 1, (*sw).buf_len, (*sw).h)",
               "fwrite((*sw).buf, 1, (*sw).buf_len - 1, (*sw).h)")
        exercise("tests/regression/package/support/failures.tn")

        changed = project / "lib/nn/core.tn"
        changed.write_text("// locally modified\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            assert not tezz_lib.add_library("nn", project, overwrite=False)
        assert changed.read_text(encoding="utf-8") == "// locally modified\n"
        checks.append("sync rejects modified components without overwriting them")
        for invalid in ("../escape", "x/y", "", "..", "C:\\escape"):
            with contextlib.redirect_stdout(io.StringIO()):
                assert not tezz_lib.add_library(invalid, project)
        checks.append("installation rejects path traversal names")
        bad = project / "lib/unsafe.tn"
        bad.write_text("// package-file unsafe/../../escape.tn 00000000\n", encoding="utf-8")
        try:
            package.read_components(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("component traversal accepted")
        checks.append("component manifests reject traversal")
    size_status = "fail" if oversized else "pass"
    result = {"status": size_status, "library_sources": len(sources),
              "installation": {"status": "pass", "checks_passed": len(checks)},
              "source_size": {"status": size_status, "limit": 1000},
              "checks": checks, "over_1000_lines": oversized}
    (out / "results.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if oversized:
        raise SystemExit("Library sources over 1,000 lines: " + ", ".join(oversized))


if __name__ == "__main__":
    main()
