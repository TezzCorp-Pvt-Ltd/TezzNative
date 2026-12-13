"""Verify a fresh release SDK, its matching native libraries and both CLI names."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import platform as host_platform
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from threading import Thread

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
        try:
            sdk_root, _ = winreg.QueryValueEx(registry, "TEZZ_SDK_ROOT")
        except FileNotFoundError:
            sdk_root = None
    folders = [Path(item.strip('"')) for item in path.split(";") if item]
    if install / "bin" not in folders or (sdk_root and Path(sdk_root) == install):
        raise ValueError("The MSI must register its bin directory without setting an SDK override")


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


def exercise_backend_values(compiler, scratch, env):
    """Compare the actual output and process status across all three backends."""
    probe = scratch / "backend_values.tn"
    shutil.copyfile(ROOT / "TEZZ/tests/conformance/dx/backend_values.tn", probe)
    expected = ["13", "0", "-1", "-4294967296", "4294967295",
                "-9223372036854775808", "9223372036854775807"]
    for mode in ("--bc", "--ir", "--native"):
        result = subprocess.run([compiler, "run", mode, probe], cwd=scratch,
                                env=env, capture_output=True, text=True, timeout=60)
        if result.returncode != 17 or result.stdout.splitlines() != expected:
            raise AssertionError((mode, result.returncode, result.stdout, result.stderr))


def exercise_shared_sdk(install, scratch, env, suffix):
    """Use the installed SDK from two fresh projects, with a private user cache."""
    launcher = install / "bin" / ("tezz" + suffix)
    compiler = launcher.with_name("tezzc" + suffix)
    exercise_backend_values(compiler, scratch, env)
    cache = scratch / "user cache"
    env = dict(env, TEZZ_PACKAGE_CACHE=str(cache), TEZZ_BUILD_CACHE="1", TEZZ_BUILD_CACHE_TRACE="1")
    version = json.loads((install / "version.json").read_text(encoding="utf-8"))["version"]

    def command(binary, *args, cwd=scratch, expected=0, custom_env=env):
        result = subprocess.run([binary, *args], cwd=cwd, env=custom_env, capture_output=True,
                                text=True, timeout=60)
        if result.returncode != expected:
            raise AssertionError((args, result))
        return result

    for flag in ("version", "--version", "-V"):
        reported = command(compiler, flag)
        assert reported.stdout.strip() == f"tezzc {version}", (flag, reported)

    command(launcher, "init", "first")
    command(launcher, "init", "second")
    first, second = scratch / "first", scratch / "second"
    manifest = first / "tezz.mod"
    original = manifest.read_text(encoding="utf-8")
    assert f"sdk_version = {version}" in original
    assert (first / "tezz.lock").is_file() and not (first / "lib").exists()
    assert not (first / ".tezz").exists()
    program = ('import "str"\nimport "time"\nimport "localdata"\n'
               'fn main() -> int:\n  if time.monotonic_ns() < 0: ret 1\n'
               '  say str.str_count("alpha alpha", "alpha") + localdata.value()\n  ret 0\n')
    (first / "main.tn").write_text(program, encoding="utf-8")
    local = first / "lib"
    local.mkdir()
    stale = local / "str.tn"
    stale.write_text("intentional local shadow\n", encoding="utf-8")
    dependency = local / "localdata.tn"
    dependency.write_text("fn value() -> int:\n  ret 9\n", encoding="utf-8")
    for binary in (launcher, compiler):
        command(binary, "check", "main.tn", cwd=first)
        assert command(binary, "run", "--bc", "main.tn", cwd=first).stdout.strip() == "11"
    assert "also exists in the selected SDK" in command(launcher, "doctor", cwd=first).stdout
    manifest.write_text(original + "override.str = local\n", encoding="utf-8")
    assert "str.tn" in command(compiler, "check", "main.tn", cwd=first, expected=1).stderr
    command(launcher, "build", "main.tn", "--release", cwd=first, expected=1)
    manifest.write_text(original.replace(f"sdk_version = {version}", "sdk_version = 99999.0.0"),
                        encoding="utf-8")
    assert "selected SDK is" in command(launcher, "check", "main.tn", cwd=first, expected=1).stderr
    manifest.write_text(original, encoding="utf-8")
    assert stale.read_text(encoding="utf-8") == "intentional local shadow\n"

    build = ("build", "main.tn", "--release")
    assert "cache hit" not in command(launcher, *build, cwd=first).stderr
    assert "cache hit" in command(launcher, *build, cwd=first).stderr
    dependency.write_text("fn value() -> int:\n  ret 11\n", encoding="utf-8")
    assert "cache hit" not in command(launcher, *build, cwd=first).stderr
    runtime = first / "build" / ("tnrt.dll" if suffix else "libtnrt-native.so")
    runtime.unlink()
    assert "cache hit" in command(launcher, *build, cwd=first).stderr
    assert runtime.is_file()
    runtime_only = scratch / "runtime only"
    shutil.copytree(first / "build", runtime_only)
    assert not list(runtime_only.rglob("*.tn"))
    # Capture the very first invocation. On Windows a missing number can still
    # leave a newline and a successful process exit.
    output = command(runtime_only / ("main" + suffix), cwd=runtime_only,
                     custom_env=environment(runtime_only))
    assert output.stdout.splitlines() == ["13"], (output.stdout, output.stderr)

    def checksum(text):
        result = 5381
        for byte in text.encode("utf-8"):
            result = (result * 33 + byte) & 0x7fffffff
        return f"{result:08X}"

    origin = scratch / "package-origin"
    (origin / "fixturepkg").mkdir(parents=True)
    part = "fn size() -> int:\n  ret 17\n"
    facade = (f"// package-file fixturepkg/part.tn {checksum(part)}\n"
              'import "./fixturepkg/part.tn"\n'
              "fn status() -> int:\n  ret fixturepkg.part.size()\n")
    (origin / "fixturepkg.tn").write_text(facade, encoding="utf-8")
    (origin / "fixturepkg/part.tn").write_text(part, encoding="utf-8")
    requests = Counter()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=origin, **kwargs)

        def log_message(self, *_):
            pass

        def do_GET(self):
            requests[self.path] += 1
            super().do_GET()

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        serving = Thread(target=server.serve_forever)
        serving.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/fixturepkg.tn"
            add = ("add", "fixturepkg@0.1.0", url, checksum(facade))
            with ThreadPoolExecutor(max_workers=2) as workers:
                additions = [workers.submit(command, launcher, *add, cwd=first) for _ in range(2)]
                for addition in additions:
                    addition.result()
            command(launcher, *add, cwd=second)
            for directory in (first, second):
                (directory / "package.tn").write_text(
                    'import "fixturepkg"\nimport "fixturepkg.part"\n'
                    'fn main() -> int:\n  say fixturepkg.status() + fixturepkg.part.size()\n  ret 0\n',
                    encoding="utf-8",
                )
                assert command(launcher, "run", "--bc", "package.tn", cwd=directory).stdout.strip() == "34"
                command(launcher, "verify", cwd=directory)
            assert requests == {"/fixturepkg.tn": 1, "/fixturepkg/part.tn": 1}
        finally:
            server.shutdown()
            serving.join()
    assert not (second / "lib").exists()
    command(launcher, "remove", "fixturepkg", cwd=first)
    assert "dep.fixturepkg" not in manifest.read_text(encoding="utf-8")
    assert command(launcher, "run", "--bc", "package.tn", cwd=second).stdout.strip() == "34"
    command(launcher, "sync", cwd=second)
    cached = cache / "packages/fixturepkg/0.1.0" / checksum(facade) / "lib/fixturepkg/part.tn"
    cached.write_text("fn size() -> int:\n  ret 99\n", encoding="utf-8")
    assert "checksum mismatch" in command(compiler, "check", "package.tn", cwd=second, expected=1).stderr
    print("PASS installed SDK imports, overrides, native build cache, standalone release and shared packages",
          flush=True)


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
    project_area = scratch / "projects"
    project_area.mkdir()
    exercise_shared_sdk(install, project_area, env, ".exe" if platform == "windows" else "")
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
        source = scratch / "hosted-x86.tn"
        source.write_text(
            'import "gui_win"\n\n'
            'fn main() -> int:\n'
            '    unsafe:\n'
            '        speed:int = 0\n'
            '        if gui_win.fb_spring_step(4294967296, 4294967296, &speed, 180, 15, 4) != 4294967296: ret 1\n'
            '        if speed != 0 || gui_win.fb_is_open() != 0: ret 2\n'
            '        mem:*char = malloc(64)\n'
            '        if mem == 0: ret 3\n'
            '        mem[63] = 66\n'
            '        if mem[63] != 66: ret 4\n'
            '        free(mem)\n'
            '    ret 0\n',
            encoding="utf-8",
        )
        executable = scratch / "hosted-x86.exe"
        run([compiler, "buildexe", source, executable, "--windows-gui", "--verify"], scratch, env)
        image = executable.read_bytes()
        pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
        if (struct.unpack_from("<H", image, pe_offset + 4)[0] != 0x14C or
                struct.unpack_from("<H", image, pe_offset + 24 + 68)[0] != 2):
            raise ValueError("The hosted x86 smoke test expected a PE32 Windows GUI executable")
        if not (scratch / "tnrt.dll").is_file():
            raise ValueError("The hosted x86 build did not stage its native runtime")
        run([executable], scratch, env)
        print("PASS native x86 GUI subsystem, mixed runtime arguments and allocator", flush=True)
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
