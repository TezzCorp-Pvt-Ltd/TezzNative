"""Local cache for deterministic, whole-project TEZX and source-map pairs.

Use an owner-controlled cache and a staged, closed set of build inputs.
A hit never substitutes for SDK validation, signing or launch policy checks.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from struct import Struct
from tempfile import NamedTemporaryFile
from time import sleep

_HEADER = Struct("<8s32sII")
_MAGIC = b"TEZXC01\0"
_IMAGE_LIMIT = 8 * 1024 * 1024
_MAP_LIMIT = 32 * 1024 * 1024


def _kind(info):
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("build inputs and cache must not contain links")
    if stat.S_ISREG(info.st_mode):
        return "file"
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    raise ValueError("expected a regular file or directory")


def _hash_file(path):
    digest = sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(256 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _tree(root, cache, *, project=False):
    """Include transitive imports, even for file edits that preserve stat data."""
    kind = _kind(root.lstat())
    if kind == "file":
        if project:
            raise ValueError("expected a project directory")
        return _hash_file(root)
    if root.is_relative_to(cache):
        raise ValueError("cache must not contain build inputs")
    files = []

    def walk(folder, prefix):
        with os.scandir(folder) as entries:
            for entry in entries:
                name = entry.name
                kind = _kind(entry.stat(follow_symlinks=False))
                if kind == "directory":
                    if name in (".git", "__pycache__") or (project and not prefix and name == "out"):
                        continue
                    if Path(entry.path) != cache:
                        walk(entry.path, prefix + name + "/")
                else:
                    files.append((prefix + name, _hash_file(entry.path)))

    walk(root, "")
    return sorted(files)


def _key(cache, project, compiler, sdk, tools, config):
    if _kind(compiler.lstat()) != "file":
        raise ValueError("expected a compiler executable")
    parts = [_MAGIC.hex(), _hash_file(__file__), config, _hash_file(compiler),
             _tree(project, cache, project=True), _tree(sdk, cache),
             [_tree(tool, cache) for tool in tools]]
    return sha256(json.dumps(parts, separators=(",", ":"), sort_keys=True).encode()).digest()


def _pair(image, symbols):
    if (not isinstance(image, bytes) or not 80 <= len(image) <= _IMAGE_LIMIT
            or not image.startswith(b"TEZX") or not isinstance(symbols, bytes)
            or not 0 < len(symbols) <= _MAP_LIMIT):
        raise ValueError("expected bounded TEZX and tezdbg bytes")
    data = json.loads(symbols)
    if (not isinstance(data, dict) or data.get("format") != "tezdbg"
            or type(data.get("version")) is not int or data["version"] != 1
            or data.get("image_sha256") != sha256(image).hexdigest()
            or data.get("build_id") != image[56:72].hex()
            or not isinstance(data.get("ranges"), list)):
        raise ValueError("source map does not match TEZX")


def _checksum(header, image, symbols):
    digest = sha256(header)
    digest.update(image)
    digest.update(symbols)
    return digest.digest()


def _read(path, key):
    info = path.lstat()
    if _kind(info) != "file":
        raise ValueError("expected a regular cache record")
    with path.open("rb") as stream:
        header = stream.read(_HEADER.size)
        if len(header) != _HEADER.size:
            return None
        magic, stored, n, m = _HEADER.unpack(header)
        if (magic != _MAGIC or stored != key or not 80 <= n <= _IMAGE_LIMIT
                or not 0 < m <= _MAP_LIMIT or info.st_size != len(header) + n + m + 32):
            return None
        image, symbols = stream.read(n), stream.read(m)
        if stream.read(33) != _checksum(header, image, symbols):
            return None
    try:
        _pair(image, symbols)
    except (ValueError, RecursionError):
        return None
    return image, symbols


def _load(path, key):
    # A Windows reader can encounter a sharing violation in either stat
    # or open during an atomic replacement. Retry from the beginning.
    for attempt in range(6):
        try:
            return _read(path, key)
        except FileNotFoundError:
            return None
        except PermissionError:
            if attempt == 5:
                raise
            sleep(0.01 * (2 ** attempt))


def _store(path, key, image, symbols):
    # One rename publishes both outputs. Parallel misses can finish in either order.
    header = _HEADER.pack(_MAGIC, key, len(image), len(symbols))
    staged = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(staged.name)
    try:
        with staged as stream:
            stream.write(header)
            stream.write(image)
            stream.write(symbols)
            stream.write(_checksum(header, image, symbols))
        # Windows can deny replacement while another writer finishes its
        # rename or a reader still holds the destination. Accept a winner
        # only after validating the record and comparing both outputs.
        for attempt in range(6):
            try:
                temp.replace(path)
                break
            except PermissionError:
                try:
                    if _read(path, key) == (image, symbols):
                        return
                except (PermissionError, FileNotFoundError):
                    pass
                if attempt == 5:
                    raise
                sleep(0.01 * (2 ** attempt))
    finally:
        temp.unlink(missing_ok=True)


def build(cache_dir, producer, *, project, compiler, sdk, flags=(),
          target="tezzos-x86_64", abi="1.0", cpu="x86-64", tools=()):
    """Return (image_bytes, source_map_bytes, hit) for this exact build.

    producer() must use reproducible mode, the given toolchain and inputs only.
    Pass every effective flag in order and include external imports, tool scripts
    and other configuration files in sdk or tools. Keep outputs in project/out
    or outside all inputs. Pass None for cache_dir to force an uncached build.
    """
    if cache_dir is None:
        image, symbols = producer()
        _pair(image, symbols)
        return image, symbols, False

    def absolute(path):
        return Path(os.path.abspath(path))

    cache = absolute(cache_dir)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    if _kind(cache.lstat()) != "directory":
        raise ValueError("expected a cache directory")
    inputs = (cache, absolute(project), absolute(compiler),
              absolute(sdk), tuple(absolute(p) for p in tools),
              (target, abi, cpu, tuple(flags)))
    key = _key(*inputs)
    path = cache / (key.hex() + ".tezcache")
    pair = _load(path, key)
    if pair:
        return pair[0], pair[1], True
    image, symbols = producer()
    _pair(image, symbols)
    if _key(*inputs) != key:
        raise ValueError("build inputs changed during compilation")
    _store(path, key, image, symbols)
    return image, symbols, False
