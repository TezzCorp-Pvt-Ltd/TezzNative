"""Audit generated wheels and install them offline in clean Debian userlands."""
import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SUITES = {"bookworm": "3.11", "trixie": "3.13"}
TESTS = {"tn_values": "pyext.py", "tn_external": "external_wheel.py"}


def run(*cmd, cwd=None, env=None, timeout=180):
    subprocess.run(cmd, cwd=cwd, env=env, check=True, timeout=timeout)


def download(base, suite):
    """Use isolated APT lists and status. Never install packages on the host."""
    key = Path("/usr/share/keyrings/debian-archive-keyring.gpg")
    if not key.is_file():
        raise RuntimeError("install debian-archive-keyring first")
    for path in ("cache/archives/partial", "lists/partial"):
        (base / path).mkdir(parents=True, exist_ok=True)
    (base / "status").write_bytes(b"")
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    (base / "sources.list").write_text(
        f"deb [arch={arch} signed-by={key}] https://deb.debian.org/debian {suite} main\n")
    apt = ["apt-get", "-o", f"Dir::Etc::sourcelist={base}/sources.list", "-o", "Dir::Etc::sourceparts=-",
           "-o", f"Dir::State::lists={base}/lists", "-o", f"Dir::State::status={base}/status",
           "-o", f"Dir::Cache={base}/cache", "-o", f"Dir::State::extended_states={base}/extended_states",
           "-o", "Acquire::Languages=none", "-o", "Acquire::Retries=2"]
    run(*apt, "update", cwd=base)
    run(*apt, "--download-only", "--no-install-recommends", "-y", "install",
        "python3", "python3-pip-whl", "ca-certificates", cwd=base, timeout=360)
    return sorted((base / "cache/archives").glob("*.deb"))


def build(compiler, work, arch):
    tag = f"manylinux_2_28_{arch}"
    result = {}
    for module, script in TESTS.items():
        source = work / module
        options = ["--wheel"] if module == "tn_values" else ["--abi3"]
        run(sys.executable, HERE / script, "--compiler", compiler, "--out", source,
            "--keep-wheel", *options, env=dict(os.environ, TEZZ_PY_ABI3="1"))
        wheel, = source.glob("*.whl")
        audit = [sys.executable, "-m", "auditwheel"]
        run(*audit, "show", wheel)
        dist = source / "repaired"
        run(*audit, "repair", "--only-plat", "--plat", tag, "-w", dist, wheel)
        repaired, = dist.glob("*.whl")
        run(*audit, "show", repaired)
        if not repaired.name.endswith(f"-cp311-abi3-{tag}.whl"):
            raise ValueError(f"unexpected wheel tags for {repaired.name}")
        with ZipFile(repaired) as z:
            meta, = [p for p in z.namelist() if p.endswith(".dist-info/WHEEL")]
            tags = BytesParser().parsebytes(z.read(meta)).get_all("Tag")
            if tags != [f"cp311-abi3-{tag}"] or z.testzip() is not None:
                raise ValueError(f"invalid wheel metadata or checksum for {module}")
        result[module] = repaired
    return result


def exercise(work, suite, wheels):
    base = work / suite
    root = base / "root"
    packages = download(base, suite)
    root.mkdir()
    for package in packages:
        run("dpkg-deb", "-x", package, root)
    for name in ("lib", "lib64", "bin", "sbin"):
        if not (root / name).exists() and (root / "usr" / name).is_dir():
            (root / name).symlink_to("usr/" + name)
    # dpkg-deb extracts files without running maintainer scripts. Debian pip
    # initializes its default SSL context even during an offline installation.
    certs = sorted((root / "usr/share/ca-certificates/mozilla").glob("*.crt"))
    if not certs:
        raise RuntimeError("missing distribution certificates")
    bundle = root / "etc/ssl/certs/ca-certificates.crt"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    bundle.write_bytes(b"\n".join(cert.read_bytes() for cert in certs))
    (root / "dev").mkdir(exist_ok=True)
    (root / "dev/null").touch()
    tmp = root / "tmp"
    tmp.mkdir(exist_ok=True)
    scripts = tmp / "tests"
    scripts.mkdir()
    for name, wheel in wheels.items():
        shutil.copyfile(wheel, tmp / wheel.name)
        shutil.copyfile(HERE / TESTS[name], scripts / TESTS[name])

    # The installation receives only the audited wheels and the test programs.
    # A fresh user namespace supplies chroot privileges without host root access.
    env = {"PATH": "/usr/sbin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8"}
    python = ["unshare", "-Urn", "chroot", root, "/usr/bin/python3", "-I", "-X", "dev"]
    identity = json.loads(subprocess.check_output([*python, "-c",
        'import json,sys,os;print(json.dumps([sys.version.split()[0],os.confstr("CS_GNU_LIBC_VERSION")]))'],
        env=env, text=True, timeout=30))
    if not identity[0].startswith(SUITES[suite] + "."):
        raise ValueError(identity)
    run(*python, "-c", """
import glob, runpy, sys
pip, = glob.glob('/usr/share/python-wheels/pip-*.whl')
sys.path.insert(0, pip)
sys.argv = ['pip', 'install', '--disable-pip-version-check', '--no-index', '--no-deps',
            '--no-cache-dir', '--target', '/tmp/site', *sorted(glob.glob('/tmp/*.whl'))]
runpy.run_module('pip', run_name='__main__')
""", env=env)
    provider = tmp / "site/libtezz_external_fixture.so.1"
    missing = provider.with_suffix(".hidden")
    probe = [*python, "/tmp/tests/external_wheel.py", "--child", "/tmp/site"]
    provider.rename(missing)
    try:
        test = subprocess.run(probe, env=env, text=True, capture_output=True, timeout=30)
        if test.returncode == 0 or "ImportError" not in test.stderr or provider.name not in test.stderr:
            raise RuntimeError("missing provider check failed", test.stderr)
    finally:
        missing.rename(provider)
    for script in TESTS.values():
        for _ in range(3):
            run(*python, "/tmp/tests/" + script, "--child", "/tmp/site", env=env, timeout=45)
    print("PASS", suite, *identity, "standalone and bundled provider")
    return {"python": identity[0], "libc": identity[1], "processes": 6,
            "buffer_iterations": 6000, "missing_provider_rejected": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    arch = platform.machine()
    if sys.platform != "linux" or arch not in ("aarch64", "x86_64") or os.geteuid() == 0:
        parser.error("run as an ordinary user on Linux ARM64 or x64")
    compiler = args.compiler.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {"architecture": arch, "wheels": {}, "targets": {}}
    with TemporaryDirectory(prefix="tezz-wheel-") as temp:
        work = Path(temp)
        wheels = build(compiler, work, arch)
        for suite in SUITES:
            report["targets"][suite] = exercise(work, suite, wheels)
        for wheel in wheels.values():
            report["wheels"][wheel.name] = hashlib.sha256(wheel.read_bytes()).hexdigest()
            shutil.copyfile(wheel, out / wheel.name)
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
