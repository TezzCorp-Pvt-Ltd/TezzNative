"""Build, test and rehearse installation with the staged private TEZX SDK."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.dont_write_bytecode = True
if not (TOOLS / "tezsdk").is_dir():
    raise SystemExit("Run the copy in a staged SDK. See TEZZ/tests/developer_t10/sdk/README.md")
sys.path.insert(0, str(TOOLS))
from tezsdk import guest, image, package, project
from tezx_examples import N9_EXAMPLES
import tezx_cache
from tezx_packages import trusted_policy
import tezx_static
from tezx_trace import diagnose

EXT = ".exe" if os.name == "nt" else ""
CC = ROOT / "bin" / ("tezzc" + EXT)
VM = ROOT / "bin/sdk.iso"
SDK = project.SDK
DESKTOP = dict(zip(("app", "service", "textfind"), N9_EXAMPLES))
TEMPLATES = (*DESKTOP, "worker", "library", "fault")
OPTIONS = ("--ir-opt=all", "--tezx-opt=all")
TARGET = project.PROFILE["target"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def execute(root, *args):
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT),
               TEZZ_SDK_DIR=str(ROOT), TEZZ_PACKAGE_CACHE=str(root / "out/.tezz"))
    result = subprocess.run([CC, *args], cwd=root, capture_output=True, env=env, timeout=90)
    require(result.returncode == 0, (result.stdout + result.stderr).decode(errors="replace").strip())
    return result.stdout


def verify_sdk(expected):
    data = project.read(ROOT / "SHA256SUMS")
    require(digest(data) == expected, "SDK manifest differs from the release digest")
    names = set()
    for row in data.decode("utf-8").splitlines():
        pin, name = row.split("  ", 1)
        path = ROOT / name
        require(path.resolve().is_relative_to(ROOT) and name not in names, "invalid SDK inventory")
        require(digest(project.read(path, 256 << 20)) == pin, "modified SDK file " + name)
        names.add(name)
    require(names == {f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*")
                      if f.is_file() and f != ROOT / "SHA256SUMS"}, "unexpected SDK inventory")
    return dict(verified=len(names), manifest=expected)


def pins(kind):
    modules = SDK / ("library/lib" if kind == "library" else "os")
    bindings = {p.relative_to(modules).as_posix(): digest(project.read(p).replace(b"\r\n", b"\n"))
                for p in sorted(modules.rglob("*.tn"))}
    return dict(schema=1, template=kind, profile=project.PROFILE, bindings=bindings,
                compiler=digest(CC.read_bytes()))


def create(root, kind):
    require(not root.exists() and not root.is_symlink(), "choose a new project directory")
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root.parent) as tmp:
        fresh = Path(tmp) / "project"
        if kind == "library":
            shutil.copytree(SDK / "library", fresh)
        else:
            if kind in DESKTOP:
                identity, name, role, rights = DESKTOP[kind]
                spec = project.new(fresh, "console", identity)
                spec["manifest"].update(name=name, app_version="1.0.0", role=role, rights=rights)
                spec["expect"] = dict(exit=0, stdout="")
                app = ROOT / "apps" / identity.split(".")[1]
                shutil.copyfile(app / "native/main.tn", fresh / "main.tn")
                if kind == "app":
                    shutil.copyfile(app / "calculator.tn", fresh / "calculator.tn")
            else:
                spec = project.new(fresh, "console", "local." + kind)
                spec["manifest"]["name"] = kind.title()
                shutil.copyfile(SDK / "examples" / (kind + ".tn"), fresh / "main.tn")
            if kind in ("worker", "textfind"):
                shutil.copyfile(ROOT / "apps/textfind/matcher.tn", fresh / "matcher.tn")
            (fresh / project.PROJECT).write_bytes(encoded(spec))
        (fresh / "sdk.lock").write_bytes(encoded(pins(kind)))
        fresh.rename(root)
    return dict(template=kind, target=TARGET)


def load(root):
    project.regular(root, directory=True)
    lock = project.document(root / "sdk.lock")
    kind = lock.get("template")
    require(kind in TEMPLATES and encoded(lock) == encoded(pins(kind)),
            "SDK lock mismatch. Compare compiler, target and bindings before migrating.")
    if kind == "library":
        project.regular(root / "main.tn")
        return kind, None
    spec = project.load(root, "0.1.39", 100)
    require(set(lock["bindings"]) == {f.name for f in (root / "os").iterdir()},
            "missing pinned binding")
    return kind, spec


def sources(root):
    for path in sorted(root.glob("*.tn")):
        require(re.fullmatch("[A-Za-z_][A-Za-z_0-9]*[.]tn", path.name), "invalid source filename")
        project.regular(path)
        yield path


def output(root, name, data, magic):
    dst = root / "out" / name
    if dst.exists() or dst.is_symlink():
        require(project.read(dst).startswith(magic), "unexpected file in output " + name)
    project.publish(dst, data)


def compile_pair(work, optimize):
    flags = OPTIONS if optimize else ()
    execute(work, "buildexe", "main.tn", "app.tezx", "--target", TARGET, "--verify",
            "--repro", "--tezdbg", "app.tezdbg", *flags)
    return project.read(work / "app.tezx"), project.read(work / "app.tezdbg")


def build(root, kind, spec, optimize, clean):
    out = root / "out"
    out.mkdir(exist_ok=True)
    project.regular(out, directory=True)
    if kind == "library":
        require(not optimize, "the static library template uses scalar link mode")
        data = tezx_static.pack(CC, root / "library.json", root / "lib")
        output(root, "library.json", data, b'{"bindings":')
        linked = tezx_static.link(CC, out / "library.json", digest(data), root / "main.tn")
        output(root, "app.tezx", linked, b"TEZX")
        return linked, dict(archive=digest(data), image=digest(linked), size=len(linked))

    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        for path in sources(root):
            (work / path.name).write_bytes(project.read(path, 8 << 20).replace(b"\r\n", b"\n"))
        shutil.copytree(SDK / "os", work / "os")
        (work / "sdk.lock").write_bytes(encoded(pins(kind)))
        (work / project.PROJECT).write_bytes(encoded(spec))
        def produce():
            with TemporaryDirectory() as scratch:
                isolated = Path(scratch) / "src"
                shutil.copytree(work, isolated)
                # Run the compiler checks once per exact SDK, policy and source snapshot.
                for path in sources(isolated):
                    for dep in execute(isolated, "imports", path.name).decode().splitlines():
                        require(re.fullmatch(r"\./(?:os/)?[A-Za-z_][A-Za-z_0-9]*", dep)
                                and (isolated / (dep + ".tn")).is_file(), "unresolved local import " + dep)
                profiles = "threads,async"
                if kind in DESKTOP:
                    profiles += ",package,notifications" if kind == "service" else ",package,window"
                manifest = spec["manifest"]
                execute(isolated, "check", "main.tn", "--target", TARGET, "--services", "1.1",
                        "--providers", profiles, "--rights", ",".join(manifest["rights"]) or "none",
                        "--role", manifest["role"])
                return compile_pair(isolated, optimize)

        binary, symbols, hit = tezx_cache.build(None if clean else out / "cache", produce,
            project=work, compiler=CC, sdk=SDK, tools=(TOOLS / "tezx_dev.py", TOOLS / "tezsdk"),
            target=TARGET, flags=("--verify", "--repro", "--tezdbg", *(OPTIONS if optimize else ())))
        info = image.inspect_image(binary)
        debug = work / "app.tezdbg"
        debug.write_bytes(symbols)
        ranges = project.source_map(info, debug)
        require(ranges, "source map is empty")
        output(root, "app.tezdbg", symbols, b'{"format":"tezdbg"')
        output(root, "app.tezx", binary, b"TEZX")
        return binary, dict(image=info["sha256"], size=len(binary), build_id=info["build_id"],
                            symbols=digest(symbols), ranges=len(ranges), hit=hit, optimized=optimize)


def test(root, kind, data, optimize):
    result = guest.run(data, VM)
    if kind == "fault":
        require(result["reason"] == "fault", "expected the deliberate arithmetic fault")
        report = diagnose(root / "out/app.tezx", result)
        require(report["stack"] and report["stack"][0]["line"] == 3, "unexpected fault location")
        return dict(fault=report)
    # A console VM has no desktop grant. Check refusal on the original image
    # before running isolated logic with its own test entry or test providers.
    expected = 1 if kind in DESKTOP else 42
    require((result["reason"], result["value"], result["stdout_hex"]) == ("exit", expected, ""),
            f"unexpected {kind} guest result {result['reason']} {result['value']}")
    if kind not in DESKTOP:
        return dict(guest_exit=42)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(SDK / "os", work / "os")
        if kind == "service":
            shutil.copyfile(root / "main.tn", work / "main.tn")
            for name in ("service", "gui"):
                shutil.copyfile(SDK / f"examples/{name}.tn", work / f"os/{name}.tn")
            scenario = "simulated readiness, notification retry and sleep"
        else:
            module = "calculator" if kind == "app" else "matcher"
            shutil.copyfile(root / (module + ".tn"), work / (module + ".tn"))
            example = "arithmetic" if kind == "app" else "worker"
            shutil.copyfile(SDK / f"examples/{example}.tn", work / "main.tn")
            scenario = "6*7" if kind == "app" else "worker substring search"
        probe = guest.run(compile_pair(work, optimize)[0], VM)
        require((probe["reason"], probe["value"], probe["stdout_hex"]) == ("exit", 42, ""),
                f"test failed for {scenario}, {probe['reason']} {probe['value']}")
        return dict(console_refusal=1, test=scenario, guest_exit=42)


def install(file, identity, public):
    """Rehearse a single package on a fresh RAM store with the developer's explicit pin."""
    require(identity in {a[0] for a in N9_EXAMPLES}, "no private example grant")
    index = next(i for i, app in enumerate(N9_EXAMPLES) if app[0] == identity)
    _, _, role, rights = N9_EXAMPLES[index]
    grant = dict(id=identity, public="owner.public", min_version="1.0.0",
                 uid=1000, role=role, rights=rights, url="", window=role == "app")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        policy = work / "policy.json"
        policy.write_bytes(encoded(dict(publishers=[grant], revoked=[])))
        key = work / grant["public"]
        key.write_bytes(project.read(public, 256))
        data = project.read(file, 262144)
        with trusted_policy(policy) as check:
            decision = check(data, identity=identity, uid=1000, os_version="0.1.39", os_build=100)
        require(decision.version == "1.0.0", "installation fixture requires 1.0.0")
        (work / "authority.bin").write_bytes(bytes([index]) + package.preview_public(key))
        (work / "candidate.tez").write_bytes(data)
        subprocess.run([ROOT / "bin" / ("tezzstore" + EXT)], cwd=work, check=True,
                       timeout=45, capture_output=True)
        return dict(id=identity, package=decision.package_sha256, store="RAM TEZZFS",
                    installed=True, remounted=True, removed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("verify-sdk").add_argument("sha256")
    cmd = sub.add_parser("install")
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--id", required=True)
    cmd.add_argument("--public", type=Path, required=True)
    for command in ("new", "fmt", "build", "test", "package"):
        cmd = sub.add_parser(command)
        if command == "new":
            cmd.add_argument("template", choices=TEMPLATES)
        elif command == "fmt":
            cmd.add_argument("--check", action="store_true")
        else:
            cmd.add_argument("--optimized", action="store_true")
            cmd.add_argument("--clean", action="store_true")
        cmd.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "verify-sdk":
        return verify_sdk(args.sha256)
    if args.action == "install":
        return install(args.file, args.id, args.public)
    root = args.directory.absolute()
    if args.action == "new":
        return create(root, args.template)
    kind, spec = load(root)
    if args.action == "fmt":
        names = []
        for path in sources(root):
            execute(root, "fmt", path.name, "--indent-size", "2", "--with-imports",
                    *(["--check"] if args.check else []))
            names.append(path.name)
        return dict(files=names, check=args.check)
    data, report = build(root, kind, spec, args.optimized, args.clean)
    if args.action == "test":
        report.update(test(root, kind, data, args.optimized))
    if args.action == "package":
        require(kind not in ("library", "fault"), "this template is not an installable app")
        payload = package.pack(data, spec["manifest"], project.resources(root, spec))
        output(root, "app.unsigned.tez", payload, b"TEZ2")
        report.update(draft=digest(payload), draft_bytes=len(payload))
    return report


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2, sort_keys=True))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit("tezx-dev: " + str(error))
