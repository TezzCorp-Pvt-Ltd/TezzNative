"""Build or consume a pinned, source-based static library for TEZX x86-64.

The compiler specializes and links the selected functions into a single image.
Inputs are trusted source projects. Never execute an unreviewed build tool or
take the library's expected digest from the library itself.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import TemporaryDirectory

TARGET = "tezzos-x86_64"
PROFILE = dict(schema="tezznative.static.v1", sdk="1.0.0", target=TARGET,
               abi="1.0", services="1.1")
MODULE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,7}")
HASH = re.compile("[a-f0-9]{64}")
LIMIT = 8 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"


def unique(items):
    value = {}
    for key, item in items:
        require(key not in value, "duplicate manifest field")
        value[key] = item
    return value


def read(path, limit=LIMIT):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not (getattr(info, "st_file_attributes", 0) &
            stat.FILE_ATTRIBUTE_REPARSE_POINT), f"expected regular file {path.name}")
    with path.open("rb") as handle:
        data = handle.read(limit+1)
    require(len(data) <= limit, "file too large")
    return data


def validate(spec):
    require(isinstance(spec, dict) and set(spec) == set(PROFILE) | {"name", "version", "modules"},
            "unexpected static library fields")
    for key, expected in PROFILE.items():
        require(spec[key] == expected, "incompatible " + key)
    require(isinstance(spec["name"], str) and MODULE.fullmatch(spec["name"]), "invalid library name")
    require(isinstance(spec["version"], str) and re.fullmatch(
        r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", spec["version"]), "invalid version")
    graph = spec["modules"]
    require(isinstance(graph, dict) and 1 <= len(graph) <= 64, "expected 1 to 64 modules")
    for name, node in graph.items():
        require(MODULE.fullmatch(name) and len(name) <= 96 and not any(
            re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", s) for s in name.split(".")),
            "invalid module name")
        require(isinstance(node, dict) and set(node) == {"requires", "abi_sha256", "source_sha256"} and
                all(isinstance(node[k], str) and HASH.fullmatch(node[k])
                    for k in ("abi_sha256", "source_sha256")), f"missing ABI or source pin for {name}")
        deps = node["requires"]
        require(isinstance(deps, list) and all(isinstance(d, str) and d in graph for d in deps)
                and deps == sorted(set(deps)), f"invalid or missing dependencies of {name}")
    pending = set(graph)
    while pending:
        ready = {name for name in pending if pending.isdisjoint(graph[name]["requires"])}
        require(ready, "cyclic module dependency")
        pending -= ready


def module_path(name):
    return Path(*name.split(".")).with_suffix(".tn")


def stage(work, compiler, spec, sources, expected=None, entry=None):
    graph = spec["modules"]
    require(isinstance(sources, dict) and set(sources) == set(graph), "source inventory mismatch")
    if expected is not None:
        require(isinstance(expected, dict) and set(expected) == set(graph), "binding inventory mismatch")
    sdk = work / "sdk"
    (sdk / "lib").mkdir(parents=True)
    (sdk / "version.json").write_bytes(canonical({"version": PROFILE["sdk"]}))
    (work / "lib").mkdir()
    (work / "tezz.mod").write_text("name = staticlink\nversion = 1.0.0\nmodule_root = lib\n"
                                   f"sdk_version = {PROFILE['sdk']}\n", encoding="ascii")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_PACKAGE_CACHE=str(work / "cache"), TEZZ_BUILD_CACHE="0")

    def invoke(*args):
        result = subprocess.run([compiler, *args], env=env, cwd=work, timeout=90, capture_output=True)
        if result.returncode:
            raise ValueError((result.stdout + result.stderr).decode(errors="replace").strip())
        return result.stdout

    def imports(path):
        return invoke("imports", path).decode("utf-8").splitlines()

    # Check every edge before asking the compiler to follow any import.
    for name, node in graph.items():
        path = Path("lib") / module_path(name)
        (work / path).parent.mkdir(exist_ok=True, parents=True)
        text = sources[name]
        require(isinstance(text, str) and "\0" not in text, f"invalid source for {name}")
        # The C ABI omits language constants such as service numbers.
        source = text.encode("utf-8")
        require(digest(source) == node["source_sha256"], f"source drift in {name}, got {digest(source)}")
        (work / path).write_bytes(source)
        require(sorted(imports(path)) == node["requires"], "undeclared dependency in " + name)
    exports = {}
    for name, node in graph.items():
        path = Path("lib") / module_path(name)
        abi = name + ".tnx"
        if expected is None:
            invoke("abidump", path, abi, "--freestanding")
        else:
            require(isinstance(expected[name], str), "invalid binding")
            (work / abi).write_bytes(expected[name].encode("utf-8"))
        data = read(work / abi)
        require(digest(data) == node["abi_sha256"], f"ABI drift in {name}, got {digest(data)}")
        bindings = json.loads(data, object_pairs_hook=unique)
        require(isinstance(bindings, dict) and bindings.get("schema") == "tezznative.abi.v1" and
                isinstance(bindings.get("fns"), list), "invalid ABI document")
        require(all(isinstance(fn, dict) and fn.get("extern") is False and
                    isinstance(fn.get("name"), str) and fn["name"] not in ("main", "app_main")
                    for fn in bindings["fns"]),
            "a static module cannot declare host imports or application entries")
        if expected is not None:
            invoke("abiverify", path, abi, "--freestanding")
        exports[name] = data.decode("utf-8")
    if entry is None:
        return exports

    (work / "main.tn").write_bytes(read(entry))
    deps = set(imports("main.tn"))
    require(deps and deps <= graph.keys(), "entry must import only library modules")
    invoke("buildexe", "main.tn", "app.tezx", "--target", TARGET, "--verify", "--repro")
    invoke("inspect-tezx", "app.tezx", "--json")
    return read(work / "app.tezx")


def pack(compiler, spec_path, lib):
    spec = json.loads(read(spec_path, 65536).decode("utf-8"), object_pairs_hook=unique)
    validate(spec)
    sources = {}
    remaining = LIMIT
    lib = lib.resolve(strict=True)
    for name in spec["modules"]:
        path = lib / module_path(name)
        require(path.resolve().is_relative_to(lib), "module outside source root")
        data = read(path, remaining)
        remaining -= len(data)
        sources[name] = data.decode("utf-8").replace("\r\n", "\n")
    with TemporaryDirectory() as tmp:
        bindings = stage(Path(tmp), compiler, spec, sources)
    archive = canonical(dict(manifest=spec, sources=sources, bindings=bindings))
    require(len(archive) <= LIMIT, "static library exceeds 8 MiB")
    return archive


def link(compiler, library, pin, entry):
    data = read(library)
    require(digest(data) == pin, "static library digest mismatch")
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    require(isinstance(obj, dict) and set(obj) == {"manifest", "sources", "bindings"}
            and canonical(obj) == data and isinstance(obj["bindings"], dict), "invalid static library")
    validate(obj["manifest"])
    with TemporaryDirectory() as tmp:
        return stage(Path(tmp), compiler, obj["manifest"], obj["sources"], obj["bindings"], entry)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    create = commands.add_parser("pack")
    create.add_argument("--spec", type=Path, required=True)
    create.add_argument("--lib", type=Path, required=True)
    use = commands.add_parser("link")
    use.add_argument("--library", type=Path, required=True)
    use.add_argument("--sha256", required=True)
    use.add_argument("--entry", type=Path, required=True)
    for cmd in (create, use):
        cmd.add_argument("--tezzc", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        compiler = args.tezzc.resolve(strict=True)
        if args.action == "pack":
            data = pack(compiler, args.spec, args.lib)
        else:
            data = link(compiler, args.library, args.sha256, args.entry)
        with args.out.open("xb") as stream:
            stream.write(data)
        print(digest(data), args.out)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
