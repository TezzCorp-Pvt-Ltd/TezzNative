"""Link a generated CPython extension to a separate DLL/DSO and test relocation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import time
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "TEZZ/tests/conformance/python_bridge/support/external.tn"
NAME = "tezz_external_fixture"


def build_provider(folder):
    if os.name == "nt":
        from setuptools._distutils.ccompiler import new_compiler
        cc = new_compiler()
        runtime = folder / (NAME + ".dll")
        objects = cc.compile([str(FIXTURE.with_suffix(".c"))], output_dir=str(folder))
        cc.link_shared_object(objects, str(runtime),
                              extra_postargs=["/IMPLIB:" + str(folder / (NAME + ".lib"))])
    else:
        runtime = folder / ("lib" + NAME + ".so.1")
        subprocess.run(["cc", "-std=c11", "-O2", "-fPIC", "-shared", "-Wl,-soname," + runtime.name,
                        FIXTURE.with_suffix(".c"), "-o", runtime], check=True, timeout=60)
        (folder / ("lib" + NAME + ".so")).symlink_to(runtime.name)
    return runtime


def run(compiler, out, abi3, keep_wheel):
    out.mkdir(parents=True, exist_ok=True)
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check", "--no-cache-dir"]
    with TemporaryDirectory(dir=out, prefix="wheel test ") as scratch:
        root = Path(scratch)
        dist = root / "dist"
        target = root / "relocated site"
        with TemporaryDirectory(dir=root, prefix="provider ") as work:
            provider = Path(work)
            src = provider / "extension"
            subprocess.run([compiler, "pyext", FIXTURE, src, "--emit-native", "--freestanding",
                            "--module", "tn_external"], cwd=provider, check=True, timeout=60)
            runtime = build_provider(provider)
            env = dict(os.environ, TEZZ_PY_ABI3="1" if abi3 else "0",
                       TEZZ_NATIVE_LIBRARY_DIRS=str(provider),
                       TEZZ_NATIVE_LIBRARIES=NAME, TEZZ_NATIVE_OBJECTS="",
                       TEZZ_NATIVE_RUNTIME_FILES=str(runtime))
            for value, reason in ((str(runtime) + ".missing", "invalid native runtime file"),
                                  (os.pathsep.join([str(runtime)] * 2), "duplicate native runtime file")):
                probe = subprocess.run([sys.executable, "setup.py", "--name"], cwd=src,
                                       env=dict(env, TEZZ_NATIVE_RUNTIME_FILES=value),
                                       capture_output=True, text=True, timeout=30)
                if probe.returncode == 0 or reason not in probe.stderr:
                    raise RuntimeError((reason, probe.stdout, probe.stderr))
            subprocess.run([*pip, "wheel", "--no-index", "--no-build-isolation", "--no-deps",
                            "--wheel-dir", dist, "."], cwd=src, env=env, check=True, timeout=180)
            wheel, = dist.glob("tn_external-*.whl")
            assert ("-cp311-abi3-" in wheel.name) == abi3, wheel.name
            with ZipFile(wheel) as archive:
                if abi3:
                    suffix = ".pyd" if os.name == "nt" else ".abi3.so"
                    assert "tn_external" + suffix in archive.namelist(), archive.namelist()
                assert archive.read(runtime.name) == runtime.read_bytes()
                assert archive.namelist().count(runtime.name) == 1
                assert all(not n.endswith((".obj", ".lib", ".o", ".a")) for n in archive.namelist())
        # Install only after the original shared library and every object file are gone.
        assert not provider.exists()
        subprocess.run([*pip, "install", "--no-index", "--no-deps", "--target", target, wheel],
                       cwd=root, check=True, timeout=90)
        child = [sys.executable, "-I", "-X", "dev", Path(__file__).resolve(), "--child", target]
        clean = os.environ.copy()
        for key in list(clean):
            if key.startswith("TEZZ_") or key in ("LD_LIBRARY_PATH", "PYTHONPATH", "PYTHONHOME"):
                clean.pop(key)
        dependency = target / runtime.name
        missing = target / (runtime.name + ".absent")
        dependency.rename(missing)
        probe = subprocess.run(child, cwd=root, env=clean, capture_output=True, text=True, timeout=30)
        if not probe.returncode or "ImportError" not in probe.stderr:
            raise RuntimeError(("provider absence was not detected", probe.stdout, probe.stderr))
        missing.rename(dependency)
        for _ in range(3):
            subprocess.run(child, cwd=root, env=clean, check=True, timeout=60)
        result = {"wheel": wheel.name, "platform": sysconfig.get_platform(),
                  "provider": runtime.name, "processes": 3, "buffer_iterations": 3000,
                  "provider_sha256": hashlib.sha256(dependency.read_bytes()).hexdigest()}
        if keep_wheel:
            shutil.copy2(wheel, out / wheel.name)
        if os.name == "nt":
            # Windows can retain the final image mapping briefly after child exit.
            for image in [dependency, *target.glob("tn_external*.pyd")]:
                for attempt in range(20):
                    try:
                        image.unlink()
                        break
                    except PermissionError:
                        if attempt == 19:
                            raise
                        time.sleep(0.05)
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print("PASS", wheel.name, "relocated provider, missing DLL/DSO and 3000 buffer checks")


def child(target):
    sys.path.insert(0, str(target))
    import tn_external
    assert Path(tn_external.__file__).parent == target
    assert tn_external.scale_external(2.5, -1.25) == -3.125
    assert tn_external.exchange_external(b"", 0, 255) == -1
    for i in range(1000):
        data = bytearray(b"ab")
        byte = i & 255
        assert tn_external.exchange_external(data, 2, byte) == 98
        assert data == bytes((97, byte))
        data.append(0)
        try:
            tn_external.exchange_external(data, 4, byte)
        except ValueError:
            pass
        else:
            raise AssertionError("oversized byte count accepted")
        data.pop()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    if sys.argv[1:2] == ["--child"]:
        child(Path(sys.argv[2]).resolve(strict=True))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--compiler", required=True, type=Path)
        parser.add_argument("--out", required=True, type=Path)
        parser.add_argument("--abi3", action="store_true", help="build with the CPython 3.11 limited API")
        parser.add_argument("--keep-wheel", action="store_true", help="retain the test wheel for another machine")
        args = parser.parse_args()
        run(args.compiler.resolve(strict=True), args.out.resolve(), args.abi3, args.keep_wheel)
