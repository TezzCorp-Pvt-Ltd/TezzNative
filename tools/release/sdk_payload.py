"""Stage and verify architecture-specific release SDKs built from TEZZC."""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from library_package import verified_library_sources, verify_package_metadata


BINARIES = {
    "windows": ("tezzc.exe", "tnrt.dll", "tzcpu.dll", "tezzhttp.dll"),
    "linux": ("tezzc", "libtnrt-native.so", "libtzcpu-native.so", "libtezzhttp.so"),
    "macos": ("tezzc", "libtnrt-native.dylib", "libtzcpu-native.dylib"),
}
DEPENDENCIES = {
    "windows": ("libnghttp2-14.dll", "libnghttp3-9.dll"),
    "linux": ("libssl.so.3", "libcrypto.so.3", "libnghttp2.so.14", "libnghttp3.so.9"),
}
WINDOWS_TLS_PAIRS = (
    ("libssl-3.dll", "libcrypto-3.dll"),
    ("libssl-3-x64.dll", "libcrypto-3-x64.dll"),
    ("libssl-4-x64.dll", "libcrypto-4-x64.dll"),
    ("libssl-4.dll", "libcrypto-4.dll"),
    ("libssl-4-arm64.dll", "libcrypto-4-arm64.dll"),
)
# Required by the shared Win32 HTTP provider build. Keep the original
# client-only SDK readable when no external providers were requested.
WIN32_NETWORK = {
    "nghttp2": ("libnghttp2-14.dll",),
    "nghttp3": ("libnghttp3-9.dll",),
    "ngtcp2": ("libngtcp2-16.dll", "libngtcp2_crypto_ossl-0.dll"),
    "openssl": ("libssl-4.dll", "libcrypto-4.dll"),
    "libgcc": ("libgcc_s_dw2-1.dll",),
    "libwinpthread": ("libwinpthread-1.dll",),
    "zlib": ("zlib1.dll",),
}
OPTIONAL = {
    "windows": ("zlib1.dll", "libzstd.dll", "libwinpthread-1.dll"),
    "linux": ("libz.so.1", "libzstd.so.1"),
    "macos": (),
}
CURL_LIBRARY = {"windows": "libcurl.dll", "linux": "libcurl.so.4"}
CURL_DEPENDENCIES = {
    "windows": (),
    "linux": ("libngtcp2.so.16", "libngtcp2_crypto_ossl.so.0", "libz.so.1"),
}
ARCHITECTURES = {
    "windows": {0x014C: "x86", 0x8664: "x64", 0xAA64: "arm64"},
    "linux": {62: "x64", 183: "arm64"},
    "macos": {0x01000007: "x64", 0x0100000C: "arm64"},
}
MANIFEST = "sdk-manifest.json"
NETWORK_METER = "network_meter.exe"
LSP_PROTOCOL = "tezz-lsp-v1"
LAUNCHERS = {
    "windows": "tezz.exe",
    "linux": "tezz",
    "macos": "tezz",
}
INFERENCE_RUNNERS = {"windows": "tezz-generate.exe", "linux": "tezz-generate"}
CUDA_PLUGINS = {"windows": "tzgpu.dll", "linux": "libtzgpu-native.so"}

MACOS_LSP_LAUNCHER = """#!/bin/sh
set -eu
bin=$(CDPATH='' cd -P -- "$(dirname -- "$0")" && pwd)
export TEZZ_SDK_ROOT="$(dirname "$bin")"
exec "$bin/tezzc" run --bc "$TEZZ_SDK_ROOT/tools/tezz_lsp.tn" -- "$@"
"""


