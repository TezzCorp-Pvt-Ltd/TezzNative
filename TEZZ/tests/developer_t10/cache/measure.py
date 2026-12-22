"""Compile once in a fresh driver process so peak memory belongs to one build."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "TEZZ-OS/tools")]
import tezx_cache
from tezsdk import image, project


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]

    query = ctypes.WinDLL("kernel32", use_last_error=True).K32GetProcessMemoryInfo
    query.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    query.restype = wintypes.BOOL

    def peak(process=None):
        info = Counters()
        info.cb = ctypes.sizeof(info)
        handle = -1 if process is None else int(process._handle)
        if not query(handle, ctypes.byref(info), info.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return info.peak
else:
    import resource

    def peak(process=None):
        who = resource.RUSAGE_SELF if process is None else resource.RUSAGE_CHILDREN
        return resource.getrusage(who).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


TARGET = "tezzos-x86_64"
FLAGS = ("--repro", "--verify")


def compile_pair(cc, root, flags=FLAGS, samples=None):
    out = root / "out"
    out.mkdir(exist_ok=True)
    cmd = [cc, "buildexe", "main.tn", "out/app.tezx", "--target", TARGET, *flags,
           "--tezdbg", "out/app.tezdbg"]
    with subprocess.Popen(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        try:
            text, _ = proc.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise
        if proc.returncode:
            raise ValueError(text.decode("utf-8", "replace"))
        if samples is not None:
            samples.append(peak(proc))
    return (out / "app.tezx").read_bytes(), (out / "app.tezdbg").read_bytes()


def run(cc, root, sdk, cache):
    samples = []
    start = 0
    lookup = 0
    compile_time = 0

    def produce():
        nonlocal lookup, compile_time
        begin = time.perf_counter_ns()
        lookup = begin - start
        result = compile_pair(cc, root, samples=samples)
        compile_time = time.perf_counter_ns() - begin
        return result

    start = time.perf_counter_ns()
    blob, symbols, hit = tezx_cache.build(
        cache, produce, project=root,
        compiler=cc, sdk=sdk, tools=(Path(__file__),), flags=FLAGS)
    duration = time.perf_counter_ns() - start
    assert len(samples) == int(not hit)
    rss = peak()
    info = image.inspect_image(blob)
    assert project.source_map(info, root / "out/app.tezdbg")
    assert symbols == (root / "out/app.tezdbg").read_bytes()
    return dict(hit=hit, ns=duration, lookup_ns=duration if hit else lookup,
                producer_ns=compile_time, validation_and_publish_ns=0 if hit else duration - lookup - compile_time,
                driver_peak_bytes=rss,
                compiler_peak_bytes=samples[0] if samples else None,
                image_bytes=len(blob), symbols_bytes=len(symbols), mapped_bytes=info["image_bytes"],
                image_sha256=info["sha256"], symbols_sha256=sha256(symbols).hexdigest())


if __name__ == "__main__":
    cc, root, sdk, cache = sys.argv[1:]
    print(json.dumps(run(Path(cc), Path(root), Path(sdk), None if cache == "-" else Path(cache))))
