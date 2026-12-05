"""Compare native and optional cuBLASLt CUDA backward GEMM on Windows."""
import argparse
from contextlib import ExitStack
import csv
import ctypes as c
import math
import os
from pathlib import Path
import struct
import sys
from time import perf_counter_ns


def function(lib, name, types, result=c.c_int):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = types, result
    return fn


def checked(fn, *args):
    status = fn(*args)
    if status != 0:
        raise RuntimeError(f"{fn.__name__} returned {status}")


def padded(values, rows, cols, padding, step):
    pitch = cols*step+padding
    backing = [math.nan]*(rows*pitch)
    for row in range(rows):
        first = row*pitch
        backing[first:first+cols*step:step] = values[row*cols:(row+1)*cols]
    return backing, pitch


def encode(values, dtype):
    if dtype == 3:
        return (c.c_float*len(values))(*values)
    if dtype == 1:
        return (c.c_uint16*len(values))(*(struct.unpack("<H", struct.pack("<e", x))[0] for x in values))
    return (c.c_uint16*len(values))(*(struct.unpack("<I", struct.pack("<f", x))[0] >> 16 for x in values))


def compare(cuda, functions, writer, shape, mode, layout):
    m, k, n = shape
    label, at, bt, apad, bpad, step = layout
    a = [((i*5) % 17-8)/16 + ((i % 3)*2**-17 if at == 3 else 0) for i in range(m*k)]
    b = [((i*7) % 19-9)/16 - ((i % 5)*2**-18 if bt == 3 else 0) for i in range(k*n)]
    if mode == 1:
        left, ar = padded(a, m, k, apad, step)
        right, br = padded([b[j*n+col] for col in range(n) for j in range(k)], n, k, bpad, step)
    else:
        left, ar = padded([a[row*k+j] for j in range(k) for row in range(m)], k, m, apad, step)
        right, br = padded(b, k, n, bpad, step)
    plan = (c.c_int64*13)(m, k, n, at, bt, 3, 0, mode, ar, step, br, step, 1)
    with ExitStack() as cleanup:
        def upload(host):
            ptr = c.c_void_p()
            checked(cuda.cudaMalloc, c.byref(ptr), c.sizeof(host))
            cleanup.callback(checked, cuda.cudaFree, ptr)
            checked(cuda.cudaMemcpy, ptr, c.addressof(host), c.sizeof(host), 1)
            return ptr.value

        x, y = upload(encode(left, at)), upload(encode(right, bt))
        seed = (c.c_float*(m*n))(*([0.25]*(m*n)))
        outputs = [upload(seed) for _ in functions]
        start, stop = c.c_void_p(), c.c_void_p()
        for event in (start, stop):
            checked(cuda.cudaEventCreate, c.byref(event))
            cleanup.callback(checked, cuda.cudaEventDestroy, event)

        def run(lane):
            checked(functions[lane], x, y, outputs[lane], 0, c.addressof(plan))

        values = (c.c_float*(m*n))()
        reference = []
        for lane, output in enumerate(outputs):
            run(lane)
            checked(cuda.cudaMemcpy, c.addressof(values), output, c.sizeof(values), 2)
            if lane == 0:
                reference = list(values)
            elif not all(math.isclose(x, y, abs_tol=7e-6, rel_tol=7e-6) for x, y in zip(values, reference)):
                raise AssertionError((shape, mode, label, "baseline parity"))
            for row in (0, m//2, m-1):
                for col in (0, n//2, n-1):
                    want = 0.25 + sum(a[row*k+j]*b[j*n+col] for j in range(k))
                    if not math.isclose(values[row*n+col], want, abs_tol=7e-6, rel_tol=7e-6):
                        raise AssertionError((shape, mode, label, row, col, values[row*n+col], want))
            for _ in range(8):
                run(lane)
        for trial in range(9):
            for lane in (trial%2, 1-trial%2):
                checked(cuda.cudaDeviceSynchronize)
                begin = perf_counter_ns()
                checked(cuda.cudaEventRecord, start, None)
                for _ in range(32):
                    run(lane)
                checked(cuda.cudaEventRecord, stop, None)
                checked(cuda.cudaEventSynchronize, stop)
                wall = (perf_counter_ns()-begin)/32000
                elapsed = c.c_float()
                checked(cuda.cudaEventElapsedTime, c.byref(elapsed), start, stop)
                writer.writerow(("NT" if mode == 1 else "TN", *shape, label,
                                 ("baseline", "optimized")[lane], trial+1,
                                 round(wall, 3), round(elapsed.value*1000/32, 3)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cuda-root", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--optimized", type=Path, required=True)
    args = parser.parse_args()
    runtimes = sorted(args.cuda_root.rglob("cudart64*.dll"))
    if os.name != "nt" or not runtimes:
        parser.error("Windows and a CUDA runtime DLL are required")
    libs = runtimes + list(args.cuda_root.rglob("cublasLt64*.dll"))
    with ExitStack() as cleanup:
        for directory in {path.parent for path in libs}:
            cleanup.enter_context(os.add_dll_directory(str(directory.resolve())))
        cuda = c.CDLL(str(runtimes[0].resolve()))
        ptr, size = c.c_void_p, c.c_size_t
        for name, types in (
            ("cudaMalloc", (c.POINTER(ptr), size)), ("cudaFree", (ptr,)),
            ("cudaMemcpy", (ptr, ptr, size, c.c_int)), ("cudaDeviceSynchronize", ()),
            ("cudaEventCreate", (c.POINTER(ptr),)), ("cudaEventDestroy", (ptr,)),
            ("cudaEventRecord", (ptr, ptr)), ("cudaEventSynchronize", (ptr,)),
            ("cudaEventElapsedTime", (c.POINTER(c.c_float), ptr, ptr)),
        ):
            function(cuda, name, types)
        libraries = [c.CDLL(str(path.resolve())) for path in (args.baseline, args.optimized)]
        functions = [function(lib, "tz_gpu_typed_gemm_strided", (c.c_int64,)*5, c.c_int64)
                     for lib in libraries]
        if c.cast(functions[0], ptr).value == c.cast(functions[1], ptr).value:
            parser.error("baseline and optimized must be different libraries")
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(("orientation", "m", "k", "n", "layout", "variant", "trial", "wall_us", "event_us"))
        for shape in ((128, 128, 256), (384, 256, 512), (384, 512, 512)):
            for mode in (1, 2):
                for layout in (
                    ("fp32-padded", 3, 3, 8, 16, 1),
                    ("fp16-contiguous", 1, 1, 0, 0, 1),
                    ("bf16-padded", 2, 2, 16, 8, 1),
                    ("mixed-fp16-padded", 3 if mode == 1 else 1, 1 if mode == 1 else 3, 8, 16, 1),
                    ("mixed-bf16-padded", 3 if mode == 1 else 2, 2 if mode == 1 else 3, 8, 16, 1),
                    ("fp32-interleaved", 3, 3, 8, 16, 2),
                ):
                    compare(cuda, functions, writer, shape, mode, layout)
                    sys.stdout.flush()


if __name__ == "__main__":
    main()
