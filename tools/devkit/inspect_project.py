"""Project diagnostics, source breakpoints and hosted execution timings."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

MAX_OUTPUT = 1024 * 1024


def run(cmd, cwd, env, on_line=None):
    """Drain output incrementally, bounding both noisy and silent programs."""
    lines = []
    remaining = MAX_OUTPUT
    with subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        timer = threading.Timer(60, child.kill)
        timer.start()
        try:
            while True:
                data = child.stdout.readline(remaining + 1)
                if not data:
                    break
                remaining -= len(data)
                if remaining < 0:
                    raise ValueError("program exceeded 1 MiB output limit")
                line = data.decode("utf-8", "replace").rstrip("\r\n")
                if not on_line or not on_line(line, child):
                    lines.append(line)
            status = child.wait()
            if not timer.is_alive():
                raise ValueError("program exceeded 60 second timeout")
            return status, lines
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()


def metadata(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError(f"expected a small project file at {path}")
    obj = json.loads(path.read_bytes())
    if not isinstance(obj, dict):
        raise ValueError(f"expected a project object at {path}")
    return obj


def diagnostic_defaults(src):
    spec = src.parent / "tezz.json"
    if not spec.exists():
        return {}
    project = metadata(spec)
    manifest = project.get("manifest")
    if project.get("target") != "tezzos-x86_64" or not isinstance(manifest, dict):
        raise ValueError("expected a TEZX project manifest")
    rights = manifest.get("rights")
    role = manifest.get("role")
    if role not in ("app", "service") or not isinstance(rights, list) or not all(
            isinstance(item, str) for item in rights):
        raise ValueError("invalid project role or rights")
    lock = src.parent / "tezz-dev.lock"
    template = metadata(lock).get("template") if lock.exists() else None
    providers = "threads,async"
    if role == "service":
        providers += ",package,notifications"
    elif template in ("window", "panel"):
        providers += ",package,window"
    return dict(services="1.1", role=role, providers=providers, rights=",".join(rights) or "none")


def diagnostics(args, cc, src, env):
    if args.target is None:
        project_main = src.name == "main.tn" and (src.parent / "tezz.json").exists()
        args.target = "tezzos-x86_64" if project_main else "native"
    defaults = diagnostic_defaults(src) if args.target == "tezzos-x86_64" else {}
    env["TEZZ_EDITOR_TARGET"] = args.target
    profile = {}
    for name in ("services", "role", "rights", "providers"):
        value = getattr(args, name)
        if value is None:
            value = defaults.get(name)
        if value is not None:
            if args.target == "native":
                raise ValueError("TEZX capabilities require --target tezzos-x86_64")
            env["TEZZ_EDITOR_" + name.upper()] = value
            profile[name] = value
    data = b""
    if args.stdin:
        data = sys.stdin.buffer.read(16 * MAX_OUTPUT + 1)
        if b"\0" in data or len(data) > 16 * MAX_OUTPUT:
            raise ValueError("invalid editor buffer or larger than 16 MiB")
        data = data.decode("utf-8-sig").encode("utf-8")
        data = src.name.encode("utf-8") + b"\0" + data + b"\0"
    proc = subprocess.run([cc, "editor-query", src.name, "check", "0", "-"],
                          cwd=src.parent, env=env, input=data, capture_output=True, timeout=60)
    entries = [json.loads(line) for line in proc.stdout.splitlines() if line]
    for entry in entries:
        entry["path"] = str((src.parent / entry["path"]).resolve())
    return dict(exit_code=proc.returncode, diagnostics=entries, target=args.target, profile=profile,
                coordinates="zero-based UTF-16", output=proc.stderr.decode("utf-8", "replace"))


def instrument(text, requested, watches, token, interactive):
    lines = text.splitlines(keepends=True)
    if not requested:
        main = next((i for i, s in enumerate(lines) if re.match(r"^fn\s+main\s*\(", s)), None)
        if main is None:
            raise ValueError("specify --break-line at an executable statement")
        requested = [next((n for n in range(main + 2, len(lines) + 1)
                           if lines[n-1].strip() and not lines[n-1].lstrip().startswith("//")), 0)]
    if any(not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", w) for w in watches):
        raise ValueError("watch must be a simple identifier")
    if len(watches) > 16 or len(requested) > 64:
        raise ValueError("limit is 16 watches and 64 breakpoints")
    sites = sorted(set(requested))
    for n in sites:
        if not 1 <= n <= len(lines):
            raise ValueError(f"breakpoint outside source at line {n}")
        line = lines[n-1]
        body = line.lstrip()
        indent = line[:len(line)-len(body)]
        if not indent or not body or body.startswith(("//", "@")) or re.match(r"else\b", body):
            raise ValueError(f"expected an indented statement at line {n}")
        calls = [f'say("{token} hit {n}")']
        calls.extend(f'say("{token} watch {name}", {name})' for name in watches)
        if interactive:
            calls.append(f'input("{token} pause")')
        lines[n-1] = "".join(indent + call + "\n" for call in calls) + line
    return "".join(lines), sites


def debug(args, cc, src, env):
    if args.interactive and args.json:
        raise ValueError("choose --interactive or --json")
    token = "tezz_" + secrets.token_hex(12)
    watches = list(dict.fromkeys(args.watch))
    original = src.read_text(encoding="utf-8-sig")
    instrumented, sites = instrument(original, args.break_line, watches, token, args.interactive)
    hits = []

    def receive(line, child):
        if not line.startswith(token + " "):
            return False
        event = line[len(token)+1:]
        if event.startswith("hit "):
            if len(hits) == 4096:
                raise ValueError("debug session exceeded 4096 hits")
            hits.append(dict(line=int(event[4:]), watches={}))
        elif event.startswith("watch "):
            name, _, value = event[6:].partition(" ")
            hits[-1]["watches"][name] = value
        elif event == "pause":
            hit = hits[-1]
            print(f"{src}:{hit['line']}  {original.splitlines()[hit['line']-1].strip()}")
            print(hit["watches"], flush=True)
            if input("Enter to resume, q to stop > ").strip().lower() == "q":
                raise ValueError("stopped by user")
            child.stdin.write(b"1\n")
            child.stdin.flush()
        return True

    # A temporary sibling preserves relative imports and the project manifest.
    f = tempfile.NamedTemporaryFile(dir=src.parent, prefix="debug_", suffix=".tn",
                                    mode="w", encoding="utf-8", delete=False)
    temporary = Path(f.name)
    try:
        with f:
            f.write(instrumented)
        code, lines = run([cc, "run", temporary.name, "--bc"], src.parent, env, receive)
    finally:
        temporary.unlink(missing_ok=True)

    # TEZZC reports one-based line numbers in the instrumented sibling.
    # Map failures in probes to the original breakpoint, including bad watches.
    def source_position(match):
        line = int(match[1])
        added = 1 + len(watches) + int(args.interactive)
        for site in sites:
            if line < site:
                break
            if line < site + added:
                return f"{src.name}:{site}:1: breakpoint "
            line -= added
        return f"{src.name}:{line}:{match[2]}:"

    if code:
        location = re.compile("^" + re.escape(temporary.name) + r":(\d+):(\d+):")
        lines = [location.sub(source_position, line).replace(token, "debug") for line in lines]
    missed = sorted(set(sites) - {hit["line"] for hit in hits})
    return dict(exit_code=code, backend="bc", hits=hits, missed=missed, output="\n".join(lines))


@contextmanager
def scratch_build():
    # Windows can retain a mapped executable briefly after process exit.
    temp = tempfile.TemporaryDirectory(prefix="tezz-profile-")
    try:
        yield Path(temp.name)
    finally:
        for delay in (0.01, 0.03, 0.1, 0.25, 0.5):
            try:
                temp.cleanup()
                break
            except PermissionError:
                time.sleep(delay)
        else:
            temp.cleanup()


def profile(args, cc, src, env):
    if not 1 <= args.runs <= 100:
        raise ValueError("--runs must be between 1 and 100")
    samples = []
    with scratch_build() as folder:
        report = dict(backend=args.backend, exit_code=0, samples_ns=samples)
        if args.backend == "native":
            exe = folder / "profile.exe"
            shutil.copy2(cc.parent / "tnrt.dll", exe.parent)
            start = time.perf_counter_ns()
            code, lines = run([cc, "buildexe", src.name, exe, "--target", "x86_64",
                               "--verify", "--repro", "--ir-opt=all"], src.parent, env)
            report["build_ns"] = time.perf_counter_ns() - start
            if code:
                return dict(report, exit_code=code, output="\n".join(lines))
            command = [exe]
        else:
            command = [cc, "run", src.name, "--bc"]
            env["TEZZ_PROFILE_BYTECODE"] = "1"
            report["vm_stages_ms"] = []
        for _ in range(args.runs):
            start = time.perf_counter_ns()
            code, lines = run(command, src.parent, env)
            samples.append(time.perf_counter_ns() - start)
            if code:
                return dict(report, exit_code=code, output="\n".join(lines))
            if args.backend == "bc":
                timing = next((line for line in lines if line.startswith("tezz-bytecode ")), "")
                fields = re.findall(r"([a-z_]+)=([0-9.]+) ms", timing)
                if len(fields) != 5:
                    raise ValueError("missing VM phase measurements")
                report["vm_stages_ms"].append({k: float(v) for k, v in fields})
        report["median_ns"] = statistics.median(samples)
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=Path(__file__).resolve().parents[2])
    commands = parser.add_subparsers(required=True)
    for operation in (diagnostics, debug, profile):
        command = commands.add_parser(operation.__name__)
        command.set_defaults(operation=operation)
        command.add_argument("source", type=Path, nargs="?", default=Path("main.tn"))
        command.add_argument("--sdk", type=Path, default=argparse.SUPPRESS)
        command.add_argument("--json", action="store_true")
        if operation is diagnostics:
            command.add_argument("--target", choices=["native", "tezzos-x86_64"])
            command.add_argument("--stdin", action="store_true", help="read an unsaved UTF-8 source buffer")
            for option in ("services", "providers", "rights", "role"):
                command.add_argument("--" + option)
        elif operation is debug:
            command.add_argument("--break-line", type=int, action="append", default=[])
            command.add_argument("--watch", action="append", default=[])
            command.add_argument("--interactive", action="store_true")
        else:
            command.add_argument("--backend", choices=["native", "bc"], default="native")
            command.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        sdk = args.sdk.resolve(strict=True)
        src = args.source.resolve(strict=True)
        if src.suffix.lower() != ".tn" or not src.is_file() or src.name.startswith("-"):
            raise ValueError("expected a .tn source file")
        env = {k: v for k, v in os.environ.items() if not k.startswith("TEZZ_")}
        env.update(TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk), TEZZ_BUILD_CACHE="0")
        report = args.operation(args, sdk / "bin/tezzc.exe", src, env)
        report["source"] = str(src)
    except (OSError, ValueError, EOFError, subprocess.TimeoutExpired) as exc:
        report = dict(exit_code=2, error=str(exc))
    if args.json:
        print(json.dumps(report))
    else:
        if report.get("output"):
            print(report.pop("output"))
        print(json.dumps(report, indent=2))
    return 1 if report["exit_code"] else 0


if __name__ == "__main__":
    sys.exit(main())
