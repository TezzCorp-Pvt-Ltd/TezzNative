"""Verify executable targets and their runtime-import boundaries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile


def verify_native_cli(launcher):
    repo = Path(__file__).resolve().parents[3]
    version = json.loads((repo / 'version.json').read_text(encoding='utf-8'))['version']
    env = dict(os.environ, TEZZ_SDK_ROOT=str(repo / 'missing-sdk'))
    with tempfile.TemporaryDirectory(prefix='tezz CLI ') as temp:
        cwd = Path(temp)

        def command(*words, stdin='', expected=0):
            result = subprocess.run([launcher, *words], cwd=cwd, env=env, input=stdin,
                                    capture_output=True, text=True, timeout=30)
            if result.returncode != expected or result.stderr:
                raise AssertionError((words, result.returncode, result.stdout, result.stderr))
            return result.stdout

        assert command('--launcher-capabilities').strip() == 'tezz-native-cli-v1'
        assert command('--version').strip() == f'tezz {version}'
        assert 'templates:' in command('init', '--help')
        assert 'run <file.tn>' in command('--help')

        source = cwd / 'program name.tn'
        source.write_text('fn main() -> int:\n  ret 0\n', encoding='utf-8')
        assert command('lint', source).startswith('OK: ')
        source.write_text('fn main() -> int:\n  say arg(0)\n  ret 7\n', encoding='utf-8')
        assert command('run', '--bc', source, '--', 'hello world', expected=7).strip() == 'hello world'
        assert command('run', '--bc', source.name, '--', 'relative file', expected=7).strip() == 'relative file'
        assert command(source, '--bc', '--', 'hello world', expected=7).strip() == 'hello world'

        output = command('repl', stdin='.state\n1 + 2\n.reset\n.quit\n')
        assert 'state_bytes=0' in output and 'tezz> 3\n' in output and 'state reset' in output, output
        assert output.count('TezzNative REPL') == 1, output
        assert command('repl', stdin='.quit\n').endswith('tezz> ')
        assert 'mode: simple' in command('repl', '--mode=simple', stdin='.quit\n')

        (cwd / 'tezz.mod').write_text('name = diagnostics\nmodule_root = lib\ndep.std = 1.0.0\n', encoding='utf-8')
        library = cwd / 'lib'
        library.mkdir()
        prelude = library / 'std.tn'
        prelude.write_text('this is invalid\n', encoding='utf-8')
        source.write_text('fn main() -> int:\n  let number = 1\n  ret number - 1\n', encoding='utf-8')
        for subcommand in ('check', 'lint'):
            assert command(subcommand, source).startswith('OK: ')

        source.write_text('import "std"\nfn main() -> int:\n  ret 0\n', encoding='utf-8')
        invalid = subprocess.run([launcher, 'check', source], cwd=cwd, env=env,
                                 capture_output=True, text=True, timeout=30)
        assert invalid.returncode == 1 and 'std.tn' in invalid.stderr, invalid

        prelude.write_text('typedef int PreludeCount\nenum Example:\n  IMPORTED_VALUE = 3\n', encoding='utf-8')
        for expression in ('IMPORTED_VALUE - 3', '(PreludeCount) 0'):
            source.write_text(f'fn main() -> int:\n  ret {expression}\n', encoding='utf-8')
            assert command('check', source).startswith('OK: ')

        prelude.write_text('fn announce() -> int:\n  say "legacy startup"\n  ret 0\n'
                           'let startup:int = announce()\n', encoding='utf-8')
        source.write_text('fn main() -> int:\n  say "program"\n  ret 0\n', encoding='utf-8')
        assert command('run', '--bc', source).splitlines() == ['legacy startup', 'program']
        prelude.write_text('// tezz-implicit-prelude: on-demand-v1\n' + prelude.read_text(encoding='utf-8'),
                           encoding='utf-8')
        for mode in ('--bc', '--native'):
            assert command('run', mode, source).splitlines() == ['program']
        source.write_text('import "std"\nfn main() -> int:\n  say "program"\n  ret 0\n', encoding='utf-8')
        assert command('run', '--bc', source).splitlines() == ['legacy startup', 'program']

        manifest = cwd / 'tezz.mod'
        lock = cwd / 'tezz.lock'
        manifest.write_text('name = explicit\nmodule_root = lib\ndep.leaf = 1.0.0\n', encoding='utf-8')
        lock.write_text('leaf@1.0.0 https://example.invalid/leaf.tn\n', encoding='utf-8')
        (library / 'leaf.tn').write_text('fn announce() -> int:\n  say "leaf startup"\n  ret 0\n'
                                         'let startup:int = announce()\n'
                                         'fn status() -> int:\n  ret startup\n', encoding='utf-8')
        source.write_text('import "leaf"\nfn main() -> int:\n  say "program"\n  ret leaf.status()\n', encoding='utf-8')
        for subcommand in ('check', 'lint'):
            assert command(subcommand, source).startswith('OK: ')
        for mode in ('--bc', '--native', '--ir'):
            assert command('run', mode, source).splitlines() == ['leaf startup', 'program']

        nested = cwd / 'src' / 'nested'
        nested.mkdir(parents=True)
        entry = nested / 'entry.tn'
        entry.write_text(source.read_text(encoding='utf-8'), encoding='utf-8')
        relative = subprocess.run([launcher, 'run', '--bc', entry.name], cwd=nested, env=env,
                                  capture_output=True, text=True, timeout=30)
        assert relative.returncode == 0 and relative.stdout.splitlines() == ['leaf startup', 'program'], relative

        lock.write_text('leaf@2.0.0 https://example.invalid/leaf.tn\n', encoding='utf-8')
        refused = subprocess.run([launcher, 'check', entry.name], cwd=nested, env=env,
                                 capture_output=True, text=True, timeout=30)
        assert refused.returncode == 1 and 'missing leaf@1.0.0 in tezz.lock' in refused.stderr, refused


def verify_sdk_imports(compiler, sdk, scratch, env):
    manifest = sdk / "tezz.mod"
    if not manifest.is_file():
        manifest = sdk.parent / "tezz.mod"
    versions = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        key, _, version = line.partition("=")
        if key.startswith("dep."):
            versions[key[4:].strip()] = version.strip()

    # Hosted checking rejects legacy facades and needs an explicit target for
    # board and freestanding modules.
    targets = {"arduino.uno": "arduino-uno", "hardware": "arduino-uno", "raspi.pi3": "raspi3b"}
    unavailable = {"arduino", "kernel", "raspi"}
    library = sdk / "lib"
    names = [".".join(path.relative_to(library).with_suffix("").parts)
             for path in sorted(library.rglob("*.tn"))]
    if not names:
        raise AssertionError(f"No SDK modules in {library}")

    def check_import(name):
        project = scratch / name
        project.mkdir(parents=True)
        package = name.split(".")[0]
        (project / "tezz.mod").write_text(
            f"name = audit\nmodule_root = lib\ndep.{package} = {versions.get(package, '0.1.0')}\n",
            encoding="utf-8",
        )
        (project / "entry.tn").write_text(
            f'import "{name}"\n\nfn main() -> int:\n  ret 0\n', encoding="utf-8"
        )
        flags = ["--target", targets[name], "--freestanding"] if name in targets else []
        result = subprocess.run([compiler, "check", "entry.tn", *flags], cwd=project, env=env,
                                capture_output=True, text=True, timeout=30)
        if name in unavailable:
            if result.returncode != 1 or f"module '{name}' is unavailable" not in result.stderr:
                raise AssertionError(f"Unexpected legacy facade result for {name}: {result}")
        elif result.returncode != 0:
            raise AssertionError(f"Isolated import failed for {name}: {result}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check_import, names))
    print(f"PASS isolated SDK imports ({len(names) - len(unavailable) - len(targets)} hosted, "
          f"{len(targets)} freestanding, {len(unavailable)} legacy diagnostics)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--compiler", type=Path)
    options.add_argument("--launcher", type=Path)
    args = parser.parse_args()
    if args.launcher:
        verify_native_cli(args.launcher.absolute())
        return
    root = Path(__file__).resolve().parents[2]
    source = root / "tests/regression/async/async_fn_await.tn"
    unsigned64_source = root / "tests/regression/floats/unsigned64_arithmetic.tn"
    hlsl_source = root / "tests/regression/codegen/support/hlsl_iterable_unsupported.tn"
    compiler = args.compiler.resolve()
    windows = os.name == "nt"
    macos = sys.platform == "darwin"
    arm64_compiler = False
    host_run_gate = sys.platform.startswith("linux") and platform.machine() in ("x86_64", "aarch64")
    if windows:
        with compiler.open("rb") as image:
            image.seek(0x3c)
            image.seek(struct.unpack("<I", image.read(4))[0])
            machine = image.read(6)
            arm64_compiler = machine == b"PE\0\0\x64\xaa"
            host_run_gate = arm64_compiler or machine == b"PE\0\0\x64\x86"
    env = os.environ.copy()
    env["TEZZ_SDK_ROOT"] = str(root)
    env["TEZZ_SDK_DIR"] = str(root)
    env.pop("TEZZ_MACOS_CC", None)
    env.pop("TEZZ_MACOS_RUNTIME_DIR", None)

    for command in ([], ["--help"], ["-h"], ["help"]):
        result = subprocess.run([str(compiler), *command], env=env, capture_output=True,
                                text=True, timeout=10)
        if result.returncode or "tezzc usage:" not in result.stdout + result.stderr:
            raise AssertionError(f"CLI help failed for {command}: exit={result.returncode}")
    incomplete = subprocess.run([str(compiler), "run"], env=env, capture_output=True,
                                text=True, timeout=10)
    if incomplete.returncode != 1:
        raise AssertionError(f"CLI accepted an incomplete run: exit={incomplete.returncode}")
    print("PASS CLI help exits successfully and incomplete commands fail", flush=True)

    with tempfile.TemporaryDirectory(prefix="tezz-backend-gates-") as temporary:
        output_dir = Path(temporary)

        checkout = output_dir / "sdk"
        canonical = checkout / "TEZZ" / "lib"
        (canonical / "sdkprobe").mkdir(parents=True)
        (canonical / "probe_types.tn").write_text(
            'struct LibAuditPayload:\n  value:int\n\n'
            'fn width<T>() -> int:\n  ret sizeof(T)\n', encoding="utf-8"
        )
        (canonical / "sdkprobe" / "entry.tn").write_text(
            'import "probe_types"\n\nfn width() -> int:\n'
            '  ret probe_types.width<LibAuditPayload>()\n', encoding="utf-8"
        )
        stale = checkout / "lib" / "sdkprobe"
        stale.mkdir(parents=True)
        (stale / "entry.tn").write_text("stale checkout copy\n", encoding="utf-8")
        project = output_dir / "project"
        project.mkdir()
        (project / "tezz.mod").write_text(
            "name = audit\nmodule_root = lib\ndep.sdkprobe = 1.0.0\n", encoding="utf-8"
        )
        probe = project / "entry.tn"
        probe.write_text(
            'import "sdkprobe.entry"\n\nfn main() -> int:\n'
            '  say sdkprobe.entry.width()\n  ret 0\n', encoding="utf-8"
        )
        for sdk_root in (checkout, checkout / "TEZZ"):
            probe_env = dict(env, TEZZ_SDK_ROOT=str(sdk_root), TEZZ_SDK_DIR=str(sdk_root))
            result = subprocess.run([compiler, "run", "--bc", probe], cwd=project, env=probe_env,
                                    capture_output=True, text=True, timeout=30)
            if result.returncode != 0 or result.stdout.strip() != "8":
                raise AssertionError(f"SDK submodule import failed for {sdk_root}: {result}")
        print("PASS SDK source and installed layouts resolve isolated submodule imports", flush=True)

        if host_run_gate:
            verify_sdk_imports(compiler, root, output_dir / "sdk-imports", env)

            gui_probe = output_dir / "gui_caps.tn"
            gui_probe.write_text(
                'import "gui_win"\nimport "tzgui"\n\nfn main() -> int:\n  caps:TzGuiCaps\n'
                '  if gui_win.fb_pump_events() != 0:\n    ret 2\n'
                '  unsafe:\n    if tzgui.detect_caps(&caps) != 0:\n      ret 1\n'
                '  say caps.windowing\n  ret 0\n', encoding="utf-8"
            )
            for mode in ("--bc", "--native"):
                result = subprocess.run([compiler, "run", mode, gui_probe], cwd=output_dir,
                                        env=env, capture_output=True, text=True, timeout=60)
                if result.returncode != 0 or result.stdout.strip() != str(int(windows)):
                    raise AssertionError(f"Hosted GUI capability query failed for {mode}: {result}")
            print("PASS GUI capability query and event pump run without opening a window", flush=True)

            run_source = output_dir / "native run.tn"
            run_source.write_text(
                'import "time"\n\nfn main() -> int:\n'
                '  if time.monotonic_ns() < 0:\n    ret 1\n'
                '  time.sleep(1)\n  say args_count()\n'
                '  let i = 0\n  while i < args_count():\n    say arg(i)\n    i += 1\n'
                '  ret 17\n', encoding="utf-8"
            )
            app_args = ["two words", 'escaped"quote', "trailing slash\\", ""]
            command = [str(compiler), "run", "--native", str(run_source), "--", *app_args]
            with ThreadPoolExecutor(max_workers=3) as pool:
                children = [
                    pool.submit(subprocess.run, command, cwd=output_dir, env=env,
                                capture_output=True, text=True, timeout=60)
                    for _ in range(3)
                ]
                for child in children:
                    result = child.result()
                    if result.returncode != 17 or result.stdout.splitlines() != ["4", *app_args]:
                        raise AssertionError(
                            f"Concurrent native run lost arguments or exit status:\n"
                            f"exit={result.returncode}\n{result.stdout}{result.stderr}"
                        )
            if list((output_dir / "build").glob("tezz-run-*")):
                raise AssertionError("Native run left a temporary executable or staged libraries")
            print("PASS concurrent native runs preserve arguments and exit status", flush=True)

        def build_verified(target, fixture, output):
            command = [str(compiler), "buildexe", str(fixture), str(output), "--target", target, "--verify"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            if result.returncode or not output.is_file() or "VERIFY:" not in result.stdout:
                raise AssertionError(f"{target} build/verify failed for {fixture}:\n{result.stdout}{result.stderr}")

        def run_executable(output):
            result = subprocess.run([str(output)], env=env, capture_output=True, text=True, timeout=60)
            if result.returncode:
                raise AssertionError(
                    f"{output.name} exited with {result.returncode}:\n{result.stdout}{result.stderr}"
                )

        hlsl_output = output_dir / "hlsl-unsupported.hlsl"
        command = [str(compiler), "buildir", str(hlsl_source), str(hlsl_output), "--target", "hlsl", "--experimental-gpu"]
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
        diagnostic = result.stdout + result.stderr
        expected = f"{hlsl_source}:3:3: tezzc error: for-in array iteration is not supported by the HLSL backend"
        if result.returncode == 0 or hlsl_output.exists() or expected not in diagnostic or "    for value in values:" not in diagnostic or "    ^" not in diagnostic:
            raise AssertionError(
                "HLSL unsupported construct did not produce a source-located diagnostic before output emission:\n"
                f"exit={result.returncode} output_exists={hlsl_output.exists()}\n{diagnostic}"
            )
        print("PASS HLSL unsupported construct reports its source location and emits no artifact", flush=True)

        restricted = ("x86",) if macos else ("x86", "macos", "macos-arm64")
        for target in restricted:
            output = output_dir / (target + ".bin")
            command = [str(compiler), "buildexe", str(source), str(output), "--target", target]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            diagnostic = result.stdout + result.stderr
            expected = ("x86 hosted ABI is unavailable" if windows and target == "x86"
                        else "requires native runtime imports")
            if result.returncode == 0 or output.exists() or expected not in diagnostic:
                raise AssertionError(
                    f"{target} did not fail before emission:\n"
                    f"exit={result.returncode} output_exists={output.exists()}\n{diagnostic}"
                )
            print(f"PASS target={target} rejected runtime imports before emission", flush=True)

        # SDK library sources are compiled without the automatic hosted prelude.
        bare_dir = output_dir / "lib"
        bare_dir.mkdir()
        smoke_targets = (
            ("macos", 0x01000007, output_dir),
            ("macos-arm64", 0x0100000C, bare_dir),
        )
        if macos:
            machine = platform.machine()
            smoke_targets = tuple(row for row in smoke_targets
                                  if row[0] == ("macos-arm64" if machine == "arm64" else "macos"))
        for target, cpu, source_dir in smoke_targets:
            smoke_source = source_dir / "macho-smoke.tn"
            smoke_source.write_text("fn main() -> int:\n  ret 0\n", encoding="utf-8")
            output = output_dir / (target + "-smoke")
            build_verified(target, smoke_source, output)
            magic, machine, _, file_type = struct.unpack_from("<IIII", output.read_bytes())
            if (magic, machine, file_type) != (0xFEEDFACF, cpu, 2):
                raise AssertionError(f"{target} did not emit the expected Mach-O executable type")
            print(f"PASS target={target} verified Mach-O format and architecture (cross-emission)", flush=True)

        if windows:
            output = output_dir / "x86-unsigned64.exe"
            build_verified("x86", unsigned64_source, output)
            image = output.read_bytes()
            header_offset, = struct.unpack_from("<I", image, 0x3c)
            if image[header_offset:header_offset + 6] != b"PE\0\0\x4c\x01":
                raise AssertionError("Expected an x86 PE executable")
            run_executable(output)
            print("PASS target=x86 verified and executed 64-bit integer arithmetic", flush=True)
        else:
            print("SKIP x86 unsigned 64-bit emitter check; PE emitter is Windows-only", flush=True)

        if arm64_compiler:
            output = output_dir / "windows-arm64-async.exe"
            build_verified("arm64", source, output)
            run_executable(output)
            print("PASS target=windows-arm64 verified and executed async with shared runtime imports", flush=True)
        else:
            print("SKIP Windows ARM64 executable check; requires an ARM64 compiler and its matching runtime", flush=True)

    passes = 2 + len(restricted) + len(smoke_targets) + windows + arm64_compiler + host_run_gate
    print(f"BACKEND_GATE_SUMMARY pass={passes} skip={10 - passes} fail=0", flush=True)


if __name__ == "__main__":
    main()