def architecture(path, platform):
    with path.open("rb") as stream:
        header = stream.read(64)
        if platform == "windows" and len(header) == 64 and header[:2] == b"MZ":
            stream.seek(int.from_bytes(header[60:64], "little"))
            header = stream.read(6)
            if header[:4] == b"PE\0\0":
                return ARCHITECTURES[platform].get(int.from_bytes(header[4:6], "little"))
        if platform == "linux" and header[:6] == b"\x7fELF\x02\x01" and len(header) >= 20:
            return ARCHITECTURES[platform].get(int.from_bytes(header[18:20], "little"))
        if platform == "macos" and len(header) >= 32 and header[:4] == b"\xcf\xfa\xed\xfe":
            machine, _, file_type = struct.unpack_from("<III", header, 4)
            if file_type == (6 if path.suffix == ".dylib" else 2):
                return ARCHITECTURES[platform].get(machine)
    return None


def require_architecture(path, platform, expected):
    if not path.is_file():
        raise ValueError(f"Missing required SDK binary: {path}")
    actual = architecture(path, platform)
    if actual != expected:
        raise ValueError(f"{path} has architecture {actual}, expected {platform}-{expected}")


def verify_macos_dependencies(path):
    with path.open("rb") as stream:
        header = stream.read(32)
        count, size = struct.unpack_from("<II", header, 16)
        if size > path.stat().st_size - len(header) or count > size // 8:
            raise ValueError(f"Invalid Mach-O load commands in {path}")
        commands = stream.read(size)
    offset = 0
    install_name = None
    for _ in range(count):
        if offset + 8 > size:
            raise ValueError(f"Truncated Mach-O load command in {path}")
        command, length = struct.unpack_from("<II", commands, offset)
        if length < 8 or offset + length > size:
            raise ValueError(f"Invalid Mach-O load command in {path}")
        # LC_ID_DYLIB and the regular, weak, re-exported, lazy, and upward imports.
        kind = command & 0x7fffffff
        if kind in (0xc, 0xd, 0x18, 0x1f, 0x20, 0x23):
            if length < 24:
                raise ValueError(f"Truncated Mach-O dylib command in {path}")
            name_offset, = struct.unpack_from("<I", commands, offset + 8)
            if not 24 <= name_offset < length:
                raise ValueError(f"Invalid Mach-O dylib name in {path}")
            name, terminator, _ = commands[offset + name_offset:offset + length].partition(b"\0")
            if not terminator or not name:
                raise ValueError(f"Missing Mach-O dylib name in {path}")
            if kind == 0xd:
                if install_name is not None:
                    raise ValueError(f"Duplicate Mach-O install name in {path}")
                install_name = name
            elif not name.startswith((b"/usr/lib/", b"/System/Library/")):
                raise ValueError(f"{path} depends on a non-system dylib: {os.fsdecode(name)}")
        offset += length
    if offset != size:
        raise ValueError(f"Unexpected bytes in Mach-O load commands in {path}")
    if path.suffix == ".dylib" and install_name != os.fsencode(f"@rpath/{path.name}"):
        raise ValueError(f"Expected a relocatable install name for {path}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def platform_libraries():
    cache = subprocess.check_output(["/sbin/ldconfig", "-p"], text=True)
    pairs = [line.strip().split(" => ", 1) for line in cache.splitlines() if " => " in line]
    return {key.split()[0]: Path(path) for key, path in reversed(pairs)}


def library_path(name, directories, system):
    return next((directory / name for directory in directories if (directory / name).is_file()), system.get(name))


def sdk_binaries(platform, arch, win32_network=False):
    if platform == "windows" and arch == "x86" and not win32_network:
        return BINARIES[platform][:-1]
    return BINARIES[platform]


def optional_native_binaries(platform, arch):
    if platform == "windows" and arch != "x86":
        yield "tnargs.dll"
    for name in (INFERENCE_RUNNERS.get(platform), CUDA_PLUGINS.get(platform)):
        if name:
            yield name


def sdk_dependencies(platform, arch, directories, win32_network=False):
    if win32_network:
        return tuple(name for group in WIN32_NETWORK.values() for name in group)
    if platform == "linux":
        return DEPENDENCIES[platform]
    if platform == "macos" or arch == "x86":
        return ()
    return (*DEPENDENCIES[platform], *windows_tls_pair(directories))


def windows_tls_pair(directories):
    for directory in directories:
        for pair in WINDOWS_TLS_PAIRS:
            if all((directory / name).is_file() for name in pair):
                return pair
    raise ValueError("Missing a matching Windows OpenSSL ssl and crypto DLL pair")


def stage_notices(platform, parts, target):
    groups = {
        "windows": {"openssl": next((name for name in parts if name.startswith("libssl-")), None),
                    "nghttp2": "libnghttp2-14.dll",
                    "nghttp3": "libnghttp3-9.dll", "zlib": "zlib1.dll",
                    "zstd": "libzstd.dll", "libwinpthread": "libwinpthread-1.dll"},
        "linux": {"libssl3*": "libssl.so.3", "libnghttp2-14": "libnghttp2.so.14",
                  "libnghttp3-9": "libnghttp3.so.9", "zlib1g": "libz.so.1", "libzstd1": "libzstd.so.1",
                  "libngtcp2-16": "libngtcp2.so.16",
                  "libngtcp2-crypto-ossl0": "libngtcp2_crypto_ossl.so.0"},
    }
    if platform == "windows":
        groups[platform].update({name: dlls[0] for name, dlls in WIN32_NETWORK.items()
                                 if name not in groups[platform]})
    for package, binary in groups[platform].items():
        if binary not in parts:
            continue
        source = parts[binary]
        if platform == "windows":
            notices = source.parent.parent / "share/licenses" / package
            if not notices.is_dir():
                raise ValueError(f"Missing dependency notices: {notices}")
            shutil.copytree(notices, target / package)
        else:
            docs = source.resolve().parent.parent.parent / "share/doc"
            notices = next(iter(sorted(docs.glob(f"{package}/copyright"))), None)
            if notices is None:
                raise ValueError(f"Missing dependency notices for {binary} in {docs}")
            path = target / notices.parent.name / "copyright"
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(notices, path)


def source_files(source, destination, suffixes):
    for path in sorted(source.rglob("*")):
        if path.is_file() and path.suffix in suffixes and not any(
            part.startswith(".") or part in {"build", "__pycache__"} for part in path.relative_to(source).parts
        ):
            target = destination / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def stage_sources(target):
    # Never silently rewrite stale package pins while building a release.
    for name, source in verified_library_sources(ROOT).items():
        destination = target / "lib" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    source_files(ROOT / "TEZZ/tools", target / "tools", {".tn", ".py", ".md"})
    source_files(ROOT / "TEZZ/examples", target / "examples", {".tn", ".tcss"})
    shutil.copyfile(ROOT / "TEZZ/examples/dx/desktop_starter_assets/caption.txt",
                    target / "examples/dx/desktop_starter_assets/caption.txt")
    (target / "application").mkdir(exist_ok=True)
    for name in ("README.md", "build_windows.ps1", "DesktopApp.wxs", "NetworkMeter.wxs", "build_linux.sh"):
        shutil.copyfile(ROOT / "application" / name, target / "application" / name)
    protocol = "wlr-layer-shell-unstable-v1.xml"
    shutil.copyfile(ROOT / "TEZZC/src/wayland" / protocol, target / "application" / protocol)
    (target / "application/build_linux.sh").chmod(0o755)
    for name in ("gui_surface_heap.c", "gui_surface_heap.h", "gui_bitmap_abi.c", "gui_bitmap.h",
                 "gui_scanout.c", "gui_scanout.h", "boot/gui_seat.c", "boot/gui_seat.h",
                 "boot/x86_64/gui_i8042.c", "boot/arm64/gui_virtio_input.c",
                 "uefi/gui.c", "uefi/gui_firmware.h", "uefi/gui_usb.c", "uefi/gui_usb.h",
                 "hardware/common/minic.c", "hardware/common/hardware.h"):
        path = target / "runtime" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "TEZZC/runtime" / name, path)
    for name in ("version.json", "LICENSE.txt", "README.md"):
        shutil.copyfile(ROOT / name, target / name)
    mod = (ROOT / "tezz.mod").read_text(encoding="utf-8")
    mod, changes = re.subn(r"^module_root\s*=\s*TEZZ/lib$", "module_root = lib", mod, flags=re.M)
    if changes != 1:
        raise ValueError("Expected a single TEZZ/lib module root in tezz.mod")
    (target / "tezz.mod").write_text(mod, encoding="utf-8", newline="\n")
    for name in ("tezz.lock", "registry.tnx"):
        shutil.copyfile(ROOT / name, target / name)
    verify_package_metadata(target, target / "lib")


