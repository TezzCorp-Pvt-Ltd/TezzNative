"""Build a private kit twice, qualify outside the checkout, then publish to a new folder."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import stage_devkit as stage

PREVIOUS = "c13ce5d532b2adf7bcfb3bc33ee74a03d4ef4c946128104aec04973afa620af2"


def require(test, detail):
    if not test:
        raise AssertionError(detail)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def qualify(work, old, kit, pin):
    launcher = kit / "tezz-dev.cmd"
    env = {**os.environ, "TEZZ_SDK_DIR": "missing", "TEZZ_SDK_ROOT": "missing", "TEZZC": "missing"}
    report = dict(inventory=pin, templates={})

    def call(*args, cwd=work, fails=None, raw=False, previous=False):
        driver = ([sys.executable, "-I", "-B", old / "tools/tezsdk"] if previous else
                  [launcher])
        print("testing", *args, flush=True)
        result = subprocess.run([*driver, *args], cwd=cwd, capture_output=True,
                                env=env, timeout=180)
        if fails:
            require(result.returncode and fails in result.stderr.decode(errors="replace"),
                    (args, result.stderr, result.stdout))
            return
        require(result.returncode == 0, (args, result.stderr, result.stdout))
        if not raw:
            return json.loads(result.stdout)

    status = call("doctor", "--pin", pin)
    require(status["inventory"] == pin and status["vm"] and status["qemu"], status)
    require(Path(status["compiler"]).samefile(kit / "bin/tezzc.exe"), status)
    report.update(kit=status["kit"], files=status["checked_files"], python=status["python"])
    call("doctor", "--pin", "0"*64, fails="pin mismatch")
    scratch = kit / "lib/gui/kit.tn"
    original = scratch.read_bytes()
    scratch.write_bytes(original + b"\n")
    call("doctor", fails="contents differ")
    scratch.write_bytes(original)
    require(set(status["templates"]) == {"console", "threads", "service", "window", "panel"}, status)

    for kind in status["templates"]:
        path = work / (kind + " demo")
        app_id = "local." + kind
        created = call("new", path.name, "--template", kind, "--id", app_id)
        require(created["manifest"]["id"] == app_id, created)
        extra = {"panel": ["--event", "1004", "--svg", "playing.svg"],
                 "window": ["--event", "1002"]}.get(kind, [])
        test = call("test", ".", "--optimize", "--repro-check", *extra, cwd=path)
        require(test["passed"], test)
        report["templates"][kind] = dict(build_id=test["build_id"], exit=test["value"],
                                         image_bytes=(path / "out/app.tezx").stat().st_size)
        if kind == "panel":
            require(test["preview"]["frames"] == 2 and "Pause" in
                    (path/"playing.svg").read_text(encoding="utf8"), test)

    panel = work / "panel demo"

    def app(*args, **kw):
        return call(*args, cwd=panel, **kw)

    info = app("diagnostics", "main.tn", "--json")
    require(info["target"] == "tezzos-x86_64" and not info["diagnostics"], info)
    debug = app("debug", "model.tn", "--break-line", "6", "--watch", "total", "--json")
    require(debug["hits"][0]["watches"]["total"] == "42", debug)
    profile = app("profile", "model.tn", "--runs", "3", "--json")
    require(len(profile["samples_ns"]) == 3 and min(profile["samples_ns"]) > 0, profile)
    source = panel / "component.tn"
    source.write_bytes(source.read_bytes().replace(b"Morning walk", b"Studio mix"))
    app("preview", "component.tn", "--width", "392", "--height", "360", raw=True)
    host = json.loads((panel / "build/preview/layout.json").read_bytes())["controls"]
    guest = app("run", ".", "--optimize")["preview"]["items"]
    require(len(host) == len(guest) == 5 and guest[1]["text"] == "Studio mix", guest)
    for left, right in zip(host, guest):
        for key in ["id", "kind", "x", "y", "w", "h", "label", "caption", "font"]:
            require(left[key] == right[{"w":"width","h":"height","caption":"text"}.get(key,key)],
                    (left, right, key))
    keys = app("test", ".", "--event", "9", "--event", "256", "--event", "13", "--optimize")
    require(keys["passed"] and keys["preview"]["items"][2]["text"] == "Playing", keys)
    app("build", ".", "--optimize", "--repro-check")
    symbols = json.loads((panel / "out/app.tezdbg").read_bytes())
    loc = app("resolve", "out/app.tezx", "--rva", str(symbols["ranges"][0]["start_rva"]))
    require(loc["location"] and loc["build_id"] == keys["build_id"], loc)
    app("package", ".", "--optimize", "--repro-check")
    package = app("inspect", "out/app.unsigned.tez")
    require("local.panel" in json.dumps(package), package)
    lock = panel / "tezz-dev.lock"
    lock.write_bytes(lock.read_bytes().replace(pin.encode(), b"1"*64))
    app("build", ".", fails="project SDK mismatch")
    report.update(preview_controls=len(host), hosted_watch=42, keyboard="Playing",
                  edited_build=keys["build_id"], resolved=True, package_id="local.panel")

    # A real older kit creates the inputs. Keep developer edits and only declared resources.
    call("new", "original", "--template", "window", "--id", "local.legacy", previous=True)
    src = work / "original"
    main = src / "main.tn"
    main.write_bytes(main.read_bytes().replace(b"Hello TEZZOS", b"Custom greeting"))
    require(b"Custom greeting" in main.read_bytes(), "missing r5 edit")
    manifest = src / "tezz.json"
    spec = json.loads(manifest.read_bytes())
    spec["resources"] = ["note.txt"]
    manifest.write_text(json.dumps(spec), encoding="utf8")
    (src/"resources/note.txt").write_bytes(b"developer asset")
    (src/"resources/ignored.txt").write_bytes(b"not declared")

    def snapshot():
        return {p: digest(p) for p in src.rglob("*") if p.is_file()}

    before = snapshot()
    call("upgrade", "original", "updated", "--app-version", "0.2.0")
    dest = work / "updated"
    require(before == snapshot() and digest(main) == digest(dest/"main.tn"), "migration edited source")
    require((dest/"resources/note.txt").read_bytes() == b"developer asset" and
            not (dest/"resources/ignored.txt").exists(), "resource migration")
    migrated = call("inspect", "updated/out/app.unsigned.tez")
    require("0.2.0" in json.dumps(migrated) and "note.txt" in json.dumps(migrated), migrated)
    require(call("test", "updated", "--event", "1002")["passed"], "upgraded guest")
    binding = src / "os/gui.tn"
    binding.write_bytes(binding.read_bytes() + b"// modified")
    call("upgrade", "original", "rejected", fails="incompatible SDK binding")
    require(not (work/"rejected").exists(), "partial upgrade published")
    call("doctor", "--pin", pin)
    report.update(upgraded_from=PREVIOUS, upgraded_version="0.2.0", original_intact=True)
    host = work / "host samples"
    host.mkdir()
    shutil.copyfile(kit / "bin/tnrt.dll", host / "tnrt.dll")
    host_env = dict(env, TEZZ_SDK_ROOT=str(kit), TEZZ_SDK_DIR=str(kit), TEZZ_BUILD_CACHE="0")
    targets = json.loads((kit / "version.json").read_bytes())["compiler_targets"]
    # A clean SDK must enforce transitive task ownership on both backends.
    # An incremental compiler can otherwise pass every positive example.
    probe = ROOT / "TEZZ/tests/concurrency_t4/hosted/isolated_mut_forward.tn"
    expected = probe.with_suffix(".diag.txt").read_bytes().strip()
    local = shutil.copyfile(probe, host / probe.name)
    report["task_diagnostics"] = {}
    for target, ext in ((targets["x86_64-windows"], ".exe"), (status["profile"]["target"], ".tezx")):
        output = local.with_suffix(ext)
        check = subprocess.run([kit / "bin/tezzc.exe", "buildexe", local, output,
                                "--target", target, "--verify", "--repro"],
                               cwd=host, env=host_env, capture_output=True, timeout=90)
        require(expected and check.returncode == 1 and expected in check.stderr + check.stdout
                and not output.exists(), (target, check.returncode, check.stderr))
        report["task_diagnostics"][target] = expected.decode()
    report["examples"] = {}
    for src in sorted((kit / "examples").glob("*.tn")):
        require(not call("diagnostics", str(src), "--json")["diagnostics"], src)
        exe = host / (src.stem + ".exe")
        subprocess.run([kit / "bin/tezzc.exe", "buildexe", src, exe, "--target",
                        targets["x86_64-windows"], "--verify", "--repro", "--ir-opt=all"],
                       cwd=host, env=host_env, timeout=90, check=True)
        report["examples"][src.name] = "compiled"
        if src.stem != "gallery_window":
            subprocess.run([exe], cwd=host, env=host_env, check=True, timeout=30)
            report["examples"][src.name] = "executed"
    required = {"component_gallery", "gallery_window", "glass_scene", "file_session",
                "editor_session", "media_session", "task_snapshot", "gallery_choices",
                "gallery_actions", "kit_exchange", "scene_caption", "kit_glass_surface", "kit_backdrop", "kit_glass_provider"}
    require(set(report["examples"]) == {name + ".tn" for name in required}, report["examples"])
    # Run the same sessions with the compiler, VM and guest client from the
    # extracted archive. Keep module resolution independent of the checkout.
    client = """import json, sys
