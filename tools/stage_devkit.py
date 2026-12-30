"""Make a new, reproducible private x64 Windows SDK from verified inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from library_package import verified_library_sources
sys.path.insert(0, str(ROOT / "TEZZ-OS/scratch"))
from package_tezx_sdk import bundle, write_zip

VERSION = "1.0.0-r17-l14"
TOOL_FILES = ("cli.py", "inspect_project.py", "preview.py", "preview_host.tn",
              "preview.tn", "panel.tn", "scene.tn", "debug_sample.tn")


def checked_runtime(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing runtime {path}")
    data = path.read_bytes()
    if (len(data) < 64 or data[:2] != b"MZ" or
            not data.startswith(b"PE\0\0\x64\x86", struct.unpack_from("<I", data, 60)[0])):
        raise ValueError(f"expected a Windows x64 runtime at {path}")
    return data


def reference(files):
    lines = ["# Portable TezzNative declarations", "",
             "This is a source index. A declaration alone does not guarantee a provider on the target.",
             "For OS calls, use the [TEZX binding reference](API.md).", ""]
    for name, data in sorted(files.items()):
        if not name.startswith(("lib/gui/", "lib/core/")) or not name.endswith(".tn"):
            continue
        methods = []
        for line in data.decode("utf-8-sig").splitlines():
            if re.match(r"^(?:unsafe )?(?:fn|enum|struct|class|trait) [A-Za-z]", line):
                methods.append(line.split(": ret ")[0].rstrip(":"))
        if methods:
            module = name[4:-3].replace("/", ".")
            lines.extend([f"## [{module}]({name})", "", "~~~tn", *methods, "~~~", ""])
    return "\n".join(lines).encode()


def assemble(cc, runtime, vm):
    # Keep the OS's explicit allowlist, ABI reader, license notices and guest checks.
    files = bundle(cc, ROOT / "LICENSE.txt", vm)
    for name, path in verified_library_sources(ROOT).items():
        if path.is_symlink():
            raise ValueError(f"linked library: {path}")
        files["lib/" + name] = path.read_bytes()
    for name in ("tnargs.dll", "tnrt.dll", "tzcpu.dll"):
        files["bin/" + name] = checked_runtime(runtime / name)
    for name in TOOL_FILES:
        files["tools/devkit/" + name] = (ROOT / "tools/devkit" / name).read_bytes()
    for doc in ("SDK_PREVIEW", "SDK_INSPECT", "TEZZCHOICES", "TEZZACTIONS", "TEZZEXCHANGE", "TEZZOS_PORTING"):
        guide = (ROOT / f"docs/{doc}.md").read_bytes()
        files[f"docs/{doc}.md"] = (guide.replace(b"../TEZZ/lib/", b"../lib/")
            .replace(b"../TEZZ/tests/regression/libraries/", b"../examples/")
            .replace(b"(TEZZKIT.md)", b"(../TezzKit.md)"))
    for name in ("gallery_choices", "gallery_actions", "kit_exchange", "scene_caption", "kit_glass_surface", "kit_backdrop", "kit_glass_provider"):
        files[f"examples/{name}.tn"] = (ROOT / f"TEZZ/tests/regression/libraries/{name}.tn").read_bytes()
    files["TEZX.md"] = files["README.md"]
    files["README.md"] = (ROOT / "docs/SDK_L14.md").read_bytes()
    files["TezzKit.md"] = reference(files)
    files["notices/TEZZC-LICENSE.txt"] = (ROOT / "TEZZC/LICENSE").read_bytes()
    files["notices/OFL-Devanagari.txt"] = (ROOT / "TEZZ/tests/gui_t7/face/OFL-Devanagari.txt").read_bytes()
    files["notices/OFL-Bengali.txt"] = (ROOT / "TEZZ/tests/gui_t7/face/OFL-Bengali.txt").read_bytes()
    for name in ("component_gallery", "gallery_window", "glass_scene", "file_session",
                 "editor_session", "media_session", "task_snapshot"):
        files[f"examples/{name}.tn"] = (ROOT / f"TEZZ/examples/dx/{name}.tn").read_bytes()
    files["tezz-dev.cmd"] = (b'@echo off\r\nsetlocal\r\n'
                             b'python -I -B "%~dp0tools\\devkit\\cli.py" %*\r\nexit /b %errorlevel%\r\n')
    version = json.loads((ROOT / "version.json").read_bytes())
    profile = json.loads(files["sdk/v1/target.json"])
    if version["version"] != profile["sdk"]:
        raise ValueError("mismatched SDK and application ABI versions")
    version.update(channel="private", targets=["x86_64-windows", profile["target"]],
                   compiler_targets={"x86_64-windows": "x86_64", profile["target"]: profile["target"]})
    files["version.json"] = (json.dumps(version, indent=2) + "\n").encode()
    descriptor = dict(edition=VERSION, host="windows-x64", target=profile["target"],
                      compiler=sha256(files["bin/tezzc.exe"]).hexdigest(),
                      runtime=sha256(files["bin/tnrt.dll"]).hexdigest(),
                      guest=sha256(files["bin/sdk.iso"]).hexdigest())
    files["devkit.json"] = (json.dumps(descriptor, indent=2) + "\n").encode()
    del files["SHA256SUMS"]
    files["SHA256SUMS"] = "".join(f"{sha256(data).hexdigest()}  {name}\n"
                                  for name, data in sorted(files.items())).encode()
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("tezzc", "runtime-dir", "vm", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    opts = parser.parse_args()
    payload = assemble(opts.tezzc, opts.runtime_dir, opts.vm)
    write_zip(opts.out, payload)
    print("Inventory", sha256(payload["SHA256SUMS"]).hexdigest(), len(payload)-1, "files")
