"""Compare Windows CUDA builds using the same operands, clocks, and host ABI."""

import argparse
import csv
import ctypes as c
from pathlib import Path
from statistics import median
import struct
from time import perf_counter_ns


F32, F16, BF16 = 3, 1, 2
FORWARD, INPUT_GRAD, WEIGHT_GRAD = 0, 1, 2
I64 = c.c_int64


def bind(dll, name, *parameters):
    function = getattr(dll, name)
    function.argtypes = parameters
    function.restype = I64
    return function


class Backend:
    def __init__(self, path):
        self.dll = c.CDLL(str(path.resolve()))
        self.malloc = bind(self.dll, "tz_cuda_malloc", I64)
        self.free = bind(self.dll, "tz_cuda_free", I64)
        self.copy = bind(self.dll, "tz_cuda_memcpy", *[I64]*4)
        self.sync = bind(self.dll, "tz_cuda_sync")
        self.gemm = bind(self.dll, "tz_gpu_typed_gemm_strided", *[I64]*5)
        self.fill = bind(self.dll, "tz_gpu_fill_f32", I64, I64, c.c_double)

    def upload(self, buffer, size):
        address = self.malloc(size)
        if not address:
            raise RuntimeError("CUDA allocation failed")
        if self.copy(address, c.addressof(buffer), size, 1):
            self.free(address)
            raise RuntimeError("CUDA upload failed")
        return address


def operand(height, width, pitch, step, dtype, salt):
    def value(row, col):
        return ((row*3 + col*5 + row*col + salt) % 17 - 8) * 0.125

    span = (height-1)*pitch+(width-1)*step+1
    pack = struct.Struct("<f" if dtype in (F32, BF16) else "<e")
    size = 4 if dtype == F32 else 2
    data = (c.c_ubyte * (span*size))()
    for row in range(height):
        for col in range(width):
            offset = (row*pitch+col*step)*size
            v = value(row, col)
            if dtype == BF16:
                data[offset:offset+2] = pack.pack(v)[2:]
            else:
                pack.pack_into(data, offset, v)
    return data, value


def measure(backends, dimensions, dtype, mode, layout, iterations, trials):
    m, k, n = dimensions
    ta, tb = mode == WEIGHT_GRAD, mode == INPUT_GRAD
    ah, aw = (k, m) if ta else (m, k)
    bh, bw = (n, k) if tb else (k, n)
    step = 2 if layout == "column-step" else 1
    ar = aw*step if layout != "row-padding" else (aw+31)//16*16
    br = bw*step if layout != "row-padding" else (bw+31)//16*16
    lhs, a_value = operand(ah, aw, ar, step, dtype, 1)
    rhs, b_value = operand(bh, bw, br, step, dtype, 7)
    # Leading dimensions, strides, dtype, and operation are the native C ABI.
    plan = (I64*13)(m, k, n, dtype, dtype, F32, 0, mode, ar, step, br, step, 1)
    host = next(iter(backends.values()))
    counts = {name: [] for name in backends}
    addresses = []
    try:
        a = host.upload(lhs, c.sizeof(lhs))
        addresses.append(a)
        b = host.upload(rhs, c.sizeof(rhs))
        addresses.append(b)
        out = host.malloc(m*n*4)
        if not out:
            raise RuntimeError("CUDA result allocation failed")
        addresses.append(out)
        sample = (c.c_float*1)()
        points = [(0, 0), (m//2, n//2), (m-1, n-1)]
        for name, backend in backends.items():
            if backend.fill(out, m*n, 0.25) or backend.gemm(a, b, out, 0, c.addressof(plan)) or backend.sync():
                raise RuntimeError(f"{name} rejected {dimensions}, {dtype}, {mode}, {layout}")
            for row, col in points:
                expected = 0.25 if mode != FORWARD else 0
                for t in range(k):
                    expected += (a_value(t, row) if ta else a_value(row, t)) * (
                        b_value(col, t) if tb else b_value(t, col))
                if host.copy(c.addressof(sample), out+4*(row*n+col), 4, 2):
                    raise RuntimeError("CUDA download failed")
                if sample[0] != expected:
                    raise AssertionError((name, dimensions, dtype, mode, layout, row, col, sample[0], expected))
        pairs = list(backends.items())
        for trial in range(trials):
            for name, backend in pairs[trial % len(pairs):]+pairs[:trial % len(pairs)]:
                if backend.fill(out, m*n, 0.0) or backend.sync():
                    raise RuntimeError("CUDA timing setup failed")
                started = perf_counter_ns()
                for _ in range(iterations):
                    if backend.gemm(a, b, out, 0, c.addressof(plan)):
                        raise RuntimeError(f"{name} GEMM launch failed")
                if backend.sync():
                    raise RuntimeError(f"{name} asynchronous GEMM failed")
                counts[name].append((perf_counter_ns()-started)/(iterations*1000))
    finally:
        for address in reversed(addresses):
            host.free(address)
    return {name: median(times) for name, times in counts.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cuda-bin", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--cublas", type=Path, required=True)
    parser.add_argument("--cublaslt", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    import os
    with os.add_dll_directory(str(args.cuda_bin.resolve())):
        backends = {name: Backend(getattr(args, name)) for name in ("native", "cublas", "cublaslt")}
        cases = [
            ("small-fp32", (32, 32, 32), F32, FORWARD, "dense"),
            ("small-fp16", (48, 64, 64), F16, FORWARD, "dense"),
            ("fp32-threshold", (128, 256, 128), F32, FORWARD, "dense"),
            ("dense-fp32", (512, 512, 512), F32, FORWARD, "dense"),
            ("dense-fp16", (768, 768, 768), F16, FORWARD, "dense"),
            ("dense-bf16", (768, 768, 768), BF16, FORWARD, "dense"),
            ("partial-tile", (449, 513, 577), F16, FORWARD, "dense"),
            ("strided-row-padding", (512, 512, 512), F16, FORWARD, "row-padding"),
            ("strided-column-step", (384, 384, 448), F16, FORWARD, "column-step"),
            ("input-gradient", (512, 384, 640), F32, INPUT_GRAD, "dense"),
            ("weight-gradient-strided", (384, 512, 640), F16, WEIGHT_GRAD, "row-padding"),
        ]
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["workload", "rows", "inner", "cols", "native_us", "cublas_us", "cublaslt_us"])
            for name, dimensions, dtype, mode, layout in cases:
                times = measure(backends, dimensions, dtype, mode, layout, 40, 9)
                writer.writerow([name, *dimensions, *(f"{times[key]:.3f}" for key in backends)])
                stream.flush()
                print(name, times, flush=True)


if __name__ == "__main__":
    main()