def verify_network_meter(bin_dir, arch):
    executable = bin_dir / NETWORK_METER
    require_architecture(executable, "windows", arch)
    require_architecture(bin_dir / "tnrt.dll", "windows", arch)
    with executable.open("rb") as stream:
        stream.seek(60)
        pe = int.from_bytes(stream.read(4), "little")
        stream.seek(pe + 24 + 68)
        if int.from_bytes(stream.read(2), "little") != 2:
            raise ValueError("The packaged Network Meter must use the Windows GUI subsystem")


def stage_network_meter(target, arch):
    bin_dir = target / "bin"
    compiler = bin_dir / "tezzc.exe"
    source = target / "examples/dx/network_meter.tn"
    env = dict(os.environ, TEZZ_SDK_ROOT=str(target))
    with tempfile.TemporaryDirectory(prefix="network-meter-", dir=target.parent) as directory:
        work = Path(directory).resolve()
        subprocess.run([compiler, "buildexe", source, work / NETWORK_METER, "--windows-gui", "--verify"],
                       cwd=target, env=env, check=True, timeout=90)
        verify_network_meter(work, arch)
        for library in work.glob("*.dll"):
            require_architecture(library, "windows", arch)
            destination = bin_dir / library.name
            if destination.exists():
                if digest(library) != digest(destination):
                    raise ValueError(f"Network Meter runtime differs from SDK binary: {library.name}")
            else:
                shutil.copy2(library, destination)
        shutil.copy2(work / NETWORK_METER, bin_dir / NETWORK_METER)