from pathlib import Path
kit = Path(sys.argv[1])
sys.path.insert(0, str(kit / "tools"))
from tezsdk import guest
print(json.dumps(guest.run(Path(sys.argv[2]).read_bytes(), kit / "bin/sdk.iso")))
"""
    report["sessions"] = {}
    for name in ("file_session", "editor_session", "media_session", "task_snapshot", "kit_backdrop", "kit_glass_provider", "glass_scene"):
        for mode, flags in (("default", []), ("optimized", ["--ir-opt=all", "--tezx-opt=all"])):
            image = host / f"{name}-{mode}.tezx"
            subprocess.run([kit / "bin/tezzc.exe", "buildexe", kit / f"examples/{name}.tn", image,
                            "--target", status["profile"]["target"], "--verify", "--repro", *flags],
                           cwd=host, env=host_env, check=True, timeout=90)
            result = json.loads(subprocess.check_output(
                [sys.executable, "-I", "-B", "-c", client, kit, image],
                cwd=host, env=env, timeout=120))
            require((result["reason"], result["value"], result["stdout_hex"]) == ("exit", 0, ""),
                    (name, mode, result))
            report["sessions"][f"{name}/{mode}"] = dict(build_id=result["build_id"],
                                                         image_bytes=image.stat().st_size,
                                                         exit=result["value"])
    return report


def main(args):
    out = args.out.resolve()
    if out.exists() or args.out.is_symlink():
        raise FileExistsError(out)
    require(digest(args.previous) == PREVIOUS, "expected the verified r5 VM archive")
    with TemporaryDirectory(prefix="Tezz clean kit ") as tmp:
        work = Path(tmp)
        require(not work.is_relative_to(ROOT), "set TEMP outside the checkout")
        with ZipFile(args.previous) as archive:
            archive.extractall(work/"prior")
        old = work / "prior/TEZZOS-SDK"
        filename = f"TezzNative-{stage.VERSION}-windows-x64.zip"
        for name in (filename, "repeat.zip"):
            files = stage.assemble(args.tezzc, args.runtime_dir, old/"bin/sdk.iso")
            stage.write_zip(work/name, files)
        checksum = digest(work/filename)
        require(checksum == digest(work/"repeat.zip"), "SDK build drift")
        with ZipFile(work/filename) as archive:
            archive.extractall(work)
        kit = work/"TEZZOS-SDK"
        pin = sha256(files["SHA256SUMS"]).hexdigest()
        report = qualify(work, old, kit, pin)
        report.update(archive=checksum, reproducible=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out.parent) as folder:
            staging = Path(folder)/"verified"
            staging.mkdir()
            shutil.copyfile(work/filename, staging/filename)
            require(digest(staging/filename) == checksum, "publish copy differs")
            (staging/"SHA256SUMS.txt").write_bytes(f"{checksum}  {filename}\n".encode())
            (staging/"report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
            staging.rename(out)
        print(out, checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "previous", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    main(parser.parse_args())
