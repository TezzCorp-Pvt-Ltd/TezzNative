"""Shared source inventory and checksum-covered component manifests for libraries."""
from pathlib import Path, PurePosixPath
import re

COMPONENT_PREFIX = "// package-file "
MODULE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*\Z")


def _checksum(data):
    value = 5381
    for byte in data:
        value = (value * 33 + byte) & 0x7fffffff
    return f"{value:08X}"


def source_checksum(path):
    return _checksum(Path(path).read_bytes().replace(b"\r\n", b"\n"))


def package_metadata(repo, library):
    """Canonical first-party package pins used by both authoring and release builds."""
    entries = {"lock": [], "registry": []}
    seen = set()
    for line in (Path(repo) / "tezz.mod").read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("dep."):
            continue
        key, _, version = line.strip()[4:].partition("=")
        name = validate_name(key.strip())
        version = version.strip()
        if name in seen or not version or len(version.split()) != 1:
            raise ValueError(f"Duplicate or malformed dependency in tezz.mod: {line}")
        seen.add(name)
        checksum = source_checksum(Path(library) / f"{name}.tn")
        url = f"https://tezznative.org/download/sdk/lib/{name}.tn"
        entries["lock"].append(f"{name}@{version} {checksum} {url}")
        entries["registry"].append(f"{name}@{version} {url} {checksum}")
    if not seen:
        raise ValueError("No first-party dependencies in tezz.mod")
    result = {}
    for kind, filename in (("lock", "tezz.lock"), ("registry", "registry.tnx")):
        rows = entries[kind]
        payload = "\n".join(sorted(rows)) + "\n"
        checksum = _checksum(payload.encode("utf-8"))
        result[filename] = f"# {kind}-meta v1 lines={len(rows)} payload={checksum} key=none sig=none\n" + payload
    return result


def verify_package_metadata(repo, library):
    for name, expected in package_metadata(repo, library).items():
        if (Path(repo) / name).read_text(encoding="utf-8") != expected:
            raise ValueError(f"Stale {name}. Run python tools/resolve_hashes.py --metadata-only")


def validate_name(name):
    if not MODULE_NAME.fullmatch(name):
        raise ValueError(f"invalid library name: {name!r}")
    return name


def component_manifest(facade):
    """Return the complete implementation inventory owned by one public module."""
    facade = Path(facade)
    directory = facade.with_suffix("")
    return [(path.relative_to(facade.parent).as_posix(), source_checksum(path))
            for path in sorted(directory.rglob("*.tn")) if path.is_file()]


def manifest_source(facade):
    facade = Path(facade)
    body = "".join(line for line in facade.read_text(encoding="utf-8").splitlines(True)
                   if not line.startswith(COMPONENT_PREFIX))
    header = "".join(f"{COMPONENT_PREFIX}{name} {checksum}\n"
                     for name, checksum in component_manifest(facade))
    return header + body


def read_components(facade):
    facade = Path(facade)
    entries = {}
    for line in facade.read_text(encoding="utf-8").splitlines():
        if not line.startswith(COMPONENT_PREFIX):
            continue
        fields = line[len(COMPONENT_PREFIX):].split()
        if len(fields) != 2:
            raise ValueError(f"malformed package component in {facade}")
        name, checksum = fields
        path = PurePosixPath(name)
        if (not re.fullmatch(r"[A-Za-z0-9_/-]+\.tn", name)
                or path.as_posix() != name or len(path.parts) < 2
                or path.parts[0] != facade.stem
                or not re.fullmatch(r"[0-9A-F]{8}", checksum)
                or name in entries):
            raise ValueError(f"invalid package component in {facade}: {name}")
        entries[name] = checksum
    return entries


def verify_components(facade):
    facade = Path(facade)
    declared = read_components(facade)
    actual = dict(component_manifest(facade))
    if declared != actual:
        raise ValueError(f"missing, modified, or unlisted package components: {facade}")
    return [facade.parent / name for name in declared]


def library_sources(repo):
    """Return release library sources with their paths inside the SDK."""
    library = Path(repo) / "TEZZ/lib"
    if not library.is_dir():
        raise ValueError(f"Missing TezzNative library source directory: {library}")
    return {path.relative_to(library).as_posix(): path for path in sorted(library.rglob("*.tn"))}


def verified_library_sources(repo):
    files = library_sources(repo)
    for name, path in files.items():
        if "/" not in name:
            verify_components(path)
    verify_package_metadata(repo, Path(repo) / "TEZZ/lib")
    return files