def stage_payload(target, native, platform, arch, dependencies, curl_library=None, curl_notices=None,
                  openssl_license=None, network_meter=False):
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"Stage into an empty directory: {target}")
    if (curl_library is None) != (curl_notices is None):
        raise ValueError("Supply the curl client library and its notices together")
    if curl_library:
        require_architecture(curl_library, platform, arch)
        if not curl_notices.is_dir() or not any(path.is_file() for path in curl_notices.rglob("*")):
            raise ValueError(f"Missing libcurl redistribution notices: {curl_notices}")
    output_bin = target / "bin"
    output_bin.mkdir(parents=True, exist_ok=True)
    win32_network = platform == "windows" and arch == "x86" and bool(curl_library)
    if platform == "windows" and arch == "x86" and not win32_network and (native / "tezzhttp.dll").exists():
        raise ValueError("The Win32 network SDK requires --curl-library and --curl-notices")
    for name in sdk_binaries(platform, arch, win32_network):
        origin = native / name
        require_architecture(origin, platform, arch)
        shutil.copy2(origin, output_bin / name)
    for optional_binary in optional_native_binaries(platform, arch):
        if (native / optional_binary).is_file():
            require_architecture(native / optional_binary, platform, arch)
            shutil.copy2(native / optional_binary, output_bin / optional_binary)

    if platform == "macos":
        for binary in sdk_binaries(platform, arch):
            verify_macos_dependencies(output_bin / binary)
        if openssl_license is None or not openssl_license.is_file() or not openssl_license.stat().st_size:
            raise ValueError("Supply the license for the statically linked OpenSSL with --openssl-license")
        notices = target / "licenses/openssl"
        notices.mkdir(parents=True)
        shutil.copyfile(openssl_license, notices / "LICENSE.txt")

    system = platform_libraries() if platform == "linux" else {}
    parts = {}
    required = (*sdk_dependencies(platform, arch, dependencies, win32_network),
                *(CURL_DEPENDENCIES[platform] if curl_library else ()))
    optional = OPTIONAL[platform] if arch != "x86" else ()
    for name in dict.fromkeys((*required, *optional)):
        origin = library_path(name, dependencies, system)
        if origin is None and name not in required:
            continue
        if origin is None:
            raise ValueError(f"Missing SDK dependency: {name}. Supply its directory with --dependency-dir")
        require_architecture(origin, platform, arch)
        shutil.copy2(origin, output_bin / name)
        parts[name] = origin
    if parts:
        stage_notices(platform, parts, target / "licenses")
    if curl_library:
        shutil.copyfile(curl_library, output_bin / CURL_LIBRARY[platform])
        shutil.copytree(curl_notices, target / "licenses/curl-client")
    shutil.copyfile(ROOT / "TEZZC/LICENSE", target / "TEZZC-LICENSE.txt")
    jsmn_license = target / "licenses/jsmn/LICENSE"
    jsmn_license.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "TEZZC/third_party/jsmn/LICENSE", jsmn_license)
    voice_license = target / "licenses/whackintalk/LICENSE"
    voice_license.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "TEZZC/runtime/speech/LICENSE-whackintalk.txt", voice_license)
    stage_sources(target)
    compiler = output_bin / BINARIES[platform][0]
    launcher = output_bin / LAUNCHERS[platform]
    shutil.copy2(compiler, launcher)
    launcher.chmod(0o755)
    if platform == "linux":
        shutil.copy2(compiler, output_bin / f"tezzc-linux-{arch}")
        shutil.copy2(launcher, target / "tezz")
    elif platform == "macos":
        compiler.chmod(0o755)
    lsp = output_bin / ("tezz_lsp.exe" if platform == "windows" else "tezz_lsp")
    shutil.copy2(compiler, lsp)
    if platform != "macos":
        env = dict(os.environ, TEZZ_SDK_ROOT=str(target))
        cli_protocol = subprocess.check_output([launcher, "--launcher-capabilities"], cwd=target,
                                               env=env, text=True, timeout=15)
        if cli_protocol.strip() != "tezz-native-cli-v1":
            raise ValueError("The compiler build does not provide the native CLI")
        protocol = subprocess.check_output([lsp, "--capabilities"], cwd=target, env=env, text=True, timeout=15)
        if protocol.strip() != LSP_PROTOCOL:
            raise ValueError("The compiler build does not provide the native language server")
    if curl_library:
        check_client_provider(target, compiler, platform)
    if network_meter:
        stage_network_meter(target, arch)
    manifest = {
        "schema": 1,
        "version": json.loads((target / "version.json").read_text(encoding="utf-8"))["version"],
        "platform": platform,
        "architecture": arch,
        "lsp_protocol": LSP_PROTOCOL,
        "compiler_revision": subprocess.check_output(["git", "-C", str(ROOT / "TEZZC"), "rev-parse", "HEAD"], text=True).strip(),
        "files": {path.relative_to(target).as_posix(): digest(path) for path in sorted(target.rglob("*")) if path.is_file()},
    }
    if win32_network:
        manifest["win32_network"] = True
    if platform == "macos":
        edits = subprocess.check_output(["git", "-C", ROOT / "TEZZC", "status", "--porcelain"], text=True)
        manifest["compiler_worktree_dirty"] = bool(edits.strip())
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    verify_payload(target, platform, arch)


