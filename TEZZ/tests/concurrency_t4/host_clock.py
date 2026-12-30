"""Check hosted task timers and page lifetime on Windows x64 and Linux ARM64.

Use a subprocess for each runtime. The Windows target DLL requires a
compatible Python. Linux x64 tnrt uses the Win64 ABI so ctypes cannot use it.
"""
import argparse
import ctypes as c
import hashlib
import json
import math
import os
from pathlib import Path
import platform
from statistics import median


def windows_pages():
    class Region(c.Structure):
        _fields_ = [("base", c.c_void_p), ("alloc", c.c_void_p),
                    ("protect", c.c_uint), ("partition", c.c_ushort),
                    ("size", c.c_size_t), ("state", c.c_uint),
                    ("protection", c.c_uint), ("kind", c.c_uint)]

    query = c.WinDLL("kernel32").VirtualQuery
    query.argtypes = [c.c_void_p, c.POINTER(Region), c.c_size_t]
    query.restype = c.c_size_t

    def mapped(address):
        info = Region()
        if query(address, c.byref(info), c.sizeof(info)) != c.sizeof(info):
            raise RuntimeError("VirtualQuery failed")
        return info.state != 0x10000  # MEM_FREE

    return mapped


def linux_mapped(address):
    for line in Path("/proc/self/maps").read_text().splitlines():
        low, high = line.split()[0].split("-")
        if int(low, 16) <= address < int(high, 16):
            return True
    return False


def qualify(runtime, baseline):
    lib = c.CDLL(str(runtime))
    ptr, integer = c.c_void_p, c.c_longlong

    def symbol(name, result, *arguments):
        call = getattr(lib, "tn_" + name)
        call.restype, call.argtypes = result, list(arguments)
        return call

    sleep = symbol("sleep_ms", integer, integer)
    now = symbol("time_monotonic_ns", integer)
    spawn = symbol("async_spawn1", ptr, ptr, integer)
    collect = symbol("async_await", integer, ptr)
    cancel = symbol("async_cancel", integer, ptr)
    wait = symbol("async_wait_timeout", integer, ptr, integer)
    shutdown = symbol("async_shutdown", integer)
    allocate = symbol("task_frame_new", ptr, integer, integer)
    bind = symbol("task_frame_bind", ptr, ptr, ptr)
    join = symbol("task_frame_join", integer, ptr, ptr, integer)
    mapped = windows_pages() if os.name == "nt" else linux_mapped

    def pause(worker, ms):
        start = now()
        if worker:
            task = spawn(sleep, ms)
            assert task and collect(task) == 0
        else:
            assert sleep(ms) == 0
        elapsed = now() - start
        assert start >= 0 and elapsed >= 0
        return elapsed

    report = dict(sha256=hashlib.sha256(runtime.read_bytes()).hexdigest(),
                  system=platform.system(), machine=platform.machine(), samples={})
    assert not allocate(1, 2) and not allocate(-1, 0)
    pause(True, 1)
    for ms in (1, 4):
        for worker in (False, True):
            samples = [pause(worker, ms) for _ in range(32)]
            early = sum(ns < ms * 1000000 for ns in samples)
            assert baseline or early == 0, samples
            key = ("task" if worker else "caller") + "_" + str(ms)
            report["samples"][key] = dict(ns=samples, early=early,
                median_ms=median(samples)/1e6, p95_ms=sorted(samples)[math.ceil(len(samples)*.95)-1]/1e6)

    # A later short timer and cancellation must interrupt an existing long wait.
    for _ in range(8):
        long_task = spawn(sleep, 5000)
        assert long_task and wait(long_task, 5) == 0
        assert pause(True, 1) < 2000000000
        assert cancel(long_task) == 1 and wait(long_task, 2000) == 1
        assert collect(long_task) == -125

    # Write both ends and the intervening pages. An unbound frame has no
    # task references. Bound frames survive task completion until collection.
    releases = 0
    for n in range(24):
        size = (65536, 65537, 1048576)[n % 3]
        address = allocate(size, 8)
        assert address and mapped(address) and mapped(address + size - 1)
        assert c.c_longlong.from_address(address).value == 0
        c.memset(address, 0x3a, size)
        if n % 2:
            job = spawn(sleep, 1)
            assert job
            token = bind(address, job)
            assert token and wait(job, 2000) == 1
            assert mapped(address) and mapped(address + size - 1)
            value = integer()
            assert join(token, c.byref(value), 8) == 0
            assert value.value == 0x3a3a3a3a3a3a3a3a
            assert join(token, c.byref(value), 8) == -1
        else:
            assert not bind(address, None)
        releases += not mapped(address) and not mapped(address + size - 1)
    assert baseline or releases == 24, releases
    report["mapping_releases"] = releases
    assert shutdown() == 0
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--baseline", action="store_true", help="record early wakes and retained pages")
    args = parser.parse_args()
    if not __debug__ or c.sizeof(c.c_void_p) != 8 or not (
            os.name == "nt" or (platform.system() == "Linux" and platform.machine() == "aarch64")):
        parser.error("use Windows x64 or Linux ARM64 Python with assertions enabled")
    result = qualify(args.runtime.resolve(strict=True), args.baseline)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2)
    print("Released", result["mapping_releases"], "of 24")
    for kind, sample in result["samples"].items():
        print(kind, sample["median_ms"], sample["p95_ms"], "early", sample["early"])
