"""Check isolated Windows QNN recovery and compare the same QDQ graphs on DirectML.

Use native Windows ARM64 Python. The two runtime DLLs come from *different*
SDKs. Vendor runtimes, headers and the plugin are supplied by the caller.
"""
import argparse
import ctypes as c
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "TEZZ/tests/regression/npu"
sys.path.insert(0, str(FIXTURES))
from check_ort import HEADERS, compare_qnn, fixture_model

I = c.c_longlong
P = c.POINTER(c.c_double)
F = c.POINTER(c.c_float)
V = c.c_double * 4
SENTINEL = [41, 42, 43, 44]


def bind(rt, name, *args):
    fn = getattr(rt, name)
    fn.argtypes, fn.restype = list(args), I
    return fn


def qnn(path):
    rt = c.CDLL(str(path))
    assert bind(rt, "tn_npu_worker_protocol")() == 0x544e5101
    for name in ("init", "shutdown", "device_count"):
        bind(rt, "tn_npu_" + name)
    bind(rt, "tn_npu_set_device", I)
    bind(rt, "tn_npu_model_load", c.c_char_p)
    bind(rt, "tn_npu_model_free", I)
    bind(rt, "tn_npu_model_run_f64_1d", I, P, I, P, I)
    return rt


class DirectML:
    """Use the same scalar reference and vector sequence through the GPU f32 ABI."""
    def __init__(self, runtime):
        rt = c.CDLL(str(runtime))
        self.load = bind(rt, "tn_directml_load", c.c_char_p, c.c_char_p, I)
        self.run = bind(rt, "tn_directml_run", I, F, I, F, I)
        self.free = bind(rt, "tn_directml_free", I)

    def tn_npu_model_run_f64_1d(self, handle, x, n, y, m):
        vector = c.c_float * 4
        raw, result = vector(*x), vector(*y)
        rc = self.run(handle, raw, n, result, m)
        assert list(raw) == [c.c_float(v).value for v in x]
        y[:] = result[:]
        return rc


def graphs(args, root, rt):
    gpu = DirectML(args.gpu)
    metrics = {}
    for name in ("Relu", "MatMul", "Conv"):
        model = root / (name + ".onnx")
        model.write_bytes(fixture_model(True, name))
        path = str(model).encode()
        handle = rt.tn_npu_model_load(path)
        assert handle > 0, ("HTP", name)
        try:
            htp = compare_qnn(rt, handle, name)
        finally:
            assert rt.tn_npu_model_free(handle) == 0
        handle = gpu.load(str(args.directml).encode(), path, 0)
        assert handle > 0, ("DirectML", name)
        try:
            dml = compare_qnn(gpu, handle, name, check_nonfinite=False)
            assert dml["raw_exact_values"] == dml["values"], (name, dml)
        finally:
            assert gpu.free(handle) == 0
        metrics[name] = {"htp": htp, "directml": dml}
        print(name, "HTP", htp["raw_exact_values"], "DirectML", dml["raw_exact_values"], flush=True)
    return metrics


def resize_mapping(rt, root):
    small = rt.tn_npu_model_load(str(root / "Relu.onnx").encode())
    wide = root / "wide \u03bb.onnx"
    wide.write_bytes(fixture_model(True, width=256))
    large = rt.tn_npu_model_load(str(wide).encode())
    assert large > small > 0
    run = rt.tn_npu_model_run_f64_1d
    x = (c.c_double * 256)(*((i - 128) / 4 for i in range(256)))
    assert run(large, x, 256, x, 256) == 0
    assert list(x) == [max(0, (i - 128) / 4) for i in range(256)]
    assert rt.tn_npu_model_free(large) == 0
    y = V(*SENTINEL)
    assert run(small, x, 256, y, 4) == -1 and list(y) == SENTINEL
    assert run(small, V(-3, 0, 1.25, 4), 4, y, 4) == 0
    assert list(y) == [0, 0, 1.25, 4]
    assert rt.tn_npu_model_free(small) == 0