def verify_payload(target, platform, arch):
    manifest = json.loads((target / MANIFEST).read_text(encoding="utf-8"))
    version = json.loads((target / "version.json").read_text(encoding="utf-8"))["version"]
    if (manifest["schema"], manifest["platform"], manifest["architecture"], manifest["version"]) != (1, platform, arch, version):
        raise ValueError("SDK manifest version or architecture does not match its payload")
    files = {path.relative_to(target).as_posix(): digest(path) for path in target.rglob("*") if path.is_file() and path != target / MANIFEST}
    if files != manifest["files"]:
        changed = sorted(key for key in files.keys() | manifest["files"].keys() if files.get(key) != manifest["files"].get(key))
        raise ValueError(f"SDK content failed SHA-256 verification: {', '.join(changed[:10])}")
    win32_network = platform == "windows" and arch == "x86" and (
        manifest.get("win32_network") or "bin/tezzhttp.dll" in files or "bin/libcurl.dll" in files)
    if win32_network:
        if "bin/libcurl.dll" not in files:
            raise ValueError("Win32 network SDK is missing libcurl.dll")
        for name in WIN32_NETWORK:
            if not any(key.startswith(f"licenses/{name}/") for key in files):
                raise ValueError(f"SDK is missing Win32 redistribution notices for {name}")
    for name in (*sdk_binaries(platform, arch, win32_network),
                 *sdk_dependencies(platform, arch, [target / "bin"], win32_network)):
        require_architecture(target / "bin" / name, platform, arch)
    if platform == "windows" and f"bin/{NETWORK_METER}" in files:
        verify_network_meter(target / "bin", arch)
        if platform == "macos":
            verify_macos_dependencies(target / "bin" / name)
    for name in OPTIONAL[platform]:
        optional = target / "bin" / name
        if optional.exists():
            require_architecture(optional, platform, arch)
    for optional_binary in optional_native_binaries(platform, arch):
        if (target / "bin" / optional_binary).exists():
            require_architecture(target / "bin" / optional_binary, platform, arch)
    curl_name = CURL_LIBRARY.get(platform)
    if curl_name and (target / "bin" / curl_name).exists():
        curl = target / "bin" / curl_name
        require_architecture(curl, platform, arch)
        for name in CURL_DEPENDENCIES[platform]:
            require_architecture(target / "bin" / name, platform, arch)
        if not any(path.is_file() for path in (target / "licenses/curl-client").rglob("*")):
            raise ValueError("SDK is missing libcurl redistribution notices in licenses/curl-client")
    lsp = target / "bin" / ("tezz_lsp.exe" if platform == "windows" else "tezz_lsp")
    protocol = manifest.get("lsp_protocol")
    if protocol is not None:
        compiler_key = (Path("bin") / BINARIES[platform][0]).as_posix()
        if protocol != LSP_PROTOCOL or files.get(lsp.relative_to(target).as_posix()) != files[compiler_key]:
            raise ValueError("The SDK language server must use the packaged compiler")
        require_architecture(lsp, platform, arch)
        if "licenses/jsmn/LICENSE" not in files:
            raise ValueError("SDK is missing the jsmn redistribution notice")
    elif platform == "macos":
        if lsp.read_bytes() != MACOS_LSP_LAUNCHER.encode("utf-8"):
            raise ValueError("SDK is missing the macOS language server launcher")
    else:
        require_architecture(lsp, platform, arch)
    if platform == "macos" and not (target / "licenses/openssl/LICENSE.txt").is_file():
        raise ValueError("SDK is missing the OpenSSL redistribution notice")
    if not (target / "bin" / LAUNCHERS[platform]).is_file():
        raise ValueError("SDK is missing the tezz launcher")
    require_architecture(target / "bin" / LAUNCHERS[platform], platform, arch)
    if files.get(f"bin/{LAUNCHERS[platform]}") != files.get(f"bin/{BINARIES[platform][0]}"):
        raise ValueError("The native CLI must use the packaged compiler")
    return manifest


