"""Verify a fresh release SDK, its matching native libraries and both CLI names."""

import argparse
import io
import json
import os
import platform as host_platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/release"))
from sdk_payload import (
    BINARIES, CURL_LIBRARY, DEPENDENCIES, LAUNCHERS, LSP_PROTOCOL, MANIFEST,
    check_client_provider, verify_checksum, verify_payload,
)

NET = ROOT / "TEZZ/tests/regression/net"


def msi(action, artifact, out, *properties):
    log = out / f"msi-{action}.log"
    args = ["msiexec.exe", f"/{action}", str(artifact), "/qn", "/norestart", "/l*v", str(log)]
    command = subprocess.list2cmdline(args)
    for name, value in properties:
        command += f' {name}="{value}"'
    completed = subprocess.run(command, timeout=120)
    if completed.returncode:
        raise RuntimeError(f"Windows Installer exited with {completed.returncode}; see {log}")


def environment(install):
    env = os.environ.copy()
    for name in ("TEZZ_HOME", "TEZZ_SDK_ROOT", "TEZZ_SDK_DIR", "TEZZ_LIB_PATH", "TEZZC",
                 "TN_OPENSSL_DIR", "TN_LIBCURL_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD",
                 "DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES"):
        env.pop(name, None)
    entries = env.get("PATH", "").split(os.pathsep)
    system = [item for item in entries if "tezz" not in item.lower() and item]
    env["PATH"] = os.pathsep.join([str(install / "bin"), *system])
    return env


def run(command, scratch, env, timeout=180):
    subprocess.run(command, check=True, cwd=scratch, env=env, timeout=timeout)


def verify_msi_environment(install):
    import winreg

    key = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as registry:
        path, _ = winreg.QueryValueEx(registry, "Path")
        sdk_root, _ = winreg.QueryValueEx(registry, "TEZZ_SDK_ROOT")
    folders = [Path(item.strip('"')) for item in path.split(";") if item]
    if install / "bin" not in folders or Path(sdk_root) != install:
        raise ValueError("The MSI did not register its bin directory and SDK root")


def verify_linux_linkage(install, env):
    for name in ("tezzc", "libtnrt-native.so", "libtezzhttp.so"):
        library = install / "bin" / name
        resolved = subprocess.check_output(["ldd", library], env=env, text=True)
        if "not found" in resolved:
            raise ValueError(f"Missing SDK dependencies for {library}:\n{resolved}")
        for dependency in DEPENDENCIES["linux"]:
            lines = [line.strip() for line in resolved.splitlines() if line.split()[:1] == [dependency]]
            for line in lines:
                path = line.partition(" => ")[2].rsplit(" (", 1)[0]
                if Path(path).parent != library.parent:
                    raise ValueError(f"{name} used {path} instead of its packaged {dependency}")