def recovery(rt, path, mode):
    # Only the test worker reads this variable, once, at startup.
    os.environ["TEZZ_TEST_QNN_FAULT"] = mode
    try:
        assert rt.tn_npu_init() == 0
    finally:
        del os.environ["TEZZ_TEST_QNN_FAULT"]
    first = rt.tn_npu_model_load(path)
    other = rt.tn_npu_model_load(path)
    assert other > first > 0
    assert rt.tn_npu_set_device(0) == -1
    x, out = V(-3, 0, 1.25, 4), V(*SENTINEL)
    run = rt.tn_npu_model_run_f64_1d
    begin = time.monotonic()
    if mode == "shutdown":
        assert rt.tn_npu_shutdown() == -1
    else:
        assert run(first, x, 4, out, 4) == -1
    seconds = time.monotonic() - begin
    if mode in ("shutdown", "stall"):
        assert 29 <= seconds < 35, seconds
    else:
        assert seconds < 5, seconds
    assert list(out) == SENTINEL
    assert rt.tn_npu_init() == 0
    fresh = rt.tn_npu_model_load(path)
    assert fresh > other
    for old in (first, other):
        assert run(old, x, 4, out, 4) == -1
        assert list(out) == SENTINEL
        assert rt.tn_npu_model_free(old) == -1

    def infer(i):
        v = V(-3, 0, 1.25, i / 4)
        assert run(fresh, v, 4, v, 4) == 0
        assert list(v) == [0, 0, 1.25, i / 4]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(infer, range(32)))
    assert rt.tn_npu_model_free(fresh) == 0
    assert rt.tn_npu_shutdown() == 0
    print("Recovered from injected", mode, round(seconds, 3), "s", flush=True)
    return {"failure_seconds": seconds, "invalidated_handles": 2, "fresh_inferences": 32}


def verify(args, root):
    for name, checksum in HEADERS.items():
        assert hashlib.sha256((args.headers / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == checksum
    os.environ.pop("TEZZ_TEST_QNN_FAULT", None)
    os.environ["TN_NPU_EP_LIBRARY"] = str(args.plugin)
    os.environ["PATH"] = str(args.plugin.parent) + os.pathsep + os.environ["PATH"]
    worker = root / "tezz-qnn-worker.exe"
    for file in ("onnxruntime.dll", "onnxruntime_providers_shared.dll"):
        shutil.copyfile(args.ort / file, root / file)
    shutil.copyfile(args.sdk / "tnrt.dll", root / "tnrt.dll")
    rt = qnn(root / "tnrt.dll")
    assert rt.tn_npu_device_count() == 0 and rt.tn_npu_init() == -1
    shutil.copyfile(args.sdk / worker.name, worker)
    assert rt.tn_npu_device_count() > 0 and rt.tn_npu_init() == 0
    metrics = graphs(args, root, rt)
    resize_mapping(rt, root)
    assert rt.tn_npu_shutdown() == 0
    worker.unlink()
    subprocess.run([str(args.cc), "-O1", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-I" + str(ROOT / "TEZZC"), "-isystem", str(args.headers),
                    str(FIXTURES / "qnn_fault_worker.c"), str(root / "onnxruntime.dll"),
                    "-o", str(worker), "-static-libgcc"], check=True, timeout=60)
    faults = {}
    for mode in ("1003", "exit", "stall", "shutdown"):
        faults[mode] = recovery(rt, str(root / "Relu.onnx").encode(), mode)
    return {"graphs": metrics, "injected_faults": faults, "missing_worker": "rejected",
            "simultaneous_widths": [4, 256]}


def main():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("sdk", "ort", "plugin", "headers", "cc", "gpu", "directml", "out"):
        parser.add_argument("--" + opt, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    report = args.out / "results.json"
    if args.child:
        result = verify(args, args.out)
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        return
    args.out.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)
    # The child loads a Windows DLL. Clean up only after process exit.
    with tempfile.TemporaryDirectory(dir=args.out) as staging:
        subprocess.run([sys.executable, *sys.argv, "--child", "--out", staging],
                       check=True, timeout=240)
        (Path(staging) / report.name).replace(report)
    print("PASS Windows ARM64 QNN isolation and DirectML QDQ parity")


if __name__ == "__main__":
    main()