def check_client_provider(target, compiler, platform, environment=None):
    env = dict(os.environ if environment is None else environment, TEZZ_SDK_ROOT=str(target))
    for name in ("TN_LIBCURL_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD"):
        env.pop(name, None)
    if platform == "linux":
        curl = target / "bin" / CURL_LIBRARY[platform]
        resolved = subprocess.check_output(["ldd", curl], env=env, text=True)
        if "not found" in resolved:
            raise ValueError(f"Missing SDK dependencies for {curl}:\n{resolved}")
        neighbors = DEPENDENCIES[platform] + CURL_DEPENDENCIES[platform]
        for line in resolved.splitlines():
            name, _, location = line.strip().partition(" => ")
            if name in neighbors and Path(location.rsplit(" (", 1)[0]).parent != curl.parent:
                raise ValueError(f"libcurl did not use the packaged {name}: {line.strip()}")
    with tempfile.TemporaryDirectory(prefix="tezz-curl-probe-") as directory:
        probe = Path(directory) / "probe.tn"
        probe.write_text('import "net"\n\nfn main() -> int:\n  say(net.http_versions())\n  ret 0\n', encoding="utf-8")
        mask = subprocess.check_output([compiler, "run", "--bc", probe], cwd=directory, env=env, text=True)
        if mask.strip() != "3":
            raise ValueError(f"Packaged libcurl must provide HTTP/2 and HTTP/3, got protocol mask {mask.strip()!r}")


