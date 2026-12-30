"""Offline project commands for the extracted TezzNative development kit."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[1]
BIN = SDK / "bin"
TOOLS = SDK / "tools"
LOCK = "tezz-dev.lock"
# Complete normalized 19-module inventory from the private r5 VM kit.
# Its thread.tn predates inboxes and is outside the OS reader's normal set.
R5_BINDINGS = "cf2f498503dfde1989058bfca3aac02133d5e1f30d1219000f91afe79a9aa394"
sys.dont_write_bytecode = True


def digest(data):
    return sha256(data).hexdigest()


def metadata(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()


def check_inventory(pin=None):
    # Always compare the exact inventory. A separately supplied pin also
    # detects replacement of the checksum file itself.
    expected = (SDK / "SHA256SUMS").read_bytes()
    if pin is not None and digest(expected) != pin.lower():
        raise ValueError("SDK inventory pin mismatch")
    records = []
    for path in SDK.rglob("*"):
        if path.is_symlink() or (getattr(path.lstat(), "st_file_attributes", 0) & 1024):
            raise ValueError(f"linked file in SDK: {path}")
        if path.is_dir() or path == SDK / "SHA256SUMS":
            continue
        if not path.is_file():
            raise ValueError(f"unexpected SDK entry: {path}")
        records.append((path.relative_to(SDK).as_posix(), digest(path.read_bytes())))
    actual = "".join(f"{value}  {name}\n" for name, value in sorted(records)).encode()
    if actual != expected:
        raise ValueError("SDK contents differ from SHA256SUMS. Use a clean extraction.")
    return digest(expected)


def locked(project, pin, template):
    return dict(format="tezz-dev-1", sdk=project.PROFILE["sdk"], target=project.PROFILE["target"],
                template=template, inventory=pin)


def require_project(project, root, pin):
    data = project.document(root / LOCK)
    template = data.get("template")
    if template not in (*project.TEMPLATES, "panel") or data != locked(project, pin, template):
        raise ValueError("project SDK mismatch. Review the project and use upgrade into a new directory.")
    return template


def read_previous(project, source, dest):
    target = (project.PROFILE["os_version"], project.PROFILE["os_build"])
    project.regular(source, directory=True)
    modules = source / "os"
    project.regular(modules, directory=True)
    paths = sorted(modules.iterdir(), key=lambda p: p.name)
    if len(paths) == 19:
        rows = []
        for path in paths:
            data = project.read(path, 65536).replace(b"\r\n", b"\n")
            rows.append(f"{digest(data)}  {path.name}\n")
        if digest("".join(rows).encode()) == R5_BINDINGS:
            # Validate the exact incoming manifest and entry point against
            # current bindings before compiling anything in the staging tree.
            (dest / "tezz.json").write_bytes(project.read(source / "tezz.json", 65536))
            project.regular(source / "main.tn")
            shutil.copyfile(source / "main.tn", dest / "main.tn")
            return project.load(dest, *target)
    return project.load(source, *target)


def migrate(project, source, dest, version):
    dest.mkdir()
    shutil.copytree(project.SDK / "os", dest / "os")
    spec = read_previous(project, source, dest)
    resources = project.resources(source, spec)
    manifest = spec["manifest"]
    if version:
        old = tuple(map(int, manifest["app_version"].split(".")))
        manifest["app_version"] = version
        project.package.validate_manifest(manifest)
        if tuple(map(int, version.split("."))) <= old:
            raise ValueError("app version must increase")
    if manifest["role"] == "service":
        kind = "service"
    elif manifest["rights"] == ["console"]:
        kind = "console"
    elif not manifest["rights"]:
        kind = "window"
    else:
        raise ValueError("this preview only migrates SDK test profiles")
    prior = source / LOCK
    if prior.exists() or prior.is_symlink():
        lock = project.document(prior)
        if (lock.get("format") != "tezz-dev-1" or lock.get("target") != spec["target"] or
                lock.get("sdk") != spec["sdk"] or lock.get("template") not in (*project.TEMPLATES, "panel")):
            raise ValueError("unsupported project lock")
        kind = lock["template"]
    (dest / "resources").mkdir()
    for name, data in resources.items():
        file = dest / "resources" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("xb") as stream:
            stream.write(data)
    for path in source.glob("*.tn"):
        project.regular(path)
        shutil.copyfile(path, dest / path.name)
    (dest / "tezz.json").write_bytes(metadata(spec))
    return kind


def create(project, args, pin):
    dest = args.directory.absolute()
    if dest.exists() or dest.is_symlink() or dest.resolve().is_relative_to(SDK):
        raise ValueError("choose a new project directory outside the SDK")
    if args.command == "upgrade" and dest.resolve().is_relative_to(args.source.resolve()):
        raise ValueError("choose a destination outside the original project")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as work:
        root = Path(work) / "project"
        if args.command == "upgrade":
            kind = migrate(project, args.source, root, args.app_version)
        else:
            kind = args.template
            project.new(root, "window" if kind == "panel" else kind, args.id)
            if kind == "panel":
                shutil.copyfile(HERE / "panel.tn", root / "main.tn")
                shutil.copyfile(HERE / "scene.tn", root / "component.tn")
                spec = project.document(root / "tezz.json")
                spec["manifest"]["name"] = "Queue demo"
                (root / "tezz.json").write_bytes(metadata(spec))
            shutil.copyfile(HERE / "debug_sample.tn", root / "model.tn")
        (root / LOCK).write_bytes(metadata(locked(project, pin, kind)))
        spec = project.load(root, project.PROFILE["os_version"], project.PROFILE["os_build"])
        if args.command == "upgrade":
            image, _, _ = project.build(root, str(BIN / "tezzc.exe"), repro_check=True)
            draft = project.package.pack(image, spec["manifest"], project.resources(root, spec))
            project.package.inspect(draft)
            project.publish(root / "out/app.unsigned.tez", draft)
        root.rename(dest)
    print(json.dumps(dict(project=str(dest), template=kind, manifest=spec["manifest"],
                          sources=sorted(p.name for p in dest.glob("*.tn")), resources=spec["resources"])))


def run(argv):
    parser = argparse.ArgumentParser(prog="tezz-dev", description=__doc__,
                                     epilog="Use tezz-dev COMMAND --help for delegated commands.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("new", "upgrade"):
        cmd = sub.add_parser(name, help="create a new pinned project" if name == "new"
                             else "rebuild a compatible v1 project in a new directory")
        if name == "upgrade":
            cmd.add_argument("source", type=Path)
            cmd.add_argument("--app-version", help="optional higher application version")
        cmd.add_argument("directory", type=Path)
    doctor = sub.add_parser("doctor", help="check all kit files and show available tools")
    doctor.add_argument("--pin", help="independently trusted SHA-256 of SHA256SUMS")
    delegates = {"preview": "render an editable component and inspect layout",
                 "diagnostics": "check source or editor input", "debug": "hosted line probes",
                 "profile": "measure hosted executions", "resolve": "resolve TEZX source by RVA",
                 "inspect": "inspect a project, image or draft", "build": "build a TEZX pair",
                 "test": "verify a guest execution", "run": "run in a disposable guest",
                 "package": "build an unsigned TEZ2 draft"}
    if not (TOOLS / "tezsdk").is_dir():
        raise ValueError("use the extracted development kit")
    for name, description in delegates.items():
        sub.add_parser(name, help=description, add_help=False)
    for name in list(os.environ):
        if name.upper().startswith("TEZZ"):
            del os.environ[name]
    os.environ.update(TEZZ_SDK_ROOT=str(SDK), TEZZ_SDK_DIR=str(SDK), TEZZ_BUILD_CACHE="0")
    delegated = argv and argv[0] in delegates
    if not delegated and argv and argv[0] == "doctor":
        pin = check_inventory(parser.parse_args(argv).pin)
    else:
        pin = check_inventory()
    sys.path.insert(0, str(TOOLS))
    from tezsdk import project
    if not delegated:
        new = sub.choices["new"]
        new.add_argument("--template", choices=(*project.TEMPLATES, "panel"), default="panel")
        new.add_argument("--id", default="local.example")
        args = parser.parse_args(argv)
        if args.command != "doctor":
            create(project, args, pin)
            return 0
        probe = subprocess.run([sys.executable, "-I", "-B", str(TOOLS / "tezsdk"), "doctor"],
                               stdout=subprocess.PIPE)
        if probe.returncode:
            return probe.returncode
        status = json.loads(probe.stdout)
        status["templates"].append("panel")
        status.update(inventory=pin, kit=project.document(SDK / "devkit.json"))
        print(json.dumps(status, indent=2))
        return 0
    cmd, *rest = argv
    if any(a.partition("=")[0] in ("--s", "--sd", "--sdk") for a in rest):
        raise ValueError("use the extracted development kit as the SDK")
    if cmd == "preview":
        return invoke(HERE / "preview.py", rest)
    if cmd in ("diagnostics", "debug", "profile"):
        return invoke(HERE / "inspect_project.py", argv)
    if cmd in ("build", "package", "test", "run") and not any(a in ("-h", "--help") for a in rest):
        if not rest or rest[0].startswith("-"):
            raise ValueError("supply the project directory first")
        if any(a.startswith(("--t", "--v")) for a in rest):
            raise ValueError("use the pinned compiler and guest")
        template = require_project(project, Path(rest[0]), pin)
        if cmd in ("test", "run") and template in ("panel", "window") and "--window" not in rest:
            rest.append("--window")
    return invoke(TOOLS / "tezsdk", ["debug" if cmd == "resolve" else cmd, *rest])


def invoke(tool, arguments):
    return subprocess.run([sys.executable, "-I", "-B", str(tool), *arguments]).returncode


if __name__ == "__main__":
    try:
        sys.exit(run(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"tezz-dev: {exc}")