def exercise_macos(install, scratch, env):
    bin_dir = install / "bin"
    probe = scratch / "args-probe.tn"
    probe.write_text(
        'fn main() -> int:\n'
        '  if args_count() != 2: ret 1\n'
        '  if strcmp(arg(0), "argument with spaces") != 0: ret 2\n'
        '  if len(arg(1)) != 0: ret 3\n'
        '  ret 0\n',
        encoding="utf-8",
    )
    for name in ("tezzc", "tezz"):
        launcher = bin_dir / name
        location = shutil.which(name, path=env["PATH"])
        if not location or Path(location).resolve() != launcher:
            raise ValueError(f"{name} does not resolve to the installed SDK")
        run([launcher, "--version"], scratch, env)
        run([launcher, "run", probe, "--", "argument with spaces", ""], scratch, env)

    def frame(method, identifier=None, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if identifier is not None:
            message["id"] = identifier
        if params is not None:
            message["params"] = params
        body = json.dumps(message).encode("utf-8")
        return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body

    traffic = (frame("initialize", 1, {"capabilities": {}}) +
               frame("initialized", params={}) + frame("shutdown", 2) + frame("exit"))
    replies = subprocess.run([bin_dir / "tezz_lsp"], cwd=scratch, env=env, input=traffic,
                             capture_output=True, timeout=30, check=True)
    responses = {}
    stream = io.BytesIO(replies.stdout)
    while line := stream.readline():
        name, value = line.strip().split(b":", 1)
        if name.lower() != b"content-length" or stream.readline() != b"\r\n":
            raise ValueError(f"Invalid installed language server framing: {replies.stdout!r}")
        reply = json.loads(stream.read(int(value)))
        if "id" in reply:
            responses[reply["id"]] = reply
    if ("capabilities" not in responses.get(1, {}).get("result", {}) or
            "result" not in responses.get(2, {}) or responses[2]["result"] is not None):
        raise ValueError(f"Installed language server initialize/shutdown failed: {responses!r}")

    executable = scratch / "linked-runtime"
    run(["xcrun", "clang", "-DTN_NATIVE_X64_ABI=1", "-I", ROOT / "TEZZC/include",
         ROOT / "TEZZ/tests/conformance/native/macos_sdk_runtime.c",
         bin_dir / "libtnrt-native.dylib", bin_dir / "libtzcpu-native.dylib",
         "-Xlinker", "-rpath", "-Xlinker", bin_dir, "-o", executable], scratch, env)
    run([executable, "argument with spaces", ""], scratch, env)
    print("PASS macOS CLI, language server and dynamically linked runtime", flush=True)


def exercise(install, scratch, out, platform, arch, revision, require_http3_client=False):
    manifest = verify_payload(install, platform, arch)
    if revision and (manifest["compiler_revision"] != revision or manifest.get("compiler_worktree_dirty")):
        raise ValueError("Installed SDK requires a clean build from the requested TEZZC commit")
    env = environment(install)
    if manifest.get("lsp_protocol") == LSP_PROTOCOL:
        run([sys.executable, Path(__file__).with_name("check_lsp.py").resolve(), "--sdk", install], scratch, env)
    if platform == "macos":
        if require_http3_client:
            raise ValueError("The macOS SDK archive does not bundle an HTTP/3 provider")
        exercise_macos(install, scratch, env)
        print(f"PASS installed macOS-{arch} SDK {manifest['version']} ({manifest['compiler_revision']})")
        return
    compiler = install / "bin" / BINARIES[platform][0]
    tezz = install / "bin" / LAUNCHERS[platform]
    if platform == "linux":
        verify_linux_linkage(install, env)
    bundled_client = (install / "bin" / CURL_LIBRARY[platform]).is_file()
    if require_http3_client and not bundled_client:
        raise ValueError("This SDK must include the HTTP/3 client provider")
    if bundled_client:
        check_client_provider(install, compiler, platform, env)
    probe = scratch / "probe.tn"
    listeners = 0 if arch == "x86" else 7
    probe.write_text(
        f'import "net"\n\nfn main() -> int:\n  if net.http_listener_protocols() != {listeners}: ret 1\n  ret 0\n',
        encoding="utf-8",
    )
    for launcher in (compiler, tezz):
        if platform == "windows":
            locations = subprocess.check_output(["where.exe", launcher.name], cwd=scratch, env=env, text=True)
            located = locations.splitlines()[0]
        else:
            located = shutil.which(launcher.name, path=env["PATH"])
        if located is None or Path(located).resolve() != launcher.resolve():
            raise ValueError(f"{launcher.name} does not resolve to the installed SDK")
        run([launcher, "run", probe], scratch, env)
    if platform == "linux":
        # The first build leaves runtime sidecars in the project directory.
        # Rebuilding there must leave both native programs runnable.
        first = scratch / "probe-first"
        second = scratch / "probe-second"
        for program in (first, second):
            run([compiler, "buildexe", probe, program, "--verify"], scratch, env)
        for program in (first, second):
            run([program], scratch, env)
    fixture = scratch / "http_listener.tn"
    shutil.copyfile(NET / "support/http_listener.tn", fixture)
    run([sys.executable, NET / "check_serve.py", "--compiler", compiler,
         "--out", out / "serve", "--sdk", install, "--launcher", tezz], scratch, env)
    if arch == "x86":
        print(f"PASS installed Windows x86 SDK {manifest['version']} ({manifest['compiler_revision']})")
        return
    run([sys.executable, NET / "check_http_listeners.py", "--compiler", compiler,
         "--out", out / "http-listeners", "--sdk", install, "--fixture", fixture, "--launcher", tezz], scratch, env)
    if "lib/net/http1.tn" in manifest["files"]:
        stream = scratch / "http1_stream.tn"
        shutil.copyfile(NET / "support/http1_stream.tn", stream)
        run([sys.executable, NET / "check_http1_stream.py", "--compiler", compiler,
             "--out", out / "http1-stream", "--sdk", install, "--fixture", stream], scratch, env)
        module = (install / "lib/net/http1.tn").read_text(encoding="utf-8")
        if "fn stream_connect_tls(" in module:
            tls_fixture = scratch / "http1_tls.tn"
            shutil.copyfile(NET / "support/http1_tls.tn", tls_fixture)
            run([sys.executable, NET / "check_http1_tls.py", "--compiler", compiler,
                 "--out", out / "http1-tls", "--sdk", install, "--fixture", tls_fixture], scratch, env)
    if "lib/net/http_stream.tn" in manifest["files"]:
        module = (install / "lib/net/http_stream.tn").read_text(encoding="utf-8")
        for name, feature in (("http_response_stream", "respond"), ("http_request_stream", "open"),
                              ("websocket_stream", "open_websocket")):
            if f"fn {feature}(" not in module:
                continue
            stream_fixture = scratch / f"{name}.tn"
            shutil.copyfile(NET / "support" / stream_fixture.name, stream_fixture)
            run([sys.executable, NET / f"check_{name}.py", "--compiler", compiler,
                 "--out", out / name, "--sdk", install, "--fixture", stream_fixture], scratch, env)
    if "lib/net/websocket_client.tn" in manifest["files"]:
        websocket = scratch / "websocket_client_versioned.tn"
        shutil.copyfile(NET / "support/websocket_client_versioned.tn", websocket)
        run([sys.executable, NET / "check_websocket_client_versioned.py", "--compiler", compiler,
             "--out", out / "websocket-client", "--sdk", install, "--fixture", websocket], scratch, env)
    if bundled_client:
        client = scratch / "versioned_client.tn"
        shutil.copyfile(NET / "support/versioned_client.tn", client)
        run([sys.executable, NET / "check_http_versions.py", "--compiler", compiler,
             "--out", out / "http-client", "--sdk", install, "--fixture", client, "--require-bundled"],
            scratch, env)
        if "lib/net/http_client_stream.tn" in manifest["files"]:
            stream = scratch / "http_client_stream.tn"
            shutil.copyfile(NET / "support/http_client_stream.tn", stream)
            run([sys.executable, NET / "check_http_client_stream.py", "--compiler", compiler,
                 "--out", out / "http-client-stream", "--sdk", install, "--fixture", stream], scratch, env)
    print(f"PASS installed {platform}-{arch} SDK {manifest['version']} ({manifest['compiler_revision']})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arch", choices=("x86", "x64", "arm64"), required=True)
    parser.add_argument("--revision")
    parser.add_argument("--require-http3-client", action="store_true", help="require the bundled HTTP/2 and HTTP/3 client")
    parser.add_argument("--install-msi", action="store_true", help="Install and uninstall the product on an isolated Windows runner")
    args = parser.parse_args()
    artifact, out = args.package.resolve(), args.out.resolve()
    if args.arch == "x86" and artifact.suffix.lower() != ".msi":
        parser.error("the x86 SDK is distributed as a Windows MSI")
    out.mkdir(parents=True, exist_ok=True)
    verify_checksum(artifact)
    with tempfile.TemporaryDirectory(prefix="tezz-sdk-clean-") as temporary:
        scratch = Path(temporary).resolve()
        install = scratch / "SDK with spaces"
        if artifact.suffix.lower() == ".msi":
            if args.install_msi:
                msi("i", artifact, out, ("INSTALLFOLDER", install))
                try:
                    verify_msi_environment(install)
                    exercise(install, scratch, out, "windows", args.arch, args.revision, args.require_http3_client)
                finally:
                    msi("x", artifact, out)
            else:
                msi("a", artifact, out, ("TARGETDIR", install))
                roots = list(install.rglob(MANIFEST))
                if len(roots) != 1:
                    raise ValueError(f"Expected one SDK manifest in the MSI payload, found {len(roots)}")
                exercise(roots[0].parent, scratch, out, "windows", args.arch, args.revision, args.require_http3_client)
        else:
            platform = "macos" if sys.platform == "darwin" else "linux"
            if platform == "macos":
                host_arch = {"x86_64": "x64", "arm64": "arm64"}.get(host_platform.machine())
                if host_arch != args.arch:
                    parser.error(f"macOS SDK execution requires a matching {args.arch} runner")
            with tarfile.open(artifact, "r:gz") as stream:
                stream.extractall(install, filter="data")
            exercise(install / "sdk", scratch, out, platform, args.arch, args.revision, args.require_http3_client)


if __name__ == "__main__":
    main()