def checksum(artifact):
    artifact.with_name(artifact.name + ".sha256").write_text(
        f"{digest(artifact)}  {artifact.name}\n", encoding="ascii", newline="\n"
    )


def verify_checksum(artifact):
    parts = artifact.with_name(artifact.name + ".sha256").read_text(encoding="ascii").split(maxsplit=1)
    if len(parts) != 2 or parts[1].strip() != artifact.name or parts[0].lower() != digest(artifact):
        raise ValueError(f"SDK archive failed SHA-256 verification: {artifact}")


def sdk_archive(target, args):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tezz-sdk-", dir=target.parent) as directory:
        work = Path(directory).resolve()
        payload = work / "sdk"
        stage_payload(payload, args.native_dir, args.platform, args.arch, args.dependency_dir,
                      args.curl_library, args.curl_notices, args.openssl_license)
        archive = work / target.name

        def archive_mode(item):
            if args.platform == "macos" and item.name in ("sdk/bin/tezz", "sdk/bin/tezzc", "sdk/bin/tezz_lsp"):
                item.mode |= 0o111
            return item

        with tarfile.open(archive, "w:gz") as stream:
            stream.add(payload, arcname=payload.name, filter=archive_mode)
        checksum(archive)
        archive.replace(target)
        archive.with_name(archive.name + ".sha256").replace(target.with_name(target.name + ".sha256"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stage", "linux-archive", "macos-archive"))
    parser.add_argument("--platform", choices=BINARIES, required=True)
    parser.add_argument("--arch", choices=("x86", "x64", "arm64"), required=True)
    parser.add_argument("--native-dir", type=Path, required=True)
    parser.add_argument("--dependency-dir", type=Path, action="append", default=[])
    parser.add_argument("--curl-library", type=Path, help="bundle a native HTTP/2 and HTTP/3 libcurl")
    parser.add_argument("--curl-notices", type=Path, help="directory of libcurl and its embedded dependencies' licenses")
    parser.add_argument("--openssl-license", type=Path, help="OpenSSL license for a macOS SDK archive")
    parser.add_argument("--network-meter", action="store_true", help="build the Windows Network Meter in the staged SDK")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.arch not in ARCHITECTURES[args.platform].values():
        parser.error(f"unsupported SDK architecture for {args.platform}: {args.arch}")
    if args.network_meter and (args.platform != "windows" or args.mode != "stage"):
        parser.error("--network-meter requires Windows SDK staging")
    if bool(args.curl_library) != bool(args.curl_notices):
        parser.error("--curl-library and --curl-notices must be supplied together")
    if args.platform == "macos":
        if args.dependency_dir or args.curl_library:
            parser.error("macOS SDK staging requires statically linked OpenSSL and system dylibs")
        if not args.openssl_license:
            parser.error("macOS SDK staging requires --openssl-license")
    elif args.openssl_license:
        parser.error("--openssl-license applies to macOS SDK staging")
    if args.mode != "stage":
        if args.mode != f"{args.platform}-archive":
            parser.error(f"{args.mode} requires --platform {args.mode.removesuffix('-archive')}")
        sdk_archive(args.output.resolve(), args)
    else:
        stage_payload(args.output.resolve(), args.native_dir, args.platform, args.arch, args.dependency_dir,
                      args.curl_library, args.curl_notices, args.openssl_license, args.network_meter)
    print(f"Verified SDK payload for {args.platform}-{args.arch}: {args.output}")


if __name__ == "__main__":
    main()
