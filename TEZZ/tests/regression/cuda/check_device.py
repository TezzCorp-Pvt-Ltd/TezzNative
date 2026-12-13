"""Build the complete CUDA library and execute independent real-device oracles.

No host extraction, CUDA qualifier shim, CPU fallback, or automatic skip is
used. Missing toolkit/device, compilation errors and numerical failures fail.
"""
import argparse
import ctypes as c
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SDK = ROOT.parent / "TEZZC"
SOURCE = SDK / "lib/tzgpu_kernels.cu"
sys.path.insert(0, str(ROOT.parent / "tools"))
from generate_vm_bindings import source_with_local_includes


def signatures():
    text = source_with_local_includes(SOURCE)
    return {name: ([] if args.strip() in ("", "void") else
                   [c.c_double if part.strip().startswith("double") else c.c_int64
                    for part in args.split(",")])
            for name, args in re.findall(r"TZ_EXPORT int64_t (tz_\w+)\((.*?)\)\s*\{", text, re.S)}


def gelu(x):
    return 0.5*x*(1+math.tanh(math.sqrt(2/math.pi)*(x+0.044715*x*x*x)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cuda-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT/"build/verification/cuda-device")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--native-abi", action="store_true")
    parser.add_argument("--arch", default="sm_75", help="Explicit SM build target (default: tested GTX1650 sm_75)")
    args = parser.parse_args()
    out, cuda = args.out.resolve(), args.cuda_root.resolve()
    out.mkdir(parents=True, exist_ok=True)
    library = args.library.resolve() if args.library else out/("tzgpu.dll" if os.name == "nt" else "libtzgpu.so")
    records, called = [], set()
    report = {"full_cuda_build": not bool(args.library), "real_device_required": True,
              "provided_library": bool(args.library), "architecture": args.arch,
              "native_x64_abi": args.native_abi, "source_sha256": {}, "results": records}
    for path in [SOURCE, *sorted((SOURCE.parent/"tzgpu").glob("*.cuh"))]:
        report["source_sha256"][str(path.relative_to(ROOT.parent))] = hashlib.sha256(path.read_bytes()).hexdigest()
    env = dict(os.environ)
    env["PATH"] = str(cuda/"bin") + os.pathsep + env.get("PATH", "")
    libraries = cuda/("lib64" if (cuda/"lib64").exists() else "lib")
    env["LD_LIBRARY_PATH"] = str(libraries) + ":/usr/lib/wsl/lib:" + env.get("LD_LIBRARY_PATH", "")
    if not re.fullmatch(r"sm_[0-9]+[a-z]?", args.arch):
        parser.error("--arch must specify a CUDA SM architecture")
    if not args.library:
        nvcc = cuda/"bin"/("nvcc.exe" if os.name == "nt" else "nvcc")
        command = [str(nvcc), "-std=c++17", "-O2", "-arch="+args.arch, "-shared", "--cudart=shared",
                   str(SOURCE), "-o", str(library)]
        if os.name == "nt":
            command += ["-Xcompiler=/Zc:preprocessor"]
        else:
            command += ["-Xcompiler", "-fPIC", "-L"+str(libraries), "-Xlinker", "-rpath,"+str(libraries)]
        if args.native_abi:
            command += ["-DTN_NATIVE_X64_ABI=1"]
        built = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
        report["build"] = {"command": command, "exit": built.returncode, "stdout": built.stdout, "stderr": built.stderr}
        if built.returncode:
            report["summary"] = {"pass": 0, "fail": 1}
            (out/"results.json").write_text(json.dumps(report, indent=2)+"\n")
            print(built.stdout+built.stderr)
            return 1
    report["library_sha256"] = hashlib.sha256(library.read_bytes()).hexdigest()
    types = signatures()
    dll_directories = []
    if os.name == "nt":
        runtime_paths = sorted((cuda/"bin").glob("**/cudart64*.dll"))
        if not runtime_paths:
            raise RuntimeError("CUDA shared runtime DLL is missing")
        for directory in {library.parent, runtime_paths[-1].parent}:
            dll_directories.append(os.add_dll_directory(str(directory)))
    if args.native_abi and os.name != "nt":
        # ctypes uses the host ABI. This adapter calls every actual exported
        # function using the Win64 ABI required by generated Tezz x64 programs.
        adapter = out/"abi_adapter.c"
        body = ["#include <stdint.h>\n"]
        for name, parameters in types.items():
            decl = ",".join(("double" if kind == c.c_double else "int64_t")+f" a{i}" for i,kind in enumerate(parameters)) or "void"
            vals = ",".join(f"a{i}" for i in range(len(parameters)))
            body.append(f"extern __attribute__((ms_abi)) int64_t {name}({decl});\n")
            body.append(f"int64_t oracle_{name}({decl}){{return {name}({vals});}}\n")
        adapter.write_text("".join(body))
        bridge = out/"abi_adapter.so"
        compiled = subprocess.run(["gcc","-shared","-fPIC",str(adapter),str(library),"-Wl,-rpath,"+str(library.parent),"-o",str(bridge)],
                                  capture_output=True,text=True,env=env,timeout=60)
        if compiled.returncode:
            raise RuntimeError(compiled.stdout+compiled.stderr)
        loaded = c.CDLL(str(bridge))
    else:
        loaded = c.CDLL(str(library))
    runtime = c.CDLL(str(libraries/"libcudart.so" if os.name != "nt" else runtime_paths[-1]))
    functions = {}
    for name, parameters in types.items():
        fn = getattr(loaded, ("oracle_" if args.native_abi and os.name != "nt" else "")+name)
        fn.argtypes, fn.restype = parameters, c.c_int64
        functions[name] = fn

    def call(name, *values):
        if not name.startswith("tz_"):
            name = "tz_gpu_"+name
        called.add(name)
        return functions[name](*values)

    def checked(name, *values):
        status = call(name, *values)
        assert status == 0, (name, status)
        return status

    def sync():
        checked("tz_cuda_sync")
        if runtime:
            assert runtime.cudaDeviceSynchronize() == 0, "CUDA asynchronous execution failed"

    allocated = []
    def upload(values, kind=c.c_float):
        host = (kind*len(values))(*values)
        pointer = call("tz_cuda_malloc", c.sizeof(host))
        assert pointer, "CUDA allocation failed"
        allocated.append(pointer)
        checked("tz_cuda_memcpy", pointer, c.addressof(host), c.sizeof(host), 1)
        return pointer

    def download(pointer, count, kind=c.c_float):
        sync()
        host = (kind*count)()
        checked("tz_cuda_memcpy", c.addressof(host), pointer, c.sizeof(host), 2)
        return list(host)

    def close(actual, expected, tol=2e-5):
        assert len(actual) == len(expected)
        for i,(got,wanted) in enumerate(zip(actual,expected)):
            assert math.isclose(got,wanted,rel_tol=tol,abs_tol=tol), (i,got,wanted)

    def case(name, fn):
        record = {"case": name, "status": "fail"}
        try:
            fn()
            record["status"] = "pass"
        except (AssertionError, RuntimeError, ValueError) as error:
            record["error"] = str(error)
        finally:
            for pointer in allocated:
                checked("tz_cuda_free", pointer)
            allocated.clear()
        records.append(record)
        print(name,record["status"],record.get("error",""),flush=True)

    def memory():
        assert call("tz_cuda_backend_kind") == 1
        assert call("tz_cuda_device_count") > 0
        checked("tz_cuda_set_device",0)
        assert call("tz_cuda_current_device") == 0
        buffer = call("tz_cuda_malloc", c.sizeof(c.c_float))
        assert buffer != 0
        host_value = c.c_float(13.0)
        checked("tz_cuda_memcpy_on", buffer, c.addressof(host_value), c.sizeof(host_value), 1, 0)
        assert call("tz_cuda_free_on", buffer, -1) < 0
        host_value.value = 0.0
        assert call("tz_cuda_memcpy_on", c.addressof(host_value), buffer, c.sizeof(host_value), 2, -1) < 0
        checked("tz_cuda_memcpy_on", c.addressof(host_value), buffer, c.sizeof(host_value), 2, 0)
        assert host_value.value == 13.0
        checked("tz_cuda_free_on", buffer, 0)
        assert call("tz_cuda_current_device") == 0
        assert call("tz_cuda_mem_total") >= call("tz_cuda_mem_free") > 0
        assert call("tz_gpu_info") > 0
        a=upload([1,2,3]);b=upload([0,0,0])
        checked("tz_cuda_memcpy",b,a,12,3)
        close(download(b,3),[1,2,3])
        assert call("tz_cuda_malloc", 1 << 49) == 0
        checked("fill_f32", b, 3, 7.0)
        close(download(b, 3), [7.0, 7.0, 7.0])
    case("device_memory",memory)

    def strided_rows():
        src, dst = upload([1,2,3,4]), upload([-1]*6)
        assert call("tz_cuda_copy_rows_on", dst, src, 8, 4, 2, 0) < 0
        checked("tz_cuda_copy_rows_on", dst, src, 8, 12, 2, 0)
        close(download(dst,6), [1,2,-1,3,4,-1])
    case("strided_rows_preserve_padding", strided_rows)

    def affine_replay():
        x, w, b = upload([1,2,-1,3]), upload([2,-1,1,2]), upload([-2,1])
        y, ids = upload([0]*4), upload([-1,-1], c.c_int32)
        checked("affine_relu", x, w, b, y, 2, 2, 2)
        close(download(y,4), [2,4,0,8])
        checked("argmax_rows_f32", y, ids, 2, 2)
        assert download(ids,2,c.c_int32) == [1,1]
        # TzGraphCommand with TN_TENSOR_LINEAR and ReLU. Replay after a new input.
        left, result = upload([0]*4), upload([0]*4)
        command = (c.c_int64*10)(7,left,w,b,y,2,2,2,1,0)
        graph = call("graph_create", c.addressof(command), 1)
        assert graph
        try:
            for source, expected in [(x,[2,4,0,8]), (upload([4,0,2,1]),[6,0,3,1])]:
                copy = (c.c_int64*3)(source,left,16)
                checked("graph_run", graph,c.addressof(copy),1,y,result,16)
                close(download(result,4),expected)
        finally:
            checked("graph_free",graph)
    case("affine_relu_argmax_and_graph_replay", affine_replay)

    def sparse_product():
        topology = upload([0,2,3,0,2,1],c.c_int32)
        values, rhs, y = upload([2,-1,3]), upload([1,2,3,4,5,6]), upload([0]*4)
        checked("csr_floating",topology,values,rhs,y,0,0,0,2,3,2,3,3)
        close(download(y,4),[-3,-2,9,12])
        dy,dv,db = upload([1,2,3,4]),upload([0]*3),upload([0]*6)
        checked("csr_floating",topology,values,rhs,0,dy,dv,db,2,3,2,3,3)
        close(download(dv,3),[5,17,25])
        close(download(db,6),[2,4,9,12,-1,-2])
    case("csr_forward_backward", sparse_product)

    def normalization_owned():
        inv, grad = upload([0,0]), upload([1,1])
        checked("inverse_std_f32",upload([3,8]),inv,upload([0]),2,1.0)
        close(download(inv,2),[0.5,1/3])
        checked("inverse_std_grad_f32",inv,upload([2,2]),grad,2)
        close(download(grad,2),[0.875,1-1/27])
        for kind, suffix in [(c.c_float,"f32"),(c.c_double,"f64")]:
            y = upload([0,0],kind)
            checked("typed_norm_owned_"+suffix,upload([1,3],kind),upload([2,1],kind),
                    upload([1,-1],kind),y,1,2,3.0)
            close(download(y,2,kind),[0,-0.5])
    case("owned_norm_and_inverse_std", normalization_owned)

    def top_one():
        class Sampling(c.Structure):
            _fields_ = [("temperature",c.c_double),("top_p",c.c_double),
                        ("top_k",c.c_int64),("seed",c.c_int64)]
        settings = Sampling(1.0,1.0,1,42)
        words = call("sample_words",4,c.addressof(settings))
        assert 0 < words < 1048576
        out = upload([-1],c.c_int32)
        checked("sample_f32",upload([0,-1,8,3]),out,4,upload([0]*words),words,c.addressof(settings),1)
        assert download(out,1,c.c_int32) == [2]
    case("top_one_sampling", top_one)

    def packed_weights():
        # Q8_0 stores a half scale per 32 signed bytes. The two APIs take
        # different matrix layouts, so use different signs in each column.
        x, bias, out = upload([1]*32), upload([1,-1]), upload([0,0])
        def block(values):
            return struct.pack("<e32b",0.5,*values)
        cols = upload(block([2]*32)+block([-4]*32),c.c_uint8)
        rows = upload(block([2,-4]*16)*2,c.c_uint8)
        checked("q8_linear",x,rows,bias,out,1,32,2)
        close(download(out,2),[33,-65])
        checked("q8_output_rows",x,cols,bias,out,1,32,2)
        close(download(out,2),[33,-65])
        table = upload([0]*64)
        checked("q8_embedding",cols,upload([1,0],c.c_int32),table,2,2,32)
        close(download(table,64),[-2]*32+[1]*32)

        # INT8 has a float scale. Check the final short block and fused ReLU.
        packed = b"".join(struct.pack("<f32b",0.5,*([v]*3+[0]*29)) for v in (2,-4))
        checked("int8_linear",upload([1]*3),upload(packed,c.c_uint8),bias,out,upload([0]*9),1,3,2,1)
        close(download(out,2),[4,0])

        # NF4 extremes (+1,-1) with a shared scale of 2, in row-major order.
        nf4 = upload(struct.pack("<IIf",0x0f0f,255,2.0),c.c_uint8)
        checked("nf4_linear",upload([1,2]),nf4,bias,out,1,2,2,0)
        close(download(out,2),[7,-7])
        # Backward accumulates into an existing gradient buffer.
        gradient = upload([1,3])
        checked("nf4_linear",upload([1,2]),nf4,0,gradient,1,2,2,1)
        close(download(gradient,2),[-1,1])
    case("packed_int8_q8_nf4", packed_weights)

    def cache_attention():
        # Zero scores give uniform probabilities across two pages.
        query, out = upload([0,0]),upload([0,0])
        keys, values = upload([0]*4),upload([0]*4)
        checked("kv8_append",keys,upload([1,1,-1,1]),1,2,2,2,0)
        checked("kv8_append",values,upload([2,-2,4,4]),1,2,2,2,0)
        checked("kv8_attention",query,keys,values,out,upload([0]*2),1,1,1,2,2,1)
        close(download(out,2),[3,1])
        pages = [upload([1,1]),upload([2,-2]),upload([-1,1]),upload([4,4])]
        checked("paged_attention",query,upload(pages,c.c_int64),out,upload([0]*2,c.c_double),
                1,1,1,1,2,1,0,1)
        close(download(out,2),[3,1])
        host = (c.c_int64*4)(*pages)
        checked("paged_attention_inline",query,c.addressof(host),out,1,1,1,1,2,1,0)
        close(download(out,2),[3,1])
    case("kv8_and_two_page_attention", cache_attention)

    for suffix,kind in [("_f32",c.c_float),("",c.c_double)]:
        for operation in ["add","mul"] + (["sub"] if suffix else []):
            def binary(operation=operation,suffix=suffix,kind=kind):
                xs=[(i%19-9)/5 for i in range(513)];ys=[(i%13-6)/7 for i in range(513)]
                a,b,d=upload(xs,kind),upload(ys,kind),upload([0]*513,kind)
                checked(operation+suffix,a,b,d,513)
                expected=[x+y if operation=='add' else x-y if operation=='sub' else x*y for x,y in zip(xs,ys)]
                close(download(d,513,kind),expected,2e-5 if suffix else 1e-12)
            case(operation+suffix,binary)
        for operation in ["relu","sigmoid","gelu","scale"] + (["tanh","leaky_relu"] if suffix else []):
            def unary(operation=operation,suffix=suffix,kind=kind):
                xs=[-5,-2,-0.5,0,0.5,2,5];a,d=upload(xs,kind),upload([0]*7,kind)
                extra=[0.2] if operation in ('scale','leaky_relu') else []
                checked(operation+suffix,a,d,7,*extra)
                expected=[max(0,x) if operation=='relu' else 1/(1+math.exp(-x)) if operation=='sigmoid' else gelu(x) if operation=='gelu' else x*0.2 if operation=='scale' else math.tanh(x) if operation=='tanh' else max(x,x*0.2) for x in xs]
                close(download(d,7,kind),expected,2e-5 if suffix else 1e-12)
            case(operation+suffix,unary)
        def softmax(suffix=suffix,kind=kind):
            xs=[10000,10001,9998,-10000,-10001,-9999];a=upload(xs,kind)
            checked('softmax'+suffix,a,2,3)
            expected=[]
            for row in [xs[:3],xs[3:]]:
                ex=[math.exp(x-max(row)) for x in row];expected += [x/sum(ex) for x in ex]
            close(download(a,6,kind),expected,2e-5 if suffix else 1e-12)
        case('softmax'+suffix,softmax)

    def edits():
        a=upload([-2,1,3,5]);b=upload([0]*4)
        checked('copy_f32',a,b,4);close(download(b,4),[-2,1,3,5])
        checked('axpy_f32',b,a,0.5,4);close(download(b,4),[-3,1.5,4.5,7.5])
        checked('clamp_f32',b,4,-1,2);close(download(b,4),[-1,1.5,2,2])
        checked('fill_f32',b,4,7.5);close(download(b,4),[7.5]*4)
        bias=upload([1,-2]);checked('add_bias_f32',b,bias,2,2);close(download(b,4),[8.5,5.5,8.5,5.5])
    case('editing',edits)

    def typed_tensor_kernels():
        a, b, out = upload([1, 2]), upload([2, 4, 8]), upload([0]*6)
        # Two axes with shapes [2, 1] and [1, 3].
        plan = (c.c_int64*21)()
        plan[11:14] = [2, 2, 3]
        plan[15:21] = [2, 1, 0, 3, 0, 1]
        checked('typed_binary_f32', a, b, out, 6, 2, c.addressof(plan))
        close(download(out, 6), [3, 5, 9, 4, 6, 10])
        checked('typed_binary_f32', a, b, out, 6, 5, c.addressof(plan))
        close(download(out, 6), [0.5, 0.25, 0.125, 1, 0.5, 0.25])
        plan[17] = 5
        assert call('typed_binary_f32', a, b, out, 6, 2, c.addressof(plan)) < 0
        assert call('typed_binary_f32', a, b, a, 2, 2, 0) < 0
        source = upload([-3, -1, 0, 1, 3, float('-inf')])
        checked('typed_activation_f32', source, out, 6, 10)
        close(download(out, 6), [v*0.5*math.erfc(-v/math.sqrt(2)) for v in (-3, -1, 0, 1, 3)]+[-0.0])
        assert call('typed_activation_f32', source, out, 6, 12) < 0
        checked('typed_transpose_f32', upload(range(6)), out, 6, 2, 3)
        close(download(out, 6), [0, 3, 1, 4, 2, 5])
        assert call('typed_transpose_f32', source, out, 6, 4, 2) < 0
        special = upload([math.inf, -1, math.inf, -math.inf, -math.inf, -math.inf])
        checked('softmax_f32', special, 2, 3)
        close(download(special, 6), [0.5, 0, 0.5, 1/3, 1/3, 1/3])
    case('typed_tensor_kernels', typed_tensor_kernels)

    def typed_tensor_gradients():
        a, b, dy = upload([1, 2]), upload([2, 4, 8]), upload([1]*6)
        da, db = upload([0, 0]), upload([0, 0, 0])
        plan = (c.c_int64*21)()
        plan[11:14] = [2, 2, 3]
        plan[15:21] = [2, 1, 0, 3, 0, 1]
        checked('typed_binary_backward_f32', a, b, dy, da, db, 6, 5, c.addressof(plan))
        close(download(da, 2), [7/8, 7/8])
        close(download(db, 3), [-3/4, -3/16, -3/64])
        assert call('typed_binary_backward_f32', a, b, dy, a, db, 6, 5, c.addressof(plan)) < 0
        square = upload([0, 0])
        checked('typed_binary_backward_f32', a, a, dy, square, square, 2, 4, 0)
        close(download(square, 2), [2, 4])
        x_values = [-math.inf, -1, 0, 1, 3, math.inf]
        x, y, dx = upload(x_values), upload([0]*6), upload([0]*6)
        checked('typed_unary_backward_f32', x, y, dy, dx, 6, 10, 0, 0)
        close(download(dx, 6), [0]+[0.5*math.erfc(-v/math.sqrt(2)) +
                                    v*math.exp(-0.5*v*v)/math.sqrt(2*math.pi)
                                    for v in x_values[1:5]]+[1])
        upstream = upload([1, 2, 3, 4, 5, 6])
        transposed = upload([0]*6)
        checked('typed_unary_backward_f32', x, y, upstream, transposed, 6, 8, 2, 3)
        close(download(transposed, 6), [1, 3, 5, 2, 4, 6])
        assert call('typed_unary_backward_f32', x, y, dy, dx, 6, 8, 4, 2) < 0
        loss, scalar = upload([0]), upload([0], c.c_double)
        checked('typed_reduce_f32', upstream, loss, 6, 1, 0)
        checked('typed_reduce_f32', upstream, scalar, 6, 0, 1)
        close(download(loss, 1), [3.5])
        close(download(scalar, 1, c.c_double), [21])
        cancellation = upload([1e30, *([1.0]*8192), -1e30])
        checked('typed_reduce_f32', cancellation, scalar, 8194, 0, 1)
        close(download(scalar, 1, c.c_double), [8192])
        checked('typed_reduce_backward_f32', loss, transposed, 6, 1)
        close(download(transposed, 6), [i+3.5/6 for i in (1, 3, 5, 2, 4, 6)])
        target = upload([2, 3])
        checked('typed_mse_f32', a, target, scalar, 2, 1)
        close(download(scalar, 1, c.c_double), [1])
        expected_grad = upload([0, 0])
        checked('typed_mse_backward_f32', a, target, dy, square, expected_grad, 2)
        close(download(square, 2), [1, 3])
        close(download(expected_grad, 2), [1, 1])
        checked('typed_mse_backward_f32', a, target, 0, square, 0, 2)
        close(download(square, 2), [-1, -1])
        updated = upload([0, 0])
        checked('typed_sgd_f32', a, square, updated, 2, 0.5)
        close(download(updated, 2), [1.5, 2.5])
        assert call('typed_sgd_f32', a, square, updated, 2, -0.1) < 0
        assert call('typed_reduce_f32', upstream, upstream, 6, 0, 0) < 0
        assert call('typed_reduce_backward_f32', loss, loss, 1, 1) < 0
        values = upload([-1, 0, math.nan, 1])
        upstream = upload([math.inf, math.nan, 1, 4])
        gradient = upload([0]*4)
        checked('typed_unary_backward_f32', values, values, upstream, gradient, 4, 9, 0, 0)
        result = download(gradient, 4)
        assert result[:2] == [0, 0] and math.isnan(result[2]) and result[3] == 4
        softmax = upload([0, 0.25, 0.75])
        upstream = upload([math.inf, 2, 6])
        checked('softmax_accumulate_f32', upstream, softmax, gradient, 1, 3)
        result = download(gradient, 2)
        close(result, [0, -0.75])
    case('typed_tensor_gradients', typed_tensor_gradients)

    def typed_classification():
        rows, cols = 35, 67
        values = [1000+(i%17-8)*0.125 for i in range(rows*cols)]
        weights = [float(i%9) for i in range(rows*cols)]
        x, target = upload(values), upload(weights)
        narrow, wide = upload([0]), upload([0], c.c_double)
        dx, dt, seed = upload([2]*(rows*cols)), upload([-1]*(rows*cols)), upload([2.5])
        loss, expected_dx, expected_dt = 0.0, [], []
        for start in range(0, rows*cols, cols):
            logits, y = values[start:start+cols], weights[start:start+cols]
            gaps = [max(logits)-v for v in logits]
            exps = [math.exp(-gap) for gap in gaps]
            total, mass = sum(exps), sum(y)
            weighted_gap = sum(gap*w for gap, w in zip(gaps, y))/mass
            loss += (math.log(total) + weighted_gap)/rows
            expected_dx.extend((prob/total-w/mass)/rows for prob,w in zip(exps,y))
            expected_dt.extend((gap-weighted_gap)/(mass*rows) for gap in gaps)
        checked('typed_cross_entropy_f32', x, target, wide, rows, cols, 1)
        close(download(wide, 1, c.c_double), [loss], 1e-13)
        checked('typed_cross_entropy_f32', x, target, narrow, rows, cols, 0)
        close(download(narrow, 1), [loss])
        checked('typed_cross_entropy_backward_f32', x, target, 0, dx, 0, rows, cols)
        close(download(dx, rows*cols), expected_dx, 1e-7)
        checked('typed_cross_entropy_backward_f32', x, target, seed, dx, dt, rows, cols)
        close(download(dx, rows*cols), [3.5*v for v in expected_dx], 1e-7)
        close(download(dt, rows*cols), [-1+2.5*v for v in expected_dt], 1e-7)
        edge_logits, edge_target = upload([3e38, -3e38]), upload([0, 1e-38])
        checked('typed_cross_entropy_f32', edge_logits, edge_target, wide, 1, 2, 1)
        close(download(wide, 1, c.c_double), [2*c.c_float(3e38).value], 1e-12)
        bad_logits = upload([0, math.inf])
        for invalid in ([0, 0], [1, -1], [1, math.nan], [1, math.inf]):
            bad = upload(invalid)
            assert call('typed_cross_entropy_f32', edge_logits, bad, narrow, 1, 2, 0) < 0
            assert call('typed_cross_entropy_backward_f32', edge_logits, bad, seed, dx, dt, 1, 2) < 0
        assert call('typed_cross_entropy_f32', bad_logits, edge_target, narrow, 1, 2, 0) < 0
        assert call('typed_cross_entropy_backward_f32', x, target, seed, x, dt, rows, cols) < 0
        close(download(narrow, 1), [loss])
        close(download(dx, rows*cols), [3.5*v for v in expected_dx], 1e-7)
        close(download(dt, rows*cols), [-1+2.5*v for v in expected_dt], 1e-7)
    case('typed_classification', typed_classification)

    def typed_normalization():
        rows, cols, eps = 17, 35, 0.125
        x = [1000+(i%19-9)*0.125 for i in range(rows*cols)]
        w = [(i%9-4)*0.125 for i in range(cols)]
        b = [(i%7-3)*0.25 for i in range(cols)]
        dy = [(i%11-5)*0.125 for i in range(rows*cols)]
        a, weight, bias, upstream = upload(x), upload(w), upload(b), upload(dy)
        out, dx = upload([0]*len(x)), upload([0]*len(x))
        dw, db = upload([0]*cols), upload([0]*cols)
        for centered in (0, 1):
            output, gx, gw, gb = [], [], [0.0]*cols, [0.0]*cols
            for start in range(0, len(x), cols):
                source, g = x[start:start+cols], dy[start:start+cols]
                mean = sum(source)/cols if centered else 0.0
                std = math.sqrt(sum((v-mean)**2 for v in source)/cols+eps)
                z = [(v-mean)/std for v in source]
                scaled = [d*v for d,v in zip(g,w)]
                gmean = sum(scaled)/cols if centered else 0.0
                gdot = sum(d*v for d,v in zip(scaled,z))/cols
                output.extend(v*w[j]+(b[j] if centered else 0) for j,v in enumerate(z))
                gx.extend((v-gmean-z[j]*gdot)/std for j,v in enumerate(scaled))
                for j in range(cols):
                    gw[j] += g[j]*z[j]
                    gb[j] += g[j]
            checked('typed_norm_f32', a, weight, bias if centered else 0, out, rows, cols, eps)
            close(download(out, len(x)), output, 2e-6)
            checked('typed_norm_backward_f32', a, weight, upstream, dx, dw,
                    db if centered else 0, rows, cols, eps, centered, 0)
            checked('typed_norm_backward_f32', a, weight, upstream, dx, dw,
                    db if centered else 0, rows, cols, eps, centered, 1)
            close(download(dx, len(x)), [2*v for v in gx], 2e-6)
            close(download(dw, cols), [2*v for v in gw], 2e-6)
            if centered:
                close(download(db, cols), [2*v for v in gb], 2e-6)
        cancellation = upload([1e30, 1, -1e30])
        checked('typed_norm_backward_f32', 0, 0, cancellation, 0, 0, db, 3, 1, 0, 1, 0)
        close(download(db, 1), [1])
        edge, one, zero = upload([3e38, -3e38]), upload([1, 1]), upload([0, 0])
        checked('typed_norm_f32', edge, one, zero, out, 1, 2, 1e-300)
        close(download(out, 2), [1, -1])
        bad = upload([math.inf, 1])
        assert call('typed_norm_f32', bad, one, zero, out, 1, 2, eps) < 0
        assert call('typed_norm_f32', edge, one, zero, out, 1, 2, 0) < 0
        assert call('typed_norm_backward_f32', edge, one, upstream, edge, 0, 0, 1, 2, eps, 1, 0) < 0
        close(download(out, 2), [1, -1])
        negative_zero = upload([-0.0, 0.0])
        checked('typed_norm_f32', negative_zero, one, 0, out, 1, 2, eps)
        assert math.copysign(1, download(out, 2)[0]) == -1
    case('typed_normalization', typed_normalization)

    def accumulating_gradients():
        x, dy, dx = upload([-1, 2]), upload([2, -3]), upload([5, -2])
        checked('add_scalar_f32', dx, 2, 1.0)
        checked('mul_accumulate_f32', dy, x, dx, 2)
        checked('activation_accumulate_f32', dy, x, dx, 2, 0)
        close(download(dx, 2), [4, -10])
        checked('activation_accumulate_f32', dy, x, dx, 2, 1)
        slope = [(gelu(v + 1e-5) - gelu(v - 1e-5)) / 2e-5 for v in (-1, 2)]
        close(download(dx, 2), [4 + 2*slope[0], -10 - 3*slope[1]])
        probs = upload([0.25, 0.75])
        checked('softmax_accumulate_f32', dy, probs, dx, 1, 2)
        close(download(dx, 2), [4 + 2*slope[0] + 0.9375, -10 - 3*slope[1] - 0.9375])
        assert call('activation_accumulate_f32', dy, x, dx, 2, 2) < 0
        assert call('mul_accumulate_f32', dy, x, dy, 2) < 0
        assert call('softmax_accumulate_f32', dy, probs, dx, 2, 2) < 0
    case('accumulating_gradients', accumulating_gradients)

    def slice_gradients():
        full, compact = upload(range(24)), upload([0]*4)
        shape = [2, 2, 2, 3, 1, 2, 0, 2, 1, 2, 1, 3]
        checked('slice4d_f32', full, compact, *shape, 0)
        close(download(compact, 4), [16, 17, 22, 23])
        checked('slice4d_f32', full, compact, *shape, 1)
        expected = [i*2 if i in (16, 17, 22, 23) else i for i in range(24)]
        close(download(full, 24), expected)
        assert call('slice4d_f32', full, compact, *shape[:-1], 4, 0) < 0
        assert call('slice4d_f32', full, full, *shape, 1) < 0
    case('slice_gradients', slice_gradients)

    def conv2d():
        batch, channels, height, width, outputs, kh, kw, pad, stride = shape = (2, 2, 3, 4, 3, 2, 3, 1, 2)
        oh, ow = (height+2*pad-kh)//stride+1, (width+2*pad-kw)//stride+1
        xs = [(i%11-5)/4 for i in range(batch*channels*height*width)]
        ws = [(i%7-3)/8 for i in range(outputs*channels*kh*kw)]
        bias = [0.25, -0.5, 0.75]
        upstream = [(i%9-4)/4 for i in range(batch*outputs*oh*ow)]
        x, w, b, dy = upload(xs), upload(ws), upload(bias), upload(upstream)
        out = upload([0]*len(upstream))
        dx, dw, db = upload([0.25]*len(xs)), upload([-0.5]*len(ws)), upload([2]*outputs)
        expected, ex, ew, eb = [], [0.25]*len(xs), [-0.5]*len(ws), [2]*outputs
        for n in range(batch):
            for oc in range(outputs):
                for row in range(oh):
                    for col in range(ow):
                        grad = upstream[len(expected)]
                        eb[oc] += grad
                        value = bias[oc]
                        for ic in range(channels):
                            for r in range(kh):
                                for c0 in range(kw):
                                    ih, iw = row*stride-pad+r, col*stride-pad+c0
                                    if 0 <= ih < height and 0 <= iw < width:
                                        xi = ((n*channels+ic)*height+ih)*width+iw
                                        wi = ((oc*channels+ic)*kh+r)*kw+c0
                                        value += xs[xi]*ws[wi]
                                        ex[xi] += grad*ws[wi]
                                        ew[wi] += grad*xs[xi]
                        expected.append(value)
        checked('conv2d_f32', x, w, b, out, *shape)
        close(download(out, len(expected)), expected)
        checked('conv2d_accumulate_f32', dy, x, w, dx, dw, db, *shape)
        close(download(dx, len(ex)), ex)
        close(download(dw, len(ew)), ew)
        close(download(db, len(eb)), eb)
        checked('conv2d_f32', x, w, 0, out, *shape)
        no_bias = [value-bias[i//(oh*ow)%outputs] for i, value in enumerate(expected)]
        close(download(out, len(expected)), no_bias)
        checked('conv2d_accumulate_f32', dy, x, w, 0, 0, db, *shape)
        close(download(db, outputs), [2*value-2 for value in eb])
        checked('conv2d_bias_grad_f32', dy, db, batch, outputs, oh, ow)
        close(download(db, outputs), [value-2 for value in eb])
        assert call('conv2d_bias_grad_f32', dy, dy, batch, outputs, oh, ow) < 0
        assert call('conv2d_f32', x, w, b, out, *shape[:-1], 0) < 0
        assert call('conv2d_f32', x, w, b, out, *shape[:-2], 2**62, stride) < 0
        assert call('conv2d_f32', x, w, b, x+4, *shape) < 0
        assert call('conv2d_f32', x, w, b, out+4, *shape) < 0
        assert call('conv2d_accumulate_f32', dy, x, w, x, dw, db, *shape) < 0
        assert call('conv2d_accumulate_f32', dy, x, w, dx, dw+4, db, *shape) < 0
        close(download(out, len(expected)), no_bias)
        close(download(dx, len(ex)), ex)
    case('conv2d_forward_and_backward', conv2d)

    def compact_conv2d_weight_reduction():
        # 270 samples per coefficient exercise padding, stride, and a partial block.
        batch, channels, height, width, outputs = 3, 2, 17, 19, 2
        kh, kw, pad, stride = 3, 2, 1, 2
        oh, ow = (height + 2 * pad - kh) // stride + 1, (width + 2 * pad - kw) // stride + 1
        shape = (batch, channels, height, width, outputs, kh, kw, pad, stride)
        inputs = [(i % 17 - 8) / 16 for i in range(batch * channels * height * width)]
        upstream = [(i % 19 - 9) / 32 for i in range(batch * outputs * oh * ow)]
        weight_count = outputs * channels * kh * kw

        def gradients(values):
            expected = [0.0] * weight_count
            for b in range(batch):
                for oc in range(outputs):
                    for y in range(oh):
                        for x in range(ow):
                            seed = upstream[((b * outputs + oc) * oh + y) * ow + x]
                            for ic in range(channels):
                                for ky in range(kh):
                                    for kx in range(kw):
                                        iy, ix = y * stride - pad + ky, x * stride - pad + kx
                                        if 0 <= iy < height and 0 <= ix < width:
                                            i = ((b * channels + ic) * height + iy) * width + ix
                                            w = ((oc * channels + ic) * kh + ky) * kw + kx
                                            expected[w] += values[i] * seed
            return expected

        for dtype, scalar in (("f32", c.c_float), ("f64", c.c_double)):
            values = inputs if dtype == "f32" else [v + (i % 3) * 2**-31 for i, v in enumerate(inputs)]
            x, dy = upload(values, scalar), upload(upstream, scalar)
            w = upload([0] * weight_count, scalar)
            dw = upload([0.25] * weight_count, scalar)
            expected = gradients(values)
            for repeat in (1, 2):
                checked("conv2d_accumulate_" + dtype, dy, x, w, 0, dw, 0, *shape)
                close(download(dw, weight_count, scalar), [0.25 + repeat * v for v in expected], 1e-10)

        # FP16 input in a strided view and FP32 upstream/adjoint.
        padded = [item for value in inputs for item in (value, 123)]
        half = upload([0] * len(padded), c.c_uint16)
        checked("typed_cast_f32_family", upload(padded), half, len(padded), 3, 1)
        shape_spec = (c.c_int64 * 11)(*shape, oh, ow)
        layouts = (c.c_int64 * 54)()
        layouts[:18] = [4, batch, channels, height, width, 0, 0, 0, 0,
                        channels * height * width * 2, height * width * 2, width * 2, 2, 0, 0, 0, 0, 1]
        w, dw = upload([0] * weight_count), upload([0.25] * weight_count)
        checked("typed_vision_strided_backward", 3, upload(upstream), half, w, 0, dw, 0,
                c.addressof(shape_spec), c.addressof(layouts))
        close(download(dw, weight_count), [0.25 + v for v in gradients(inputs)], 1e-10)
    case("compact_conv2d_weight_reduction", compact_conv2d_weight_reduction)

    def maxpool2d():
        left = [-4, -3, -2, -1, 7, 0, 1, 2, 3]
        right = [-5]*9
        x, out, mask = upload(left+right), upload([0]*8), upload([0]*8, c.c_int32)
        shape = (1, 2, 3, 3, 2, 2, 1)
        checked('maxpool2d_f32', x, out, mask, *shape)
        close(download(out, 8), [7]*4+[-5]*4)
        assert download(mask, 8, c.c_int32) == [4, 4, 4, 4, 0, 1, 3, 4]
        dy, dx = upload([1, 2, 3, 4, -1, -2, -3, -4]), upload([0.5]*18)
        checked('maxpool2d_accumulate_f32', dy, mask, dx, 1, 2, 3, 3, 2, 2)
        expected = [0.5]*18
        expected[4], expected[9], expected[10], expected[12], expected[13] = 10.5, -0.5, -1.5, -2.5, -3.5
        close(download(dx, 18), expected)
        checked('maxpool2d_f32', x, out, 0, *shape)
        close(download(out, 8), [7]*4+[-5]*4)
        assert call('maxpool2d_f32', x, out, out, *shape) < 0
        assert call('maxpool2d_f32', x, out, mask, *shape[:-1], 0) < 0
        assert call('maxpool2d_accumulate_f32', dy, mask, x+4, 1, 2, 3, 3, 2, 2) < 0
        assert call('maxpool2d_accumulate_f32', dy, mask, dx, 1, 2, 3, 3, 4, 2) < 0
        close(download(dx, 18), expected)
        invalid = upload([-1, 9, 2**31-1, -2]*2, c.c_int32)
        checked('maxpool2d_accumulate_f32', dy, invalid, dx, 1, 2, 3, 3, 2, 2)
        close(download(dx, 18), expected)
    case('maxpool2d_forward_and_backward', maxpool2d)

    def vision_f64():
        delta = 2**-30
        x = upload([1, 1 + delta, 1 + 2*delta, 1 + 3*delta], c.c_double)
        w, b = upload([2 + delta], c.c_double), upload([delta], c.c_double)
        y = upload([0]*4, c.c_double)
        shape = (1, 1, 2, 2, 1, 1, 1, 0, 1)
        checked('conv2d_f64', x, w, b, y, *shape)
        assert download(y, 4, c.c_double) == [2 + i*delta for i in (2, 4, 6, 8)]
        seed = upload([1, 1, 1, 1], c.c_double)
        dx, dw, db = upload([0]*4, c.c_double), upload([0], c.c_double), upload([0], c.c_double)
        checked('conv2d_accumulate_f64', seed, x, w, dx, dw, db, *shape)
        assert download(dx, 4, c.c_double) == [2 + delta]*4
        assert download(dw, 1, c.c_double) == [4 + 6*delta]
        assert download(db, 1, c.c_double) == [4]
        checked('conv2d_bias_grad_f64', x, db, 1, 1, 2, 2)
        assert download(db, 1, c.c_double) == [4 + 6*delta]
        assert call('conv2d_f64', x, w, b, x + 8, *shape) < 0

        pooled, mask = upload([0], c.c_double), upload([0], c.c_int32)
        checked('maxpool2d_f64', y, pooled, mask, 1, 1, 2, 2, 2, 2, 1)
        assert download(pooled, 1, c.c_double) == [2 + 8*delta]
        assert download(mask, 1, c.c_int32) == [3]
        checked('maxpool2d_accumulate_f64', pooled, mask, dx, 1, 1, 2, 2, 1, 1)
        assert download(dx, 4, c.c_double) == [2 + delta]*3 + [4 + 9*delta]
        assert call('maxpool2d_f64', y, pooled, pooled, 1, 1, 2, 2, 2, 2, 1) < 0
    case('vision_f64', vision_f64)

    def vision_strided():
        conv_shape = (c.c_int64*11)(1, 1, 2, 2, 1, 1, 1, 0, 1, 2, 2)
        pool_shape = (c.c_int64*11)(1, 1, 2, 2, 1, 2, 2, 0, 1, 1, 1)
        layouts = (c.c_int64*54)()
        image = [4, 1, 1, 2, 2, 0, 0, 0, 0, 8, 8, 4, 2, 0, 0, 0, 0, 0]
        layouts[:18] = image
        meta = c.addressof(layouts)
        for dtype, width, scalar in ((3, 4, c.c_float), (4, 8, c.c_double)):
            x = upload([90, 1, 91, 2, 92, 3, 93, 4], scalar) + width
            w, b, out = upload([2], scalar), upload([1], scalar), upload([0]*4, scalar)
            dy = upload([1]*4, scalar)
            dx, dw, db = upload([0]*4, scalar), upload([0], scalar), upload([0], scalar)
            shape = c.addressof(conv_shape)
            layouts[36:54] = [0]*18
            checked('typed_vision_strided', 152, dtype, x, w, b, out, 0, shape, meta)
            assert download(out, 4, scalar) == [3, 5, 7, 9]
            checked('typed_vision_strided_backward', dtype, dy, x, w, dx, dw, db, shape, meta)
            assert download(dx, 4, scalar) == [2]*4
            assert download(dw, 1, scalar) == [10] and download(db, 1, scalar) == [4]
            checked('typed_vision_strided', 155, dtype, x, 0, 0, db, 0, shape, meta)
            assert download(db, 1, scalar) == [10]

            layouts[36:54] = image
            checked('typed_vision_strided', 153, dtype, x, w, x, dx, 0, shape, meta)
            assert download(dx, 4, scalar) == [4, 6, 8, 10]
            checked('typed_vision_strided', 154, dtype, x, w, x, dw, 0, shape, meta)
            assert download(dw, 1, scalar) == [40]
            layouts[36:54] = [0]*18

            pooled, mask = upload([0], scalar), upload([0], c.c_int32)
            shape = c.addressof(pool_shape)
            checked('typed_vision_strided', 156, dtype, x, 0, 0, pooled, mask, shape, meta)
            assert download(pooled, 1, scalar) == [4] and download(mask, 1, c.c_int32) == [3]
            pool_seed = upload([5, 99], scalar) + width
            layouts[18:36] = [4, 1, 1, 1, 1] + [0]*13
            checked('typed_vision_strided', 157, dtype, x, pool_seed, 0, dx, mask, shape, meta)
            assert download(dx, 4, scalar) == [4, 6, 8, 109]
            layouts[18:36] = [0]*18
            assert call('typed_vision_strided', 156, dtype, x+width, 0, 0, pooled, mask, shape, meta) < 0
            layouts[3], layouts[4] = 1, 4
            assert call('typed_vision_strided', 156, dtype, x, 0, 0, pooled, mask, shape, meta) < 0
            layouts[:18] = image

        half, brain = upload([0]*8, c.c_uint16), upload([0], c.c_uint16)
        checked('typed_cast_f32_family', upload([90, 1, 91, 2, 92, 3, 93, 4]), half, 8, 3, 1)
        checked('typed_cast_f32_family', upload([2]), brain, 1, 3, 2)
        y, dx, dw = upload([0]*4), upload([0]*4), upload([0])
        layouts[17], layouts[35] = 1, 2
        shape = c.addressof(conv_shape)
        checked('typed_vision_strided', 152, 3, half+2, brain, 0, y, 0, shape, meta)
        assert download(y, 4) == [2, 4, 6, 8]
        checked('typed_vision_strided_backward', 3, upload([1]*4), half+2, brain, dx, dw, 0, shape, meta)
        assert download(dx, 4) == [2]*4 and download(dw, 1) == [10]
    case('vision_strided', vision_strided)

    for operation in ['relu','sigmoid','tanh','gelu']:
        def backward(operation=operation):
            xs=[-3,-1,-0.2,0.2,1,3];grad=[0.1,-0.3,1,2,-0.2,0.7]
            values=[1/(1+math.exp(-x)) for x in xs] if operation=='sigmoid' else [math.tanh(x) for x in xs] if operation=='tanh' else xs
            a,g,d=upload(values),upload(grad),upload([0]*6)
            checked(operation+'_bwd_f32',g,a,d,6)
            deriv=[(1 if x>0 else 0) if operation=='relu' else s*(1-s) if operation=='sigmoid' else 1-s*s if operation=='tanh' else (gelu(x+1e-5)-gelu(x-1e-5))/2e-5 for x,s in zip(xs,values)]
            close(download(d,6),[g*v for g,v in zip(grad,deriv)])
        case(operation+'_backward',backward)

    def norm():
        xs=[1,2,5,-1,-2,7];g=[0.5,2,-1];b=[1,-0.1,0.2];a=upload(xs);gamma=upload(g);beta=upload(b)
        checked('layernorm_f32',a,gamma,beta,2,3,1e-5)
        expected=[]
        for row in [xs[:3],xs[3:]]:
            mu=sum(row)/3;var=sum((x-mu)**2 for x in row)/3
            expected += [(x-mu)/math.sqrt(var+1e-5)*gg+bb for x,gg,bb in zip(row,g,b)]
        close(download(a,6),expected)
        a64=upload(xs,c.c_double);checked('layer_norm',a64,2,3,1e-5)
        close(download(a64,6,c.c_double),[(expected[i]-b[i%3])/g[i%3] for i in range(6)])
    case('normalization',norm)

    def norm_backward():
        xs=[1,2,5,-1,-2,7];gs=[0.4,-0.2,0.7,1,-2,0.1];gamma=[0.5,2,-1]
        a,g,w,d=upload(xs),upload(gs),upload(gamma),upload([0]*6)
        checked('layernorm_bwd_f32',d,g,a,w,2,3,1e-5)
        def value(vals):
            s=0
            for start in [0,3]:
                row=vals[start:start+3];mu=sum(row)/3;var=sum((x-mu)**2 for x in row)/3
                s+=sum((x-mu)/math.sqrt(var+1e-5)*gamma[j]*gs[start+j] for j,x in enumerate(row))
            return s
        expected=[]
        for i in range(6):
            hi=xs.copy();lo=xs.copy();hi[i]+=1e-4;lo[i]-=1e-4
            expected.append((value(hi)-value(lo))/2e-4)
        close(download(d,6),expected)
    case('layernorm_gradient',norm_backward)

    def batchnorm():
        xs=[1,2,3,4,5,6,7,8];a=upload(xs)
        mean,var,g,b=upload([2,6]),upload([1,4]),upload([2,3]),upload([-1,0.5])
        checked('batchnorm_f32',a,mean,var,g,b,2,2,2,1e-5)
        close(download(a,8),[((v-[2,6][i//2%2])/math.sqrt([1,4][i//2%2]+1e-5)*[2,3][i//2%2]+[-1,0.5][i//2%2]) for i,v in enumerate(xs)])
    case('batchnorm',batchnorm)

    def random():
        count=8192;a=upload([1]*count);mask=upload([0]*count)
        checked('dropout_f32',a,mask,count,0.25,123)
        values=download(a,count);close(values,download(mask,count))
        assert all(v==0 or math.isclose(v,4/3,rel_tol=1e-6) for v in values)
        assert 0.21 < values.count(0)/count < 0.29
        checked('fill_f32',a,count,1);checked('dropout_f32',a,mask,count,0.25,123)
        close(download(a,count),values)
        checked('xavier_init_f32',a,count,8,123)
        values=download(a,count);mean=sum(values)/count;variance=sum((x-mean)**2 for x in values)/count
        assert abs(mean)<0.025 and abs(variance-0.25)<0.02,(mean,variance)
    case('random_kernels',random)

    def embedding():
        idx=upload([2,0,2],c.c_int32);table=upload([1,2,3,4,5,6]);outp=upload([0]*6)
        checked('embedding_f32',idx,table,outp,3,2);close(download(outp,6),[5,6,1,2,5,6])
        grads=upload([1,2,3,4,5,6]);target=upload([0]*6)
        checked('embedding_bwd_f32',idx,grads,target,3,2);close(download(target,6),[3,4,0,0,6,8])
    case('embedding',embedding)

    def transformer():
        xs=[i/4 for i in range(24)];x=upload(xs);checked('rope_f32',x,3,2,4)
        expected=xs.copy()
        for pos in range(3):
            for head in range(2):
                for j in range(2):
                    theta=pos/10000**(2*j/4);i=(pos*2+head)*4+j
                    expected[i]=xs[i]*math.cos(theta)-xs[i+2]*math.sin(theta)
                    expected[i+2]=xs[i]*math.sin(theta)+xs[i+2]*math.cos(theta)
        close(download(x,24),expected)
        scores=upload([0]*18);checked('causal_mask_f32',scores,2,3);values=download(scores,18)
        for i,value in enumerate(values):
            assert value < -1e8 if i%3>(i//3)%3 else value==0
    case('transformer',transformer)

    def losses():
        xs=[10000,9999,9998,1,2,4];labels=[2,1];x=upload(xs);lab=upload(labels,c.c_int32);loss=upload([0]*2);grad=upload([0]*6)
        checked('cross_entropy_f32',x,lab,loss,2,3);checked('cross_entropy_bwd_f32',x,lab,grad,2,3)
        expected=[];deriv=[]
        for row,label in zip([xs[:3],xs[3:]],labels):
            ex=[math.exp(v-max(row)) for v in row];s=sum(ex)
            expected.append(max(row)-row[label]+math.log(s));deriv += [(v/s-(j==label))/2 for j,v in enumerate(ex)]
        close(download(loss,2),expected);close(download(grad,6),deriv)
        probabilities, upstream = upload([0]*6), upload([2, -3])
        checked('cross_entropy_cached_f32', x, lab, loss, probabilities, 2, 3)
        close(download(loss, 2), expected)
        close(download(x, 6), xs)
        checked('cross_entropy_accumulate_f32', upstream, probabilities, lab, grad, 2, 3)
        close(download(grad, 6), [(1 + 2*([2, -3][i//3]))*g for i, g in enumerate(deriv)])
        assert call('cross_entropy_cached_f32', x, lab, loss, x, 2, 3) < 0
        assert call('cross_entropy_accumulate_f32', upstream, probabilities, lab, probabilities, 2, 3) < 0
        a=upload([1,3,-2]);b=upload([2,1,-1]);l=upload([0]*3);g=upload([0]*3)
        checked('mse_loss_f32',a,b,l,3);checked('mse_bwd_f32',a,b,g,3)
        close(download(l,3),[1,4,1]);close(download(g,3),[-2/3,4/3,-2/3])
    case('losses',losses)

    def optimizers():
        p=upload([1,-2]);g=upload([0.3,-0.4]);m=upload([0,0]);v=upload([0,0])
        checked('adam_f32',p,g,m,v,0.01,0.9,0.999,1e-8,0.9,0.999,2)
        close(download(p,2),[0.99,-1.99]);close(download(m,2),[0.03,-0.04]);close(download(v,2),[0.00009,0.00016])
        p2=upload([1,-2]);velocity=upload([0.2,-0.1])
        checked('sgd_f32',p2,g,velocity,0.1,0.9,0.2,2)
        close(download(velocity,2),[0.68,-0.89]);close(download(p2,2),[0.932,-1.911])
    case('optimizers',optimizers)

    def reductions():
        xs=[(i%11-5)/4 for i in range(517)];x=upload(xs);outp=upload([0])
        checked('reduce_sum_sq_f32',x,outp,len(xs));close(download(outp,1),[sum(v*v for v in xs)],1e-4)
        checked('grad_clip_f32',x,len(xs),2,4);close(download(x,len(xs)),[v/2 for v in xs])
        a=upload([1,2,3,4,5,6]);d=upload([10,20,30]);checked('reduce_sum_cols_f32',a,d,2,3);close(download(d,3),[15,27,39])
    case('reductions',reductions)

    def conversions():
        xs=[0,-0.0,1/3,-1e-20,1e20];x=upload(xs,c.c_double);f=upload([0]*5);d=upload([0]*5,c.c_double)
        checked('f64_to_f32',x,f,5);checked('f32_to_f64',f,d,5)
        expected=[c.c_float(v).value for v in xs];close(download(d,5,c.c_double),expected,0)
        assert math.copysign(1,download(d,5,c.c_double)[1]) == -1
        source = upload([1.00048828125, 1.00390625, -0.0, -2.125, 65504.0])
        half, brain, copied = (upload([0]*5, c.c_uint16) for _ in range(3))
        checked('typed_cast_f32_family', source, half, 5, 3, 1)
        checked('typed_cast_f32_family', half, copied, 5, 1, 1)
        assert download(half, 5, c.c_uint16) == download(copied, 5, c.c_uint16)
        checked('typed_cast_f32_family', half, f, 5, 1, 3)
        close(download(f, 5), [1.0, 1.00390625, -0.0, -2.125, 65504.0], 0)
        checked('typed_cast_f32_family', half, brain, 5, 1, 2)
        checked('typed_cast_f32_family', brain, f, 5, 2, 3)
        close(download(f, 5), [1.0, 1.0, -0.0, -2.125, 65536.0], 0)
        assert math.copysign(1, download(f, 5)[2]) == -1
        assert call('typed_cast_f32_family', f, f, 5, 3, 1) < 0
        assert call('typed_cast_f32_family', source, half, 5, 3, 4) < 0
    case('conversions',conversions)

    for name in ['gemm_f32','gemm_nt_f32','gemm_tn_f32','gemm_f64','matmul_tiled']:
        def gemm(name=name):
            m,k,n=17,19,21;av=[(i%13-6)/7 for i in range(m*k)];bv=[(i%11-5)/6 for i in range(k*n)]
            expected=[sum(av[r*k+t]*bv[t*n+col] for t in range(k)) for r in range(m) for col in range(n)]
            aa=[av[r*k+t] for t in range(k) for r in range(m)] if name=='gemm_tn_f32' else av
            bb=[bv[t*n+col] for col in range(n) for t in range(k)] if name=='gemm_nt_f32' else bv
            kind=c.c_double if name in ('gemm_f64','matmul_tiled') else c.c_float
            a,b,d=upload(aa,kind),upload(bb,kind),upload([1]*(m*n),kind)
            extra=[] if name=='matmul_tiled' else [0.75,0.25]
            checked(name,a,b,d,m,k,n,*extra)
            close(download(d,m*n,kind),expected if not extra else [0.75*v+0.25 for v in expected],
                  1e-12 if kind==c.c_double else 2e-5)
        case(name,gemm)

    def typed_gemm():
        m, k, n = 33, 35, 37
        av = [(i % 13 - 6) / 8 for i in range(m * k)]
        bv = [(i % 11 - 5) / 8 for i in range(k * n)]
        bias = [(i % 5 - 2) / 4 for i in range(n)]
        expected = [sum(av[r*k+t] * bv[t*n+col] for t in range(k)) for r in range(m) for col in range(n)]
        a = upload([0] * (m * k), c.c_uint16)
        b = upload([0] * (k * n), c.c_uint16)
        z = upload([0] * (m * n), c.c_uint16)
        checked('typed_cast_f32_family', upload(av), a, m*k, 3, 1)
        checked('typed_cast_f32_family', upload(bv), b, k*n, 3, 2)
        checked('typed_gemm_f32_family', a, b, z, upload(bias), m, k, n, 1, 2, 1, 3, 0)
        out = upload([0] * (m*n))
        checked('typed_cast_f32_family', z, out, m*n, 1, 3)
        close(download(out, m*n), [v + bias[i % n] for i, v in enumerate(expected)], 0)

        # The backward variants transpose one input and accumulate an existing f32 adjoint.
        upstream = [((i*7) % 17 - 8) / 8 for i in range(m*n)]
        dy = upload(upstream)
        da = upload([2] * (m*k))
        db = upload([3] * (k*n))
        checked('typed_gemm_f32_family', dy, b, da, 0, m, n, k, 3, 2, 3, 0, 1)
        checked('typed_gemm_f32_family', a, dy, db, 0, k, m, n, 1, 3, 3, 0, 2)
        close(download(da, m*k),
              [2 + sum(upstream[row*n+i] * bv[t*n+i] for i in range(n)) for row in range(m) for t in range(k)], 0)
        close(download(db, k*n),
              [3 + sum(av[i*k+t] * upstream[i*n+col] for i in range(m)) for t in range(k) for col in range(n)], 0)
        assert call('typed_gemm_f32_family', a, b, a, 0, m, k, n, 1, 2, 1, 0, 0) < 0
        assert call('typed_gemm_f32_family', dy, b, da, 0, m, n, k, 3, 2, 3, 0, 3) < 0
    case('typed_gemm_f32_family', typed_gemm)

    def aligned_backward_gemm():
        m, k, n = 128, 64, 144
        # Include FP32 mantissa bits that would disappear in a TF32 conversion.
        a = [((i*7) % 17 - 8) / 16 + (i % 3) * 2**-17 for i in range(m*k)]
        b = [((i*11) % 19 - 9) / 16 - (i % 5) * 2**-18 for i in range(k*n)]
        sums = [sum(a[row*k+j]*b[j*n+col] for j in range(k)) for row in range(m) for col in range(n)]
        for mode, name in ((1, "gemm_nt_f32"), (2, "gemm_tn_f32")):
            left = [a[row*k+j] for j in range(k) for row in range(m)] if mode == 2 else a
            right = [b[j*n+col] for col in range(n) for j in range(k)] if mode == 1 else b
            x, y = upload(left), upload(right)
            out = upload([0.25]*(m*n))
            checked(name, x, y, out, m, k, n, 0.75, 0.5)
            close(download(out,m*n), [0.75*v+0.125 for v in sums], 2e-6)
            for _ in range(2):
                checked("typed_gemm_f32_family", x, y, out, 0, m, k, n, 3, 3, 3, 0, mode)
            close(download(out,m*n), [2.75*v+0.125 for v in sums], 2e-6)
            unset = upload([math.nan]*(m*n))
            checked(name, x, y, unset, m, k, n, 1.0, 0.0)
            close(download(unset,m*n), sums, 2e-6)
            misaligned = upload([0.0] + left) + 4
            checked(name, misaligned, y, out, m, k, n, 1.0, 0.0)
            close(download(out,m*n), sums, 2e-6)
            nan_input = upload([math.nan] + left[1:])
            checked(name, nan_input, y, out, m, k, n, 0.0, 1.0)
            actual = download(out,m*n)
            assert all(math.isnan(value) for value in actual[:n])
            close(actual[n:], sums[n:], 2e-6)
    case("aligned_backward_gemm", aligned_backward_gemm)

    def backward_gemm_layouts():
        m, k, n = 128, 128, 144
        a = [((i*5) % 17 - 8) / 16 for i in range(m*k)]
        b = [((i*7) % 19 - 9) / 16 for i in range(k*n)]
        precise_a = [value + (i % 3) * 2**-17 for i, value in enumerate(a)]
        precise_b = [value - (i % 5) * 2**-18 for i, value in enumerate(b)]

        def device(values, rows, width, dtype, pad, step=1, offset=0):
            pitch = width*step + pad
            backing = [math.nan]*(offset+rows*pitch)
            for row in range(rows):
                start = offset+row*pitch
                backing[start:start+width*step:step] = values[row*width:(row+1)*width]
            host = upload(backing)
            if dtype == 3:
                return host + 4*offset, pitch
            reduced = upload([0]*len(backing), c.c_uint16)
            checked("typed_cast_f32_family", host, reduced, len(backing), 3, dtype)
            return reduced + 2*offset, pitch

        reference = {}
        for at, bt, apad, bpad, step, offset in (
            (3, 3, 8, 16, 1, 0), (3, 3, 16, 8, 1, 0),
            (1, 1, 0, 0, 1, 0), (2, 2, 16, 8, 1, 0),
            (3, 1, 8, 9, 1, 1), (2, 3, 9, 8, 1, 1),
            (1, 2, 16, 8, 1, 0), (3, 2, 9, 9, 2, 0),
        ):
            left, right = precise_a if at == 3 else a, precise_b if bt == 3 else b
            key = at == 3, bt == 3
            if key not in reference:
                reference[key] = [
                    0.25 + 2*sum(left[row*k+j]*right[j*n+col] for j in range(k))
                    for row in range(m) for col in range(n)
                ]
            for mode in (1, 2):
                transpose_a = [left[row*k+j] for j in range(k) for row in range(m)] if mode == 2 else left
                transpose_b = [right[j*n+col] for col in range(n) for j in range(k)] if mode == 1 else right
                x, ar = device(transpose_a, k if mode == 2 else m, m if mode == 2 else k,
                               at, apad, step, offset if at != 3 else 0)
                y, br = device(transpose_b, n if mode == 1 else k, k if mode == 1 else n,
                               bt, bpad, step, offset if bt != 3 else 0)
                out = upload([0.25]*(m*n))
                spec = (c.c_int64*13)(m,k,n,at,bt,3,0,mode,ar,step,br,step,1)
                for _ in range(2):
                    checked("typed_gemm_strided", x, y, out, 0, c.addressof(spec))
                close(download(out,m*n), reference[key], 4e-6)
                if apad == bpad == 0:
                    contiguous = upload([0.25]*(m*n))
                    for _ in range(2):
                        checked("typed_gemm_f32_family", x, y, contiguous, 0, m, k, n, at, bt, 3, 0, mode)
                    close(download(contiguous,m*n), reference[key], 4e-6)
    case("backward_gemm_layouts", backward_gemm_layouts)

    def typed_mixed_elements():
        def reduced(values, dtype):
            out = upload([0]*len(values), c.c_uint16)
            checked('typed_cast_f32_family', upload(values), out, len(values), 3, dtype)
            return out

        a, b = reduced([2, -1], 1), reduced([0.5, 3, 4], 2)
        out = upload([0]*6)
        da, db = upload([0, 0]), upload([0, 0, 0])
        seed = upload([1, 2, 3, 4, 5, 6])
        plan = (c.c_int64*21)()
        plan[0:6] = [24, 3, 1, 2, 0, 6]
        plan[11:15] = [2, 2, 3, 4]
        plan[15:21] = [2, 1, 0, 3, 0, 1]
        spec = c.addressof(plan)
        checked('typed_mixed_apply', a, b, out, spec)
        close(download(out,6), [1, 6, 8, -0.5, -3, -4], 0)
        checked('typed_mixed_backward', a, b, out, seed, da, db, spec)
        close(download(da,2), [18.5, 41], 0)
        close(download(db,3), [-2, -1, 0], 0)
        assert call('typed_mixed_backward', a, b, out, seed, seed, db, spec) < 0
        plan[17] = 8
        assert call('typed_mixed_apply', a, b, out, spec) < 0

        x = reduced([0, 0, -math.inf, math.inf, math.inf, 0], 1)
        p = upload([0]*6, c.c_uint16)
        dx = upload([0]*6)
        plan[0:8] = [12, 1, 1, 0, 0, 6, 2, 3]
        checked('typed_mixed_apply', x, 0, p, spec)
        checked('typed_cast_f32_family', p, out, 6, 1, 3)
        close(download(out,6), [0.5, 0.5, 0, 0.5, 0.5, 0], 0)
        checked('typed_mixed_backward', x, 0, p, upload([1, 3, 7, 1, 5, 8]), dx, 0, spec)
        close(download(dx,6), [-0.5, 0.5, 0, -1, 1, 0], 0)

        plan[0:8] = [8, 2, 2, 0, 0, 6, 2, 3]
        x = reduced([1, 2, 3, 4, 5, 6], 2)
        checked('typed_mixed_apply', x, 0, p, spec)
        checked('typed_cast_f32_family', p, out, 6, 2, 3)
        close(download(out,6), [1, 4, 2, 5, 3, 6], 0)
        checked('fill_f32', dx, 6, 0)
        checked('typed_mixed_backward', x, 0, p, seed, dx, 0, spec)
        close(download(dx,6), [1, 3, 5, 2, 4, 6], 0)
    case('typed_mixed_elements', typed_mixed_elements)

    def typed_strided_slice():
        layout = (c.c_int64*16)()
        layout[0:2] = [2, 2]
        layout[8:10] = [5, 2]
        for kind, width in ((c.c_uint8, 1), (c.c_uint16, 2), (c.c_float, 4), (c.c_double, 8)):
            x = upload(range(1,11), kind)
            out = upload([0]*4, kind)
            checked('typed_gather', x+width, out, 2, 4, width, c.addressof(layout))
            close(download(out,4,kind), [2,4,7,9], 0)
            assert call('typed_gather', x+5*width, out, 2, 4, width, c.addressof(layout)) < 0
        for kind, width in ((c.c_float, 4), (c.c_double, 8)):
            dy = upload([1,2,3,4], kind)
            dx = upload([5]*10, kind)
            checked('typed_slice_accumulate', dy, dx, 4, 1, 5, 1, 2, 2, width)
            close(download(dx,10,kind), [5,6,5,7,5,5,8,5,9,5], 0)
            assert call('typed_slice_accumulate', dy, dx, 4, 1, 5, 3, 2, 2, width) < 0
        output = upload(range(1,11))
        checked('typed_layout_fill_f32', output+4, 2, 4, c.addressof(layout), 7.0)
        close(download(output,10), [1,7,3,7,5,6,7,8,7,10], 0)
        layout[9] = 0
        assert call('typed_layout_fill_f32', output, 2, 4, c.addressof(layout), 8.0) < 0
        output64 = upload(range(8), c.c_double)
        layout[8], layout[9] = 4, 2
        checked('typed_layout_fill_f64', output64+8, 2, 4, c.addressof(layout), 3.0+2**-30)
        assert download(output64, 8, c.c_double) == [0, 3+2**-30, 2, 3+2**-30, 4, 3+2**-30, 6, 3+2**-30]
    case('typed_strided_slice', typed_strided_slice)

    def typed_indexing():
        wide = 2**53 + 1
        source = upload([wide, 2, 3, 4, 5, 6], c.c_int64)
        indices = upload([2, 0, 2], c.c_int64)
        destination = upload([0]*6, c.c_int64)
        checked('axis_index', destination, source, indices, 0, 2, 3, 1, 3, 8, 8)
        assert download(destination, 6, c.c_int64) == [3, wide, 3, 6, 4, 6]
        updates = upload([10, 11, 12, 20, 21, 22], c.c_int64)
        checked('axis_index', destination, source, indices, updates, 2, 3, 1, 3, 8, 8)
        expected = [11, 2, 12, 21, 5, 22]
        assert download(destination, 6, c.c_int64) == expected
        invalid = upload([2, -1, 0], c.c_int32)
        assert call('axis_index', destination, source, invalid, updates, 2, 3, 1, 3, 8, 4) < 0
        assert download(destination, 6, c.c_int64) == expected
        flags = upload([1, 0, 1, 0, 0, 1], c.c_uint8)
        assert call('mask_count', flags, 6) == 3
        assert call('mask_count', 0, 0) == 0
        assert call('mask_select', destination, source, flags, 6, 2, 8) < 0
        checked('mask_select', destination, source, flags, 6, 3, 8)
        assert download(destination, 3, c.c_int64) == [wide, 3, 6]
        seed = upload([1, 2, 3, 4, 5, 6], c.c_double)
        gradient = upload([0]*6, c.c_double)
        gather = (c.c_int64*7)(163, 2, 3, 1, 3, 8, 8)
        checked('index_backward', indices, seed, gradient, 0, c.addressof(gather))
        assert download(gradient, 6, c.c_double) == [2, 0, 4, 5, 0, 10]
        gradient = upload([0]*6, c.c_double)
        scatter = (c.c_int64*7)(164, 2, 3, 1, 3, 8, 8)
        checked('index_backward', indices, seed, gradient, gradient, c.addressof(scatter))
        assert download(gradient, 6, c.c_double) == [0, 3, 3, 0, 9, 6]
        gradient = upload([0]*6)
        compact_seed = upload([1, 2, 3])
        mask_plan = (c.c_int64*7)(165, 0, 6, 0, 3, 1, 4)
        checked('index_backward', flags, compact_seed, gradient, 0, c.addressof(mask_plan))
        close(download(gradient, 6), [1, 0, 2, 0, 0, 3], 0)
    case('typed_indexing', typed_indexing)

    def typed_strided_math():
        spec = (c.c_int64*21)()
        views = (c.c_int64*34)()
        views[0:2] = [2, 1]
        views[2:4] = [2, 2]
        views[10:12] = [5, 2]
        views[18] = 2
        views[26] = 2
        spec[0:6] = [24, 4, 4, 4, 0, 4]
        spec[11:15] = [2, 4, 2, 4]
        spec[15:21] = [2, 2, 0, 2, 1, 1]
        a = upload(range(1,11), c.c_double)
        b = upload([0, 3, 0, 4, 0], c.c_double)
        out = upload([0]*4, c.c_double)
        checked('typed_strided_apply', a+8, b+8, out, c.addressof(spec), c.addressof(views))
        close(download(out,4,c.c_double), [6,16,21,36], 0)
        dy = upload([1]*4, c.c_double)
        da = upload([0]*4, c.c_double)
        db = upload([0]*2, c.c_double)
        checked('typed_strided_backward', a+8, b+8, out, dy, da, db, c.addressof(spec), c.addressof(views))
        close(download(da,4,c.c_double), [3,4,3,4], 0)
        close(download(db,2,c.c_double), [9,13], 0)
        assert call('typed_strided_apply', a+8, b+8, a+8, c.addressof(spec), c.addressof(views)) < 0
        views[1] = 0
        spec[0:8] = [8, 4, 4, 0, 0, 4, 2, 2]
        checked('typed_strided_apply', a+8, 0, out, c.addressof(spec), c.addressof(views))
        close(download(out,4,c.c_double), [2,7,4,9], 0)
    case('typed_strided_math', typed_strided_math)

    def gemm_strided():
        a = upload([90, 1, 91, 2, 92, 3, 93, 4], c.c_double) + 8
        b = upload([99, 2, 98, 1, 97, 1, 96, 2], c.c_double) + 8
        bias = upload([10, 95, 20], c.c_double)
        out = upload([0]*4, c.c_double)
        spec = (c.c_int64*13)(2, 2, 2, 4, 4, 4, 4, 0, 4, 2, 4, 2, 2)
        checked('typed_gemm_strided', a, b, out, bias, c.addressof(spec))
        assert download(out, 4, c.c_double) == [14, 25, 20, 31]
        assert call('typed_gemm_strided', a + 8, b, out, bias, c.addressof(spec)) < 0
        assert call('typed_gemm_strided', a, b, a + 8, bias, c.addressof(spec)) < 0
        seed = upload([1]*4, c.c_double)
        dx, dw = upload([0.5]*4, c.c_double), upload([0.5]*4, c.c_double)
        spec[7:12] = [1, 2, 1, 4, 2]
        checked('typed_gemm_strided', seed, b, dx, 0, c.addressof(spec))
        assert download(dx, 4, c.c_double) == [3.5]*4
        spec[7:12] = [2, 4, 2, 2, 1]
        checked('typed_gemm_strided', a, seed, dw, 0, c.addressof(spec))
        assert download(dw, 4, c.c_double) == [4.5, 4.5, 6.5, 6.5]
    case('gemm_strided', gemm_strided)

    def tensor_core_edges():
        rows, inner, cols = 17, 19, 21
        a = [(i % 9 - 4) * 0.25 for i in range(rows*inner)]
        b = [(i % 11 - 5) * 0.125 for i in range(inner*cols)]
        bias = [(i % 7 - 3) * 0.25 for i in range(cols)]
        expected = [sum(a[i*inner+k]*b[k*cols+j] for k in range(inner))+bias[j]
                    for i in range(rows) for j in range(cols)]

        def typed(values, dtype):
            result = upload([0]*len(values), c.c_uint16)
            checked('typed_cast_f32_family', upload(values), result, len(values), 3, dtype)
            return result

        def interleave(values, count, width):
            stride = width*2+1
            backing = [float('nan')]*(count*stride)
            for i in range(count):
                backing[i*stride+1:i*stride+2*width:2] = values[i*width:(i+1)*width]
            return backing, stride

        left, ar = interleave(a, rows, inner)
        right, br = interleave(b, inner, cols)
        offset, _ = interleave(bias, 1, cols)
        dy = [(i % 13 - 6) / 8 for i in range(rows*cols)]
        padded_dy, dy_stride = interleave(dy, rows, cols)
        upstream = upload(padded_dy) + 4
        for dtype in (1, 2):
            out = upload([0]*(rows*cols))
            checked('typed_gemm_f32_family', typed(a, dtype), typed(b, dtype), out, upload(bias),
                    rows, inner, cols, dtype, dtype, 3, 3, 0)
            close(download(out, rows*cols), expected)
            spec = (c.c_int64*13)(rows, inner, cols, dtype, dtype, 3, 3, 0, ar, 2, br, 2, 2)
            lhs, rhs = typed(left, dtype)+2, typed(right, dtype)+2
            checked('typed_gemm_strided', lhs, rhs, out, upload(offset)+4,
                    c.addressof(spec))
            close(download(out, rows*cols), expected)
            dx, dw = upload([0.5]*(rows*inner)), upload([-0.25]*(inner*cols))
            dx_spec = (c.c_int64*13)(rows, cols, inner, 3, dtype, 3, 0, 1, dy_stride, 2, br, 2, 1)
            dw_spec = (c.c_int64*13)(inner, rows, cols, dtype, 3, 3, 0, 2, ar, 2, dy_stride, 2, 1)
            checked('typed_gemm_strided', upstream, rhs, dx, 0, c.addressof(dx_spec))
            checked('typed_gemm_strided', lhs, upstream, dw, 0, c.addressof(dw_spec))
            close(download(dx, rows*inner), [0.5 + sum(dy[i*cols+j]*b[k*cols+j] for j in range(cols))
                                            for i in range(rows) for k in range(inner)], 0)
            close(download(dw, inner*cols), [-0.25 + sum(a[i*inner+k]*dy[i*cols+j] for i in range(rows))
                                            for k in range(inner) for j in range(cols)], 0)
    case('tensor_core_edges', tensor_core_edges)

    def optimizer_strided():
        class Options(c.Structure):
            _fields_ = [(name, c.c_double) for name in ('rate', 'decay', 'beta1', 'beta2', 'epsilon')]
            _fields_ += [('step', c.c_int64)]

        options = Options(0.125, 0.25, 0.5, 0.5, 0.5, 1)
        meta = (c.c_int64*72)()
        meta[0], meta[1], meta[9] = 1, 2, 2
        source, state = c.addressof(meta), c.addressof(options)
        p = upload([2, 99, 4], c.c_double)
        g = upload([4, 8], c.c_double)
        m, v = upload([0, 0], c.c_double), upload([0, 0], c.c_double)
        assert call('typed_optimizer_step', 2, 4, p, g, m, m, 2, source, state) < 0
        assert download(p, 3, c.c_double) == [2, 99, 4]
        checked('typed_optimizer_step', 2, 4, p, g, m, v, 2, source, state)
        close(download(p, 3, c.c_double), [2*0.96875-0.5/4.5, 99, 4*0.96875-1/8.5])
        assert download(m, 2, c.c_double) == [2, 4] and download(v, 2, c.c_double) == [8, 32]
        options.decay = 0
        for dtype in (1, 2, 3):
            parent = upload([1, 99, 2])
            updated = upload([0]*3)
            if dtype != 3:
                compact = upload([0]*3, c.c_uint16)
                checked('typed_cast_f32_family', parent, compact, 3, 3, dtype)
                parent = compact
            gradients, velocity = upload([2, 4]), upload([0, 0])
            checked('typed_optimizer_step', 1, dtype, parent, gradients, velocity, 0, 2, source, state)
            meta[9] = 0
            assert call('typed_optimizer_step', 1, dtype, parent, gradients, velocity, 0, 2, source, state) < 0
            meta[9] = 2
            if dtype != 3:
                checked('typed_cast_f32_family', parent, updated, 3, dtype, 3)
                parent = updated
            assert download(parent, 3) == [0.75, 99, 1.5]
            assert download(velocity, 2) == [2, 4]
    case('optimizer_strided', optimizer_strided)

    def typed_reduced_rope():
        source = upload([-0.0, 1, 1, 0])
        a = upload([0]*4, c.c_uint16)
        b = upload([0]*4, c.c_uint16)
        actual = upload([0]*4)
        for dtype,tolerance in ((1,0.0005),(2,0.005)):
            checked('typed_cast_f32_family', source, a, 4, 3, dtype)
            checked('typed_rope_reduced', a, b, 1, 2, 2, 0, 10000.0, 0, dtype)
            assert download(a,2,c.c_uint16) == download(b,2,c.c_uint16)
            checked('typed_cast_f32_family', b, actual, 4, dtype, 3)
            close(download(actual,4), [-0.0,1,math.cos(1),math.sin(1)], tolerance)
            assert call('typed_rope_reduced', a, b, 1, 2, 2, 0, 10000.0, 2, dtype) < 0
    case('typed_reduced_rope', typed_reduced_rope)

    def tensor_core_gemm():
        m, k, n = 32, 48, 32
        av = [(i % 9 - 4) / 8 for i in range(m*k)]
        bv = [(i % 7 - 3) / 4 for i in range(k*n)]
        offset = [(i % 3 - 1) / 4 for i in range(n)]
        expected = [sum(av[r*k+t]*bv[t*n+j] for t in range(k))+offset[j]
                    for r in range(m) for j in range(n)]
        x, y, bias = upload(av), upload(bv), upload(offset)
        a = upload([0]*(m*k), c.c_uint16)
        b = upload([0]*(k*n), c.c_uint16)
        out = upload([0]*(m*n))
        for dtype in (1, 2):
            checked('typed_cast_f32_family', x, a, m*k, 3, dtype)
            checked('typed_cast_f32_family', y, b, k*n, 3, dtype)
            checked('typed_gemm_f32_family', a, b, out, bias, m, k, n, dtype, dtype, 3, 3, 0)
            close(download(out,m*n), expected, 0)
    case('tensor_core_gemm', tensor_core_gemm)

    def typed_f64_training():
        def device(values):
            return upload(values, c.c_double)

        def values(pointer, expected, tol=1e-13):
            close(download(pointer, len(expected), c.c_double), expected, tol)

        x, target = device([1, 3, 2, 4]), device([3, 1, 6, 2])
        grad, other, out = (device([0]*4) for _ in range(3))
        seed = device([1])
        checked('typed_binary_f64', x, target, out, 4, 5, 0)
        values(out, [1/3, 3, 1/3, 2])
        checked('typed_binary_backward_f64', x, target, target, grad, other, 4, 5, 0)
        values(grad, [1, 1, 1, 1])
        values(other, [-1/3, -3, -1/3, -2])
        checked('typed_activation_f64', x, out, 4, 11)
        probs = [1/(1+math.exp(-v)) for v in (1, 3, 2, 4)]
        values(out, probs)
        checked('typed_unary_backward_f64', x, out, target, grad, 4, 11, 0, 0)
        values(grad, [1+v*p*(1-p) for v,p in zip((3,1,6,2), probs)])
        checked('typed_transpose_f64', x, out, 4, 2, 2)
        values(out, [1, 2, 3, 4])
        checked('typed_softmax_f64', x, out, 2, 2)
        p = 1/(1+math.exp(2))
        values(out, [p, 1-p, p, 1-p])
        checked('typed_softmax_backward_f64', out, target, grad, 2, 2, 0)
        values(grad, [2*p*(1-p), -2*p*(1-p), 4*p*(1-p), -4*p*(1-p)])

        checked('typed_reduce_f64', x, out, 4, 1)
        values(out, [2.5])
        checked('typed_mse_f64', x, target, out, 4)
        values(out, [7.0])
        huge = device([1.5e154, 0, 0, 0])
        checked('typed_mse_f64', huge, other, out, 4)
        values(out, [5.625e307])
        checked('typed_mse_f64', device([2e-162]*1030), device([0]*1030), out, 1030)
        assert download(out, 1, c.c_double) == [5e-324]
        checked('typed_reduce_f64', device([1e308]*4), out, 4, 1)
        values(out, [1e308])
        checked('seed_f64', grad, 4, 2.0, 0)
        checked('typed_reduce_backward_f64', seed, grad, 4, 1)
        values(grad, [2.25]*4)
        checked('seed_f64', grad, 4, 0.75, 1)
        checked('typed_mse_backward_f64', x, target, seed, grad, 0, 4)
        values(grad, [2, 4, 1, 4])
        checked('typed_sgd_f64', x, grad, out, 4, 0.5)
        values(out, [0, 1, 1.5, 2])
        checked('typed_cross_entropy_f64', x, target, out, 2, 2)
        values(out, [math.log1p(math.exp(-2))+1.5])
        checked('typed_cross_entropy_backward_f64', x, target, 0, grad, 0, 2, 2)
        values(grad, [(p-0.75)/2, (0.75-p)/2]*2)

        weight, bias = device([1, 2]), device([0.5, -0.5])
        checked('typed_norm_f64', x, weight, bias, out, 2, 2, 1.0)
        inv = 1/math.sqrt(2)
        values(out, [0.5-inv, 2*inv-0.5]*2)
        checked('typed_norm_f64', device([-1e308,1e308]), weight, bias, out, 1, 2, 1.0)
        values(out, [-0.5,1.5])
        db = device([0, 0])
        checked('typed_norm_backward_f64', x, weight, target, grad, other, db, 2, 2, 1.0, 1, 0)
        values(db, [9, 3])
        values(other, [-9*inv, 3*inv])
        checked('typed_rope_f64', x, out, 1, 2, 2, 0, 10000.0, 0)
        values(out, [1, 3, 2*math.cos(1)-4*math.sin(1), 2*math.sin(1)+4*math.cos(1)])

        checked('typed_gemm_f64', x, target, out, bias, 2, 2, 2, 0)
        values(out, [21.5, 6.5, 30.5, 9.5])
        checked('seed_f64', grad, 4, 1.0, 0)
        checked('typed_gemm_f64', x, target, grad, 0, 2, 2, 2, 1)
        values(grad, [7, 13, 11, 21])
        checked('typed_gemm_f64', x, target, grad, 0, 2, 2, 2, 2)
        values(grad, [22, 18, 44, 32])
        checked('reduce_sum_cols_f64', x, db, 2, 2)
        values(db, [12, 10])

        midpoint = device([1.0 + 2**-11 + 2**-40, 1.0 + 2**-8 + 2**-40])
        small = upload([0, 0], c.c_uint16)
        for dtype, index, expected in [(1, 0, 1.0+2**-10), (2, 1, 1.0+2**-7)]:
            checked('typed_cast_f64', midpoint, small, 2, 4, dtype)
            checked('typed_cast_f64', small, out, 2, dtype, 4)
            assert download(out, 2, c.c_double)[index] == expected
        dst = upload([1, 1, 1, 1])
        checked('typed_cast_accumulate', x, dst, 4, 8, 4)
        close(download(dst,4), [2, 4, 3, 5], 0)
        checked('typed_cast_accumulate', dst, x, 4, 4, 8)
        values(x, [3, 7, 5, 9])

        shape = (c.c_int64*8)(1, 1, 1, 1, 1, 1, 1, 1)
        datum = device([2])
        adjoint = device([5])
        checked('typed_sdpa_f64', datum, datum, datum, out, 0, 0, 0, 0, c.addressof(shape), 0)
        values(out, [2])
        checked('typed_sdpa_f64', datum, datum, datum, 0, seed, adjoint, adjoint, adjoint, c.addressof(shape), 1)
        values(adjoint, [6])
    case('typed_f64_training', typed_f64_training)

    def invalid_dimensions():
        a=upload([1,2]);d=upload([17,19])
        assert call('relu_f32',a,d,0)<0, 'empty launch falsely reports success'
        assert call('relu_f32',a,d,2147483648)<0, '64-bit count truncated'
        assert call('softmax_f32',a,1,0)<0
        assert call('gemm_f32',a,a,d,0,1,1,1,0)<0
        close(download(d,2),[17,19])
    case('invalid_dimensions',invalid_dimensions)
    def invalid_memory():
        a=upload([1,2]);d=upload([17,19])
        for pointer,count in [(a,3),(a+4,2),(a+1,1),(0,1),(1234,1)]:
            assert call('relu_f32',pointer,d,count)<0, (pointer,count,'invalid allocation accepted')
        assert call('tz_cuda_malloc',0)==0
        assert call('tz_cuda_malloc',-1)==0
        assert call('tz_cuda_memcpy',d,a,12,3)<0
        assert call('tz_cuda_memcpy',d,a,-1,3)<0
        assert call('tz_cuda_memcpy',d,a,4,7)<0
        assert call('tz_cuda_set_device',2147483648)<0
        checked('relu_f32',a,d,2)
        close(download(d,2),[1,2])
    case('invalid_memory',invalid_memory)

    def invalid_parameters():
        a=upload([1,2,3,4]);d=upload([17]*4);idx=upload([-1,0],c.c_int32)
        assert call('dropout_f32',a,d,4,1,0)<0
        assert call('dropout_f32',a,d,4,-0.1,0)<0
        assert call('dropout_f32',a,a,4,0.5,0)<0
        assert call('layernorm_f32',a,0,0,1,4,0)<0
        assert call('rope_f32',a,1,1,3)<0
        assert call('clamp_f32',a,4,2,1)<0
        assert call('xavier_init_f32',a,4,0,0)<0
        assert call('cross_entropy_f32',a,idx,d,2,2)<0
        assert call('cross_entropy_bwd_f32',a,idx,d,2,2)<0
        assert call('embedding_f32',idx,a,d,2,2)<0
        assert call('embedding_bwd_f32',idx,a,d,2,2)<0
        idx2=upload([2,0],c.c_int32)
        assert call('embedding_f32',idx2,a,d,2,2)<0
        assert call('cross_entropy_f32',a,idx2,d,2,2)<0
        assert call('gemm_f32',a,a,a,2,2,2,1,0)<0
        assert call('f32_to_f64',a,a,2)<0
        close(download(d,4),[17]*4)
        close(download(a,4),[1,2,3,4])
    case('invalid_parameters',invalid_parameters)

    def seeded_oracle():
        def uniform(seed,index):
            mask=(1<<64)-1
            z=(seed+0x9e3779b97f4a7c15*(index+1))&mask
            z=((z^(z>>30))*0xbf58476d1ce4e5b9)&mask
            z=((z^(z>>27))*0x94d049bb133111eb)&mask
            return (((z^(z>>31))>>40)+1)/(1<<24)
        a=upload([1]*513);mask=upload([0]*513)
        for seed in [0,123,-1]:
            checked('fill_f32',a,513,1)
            checked('dropout_f32',a,mask,513,0.25,seed)
            close(download(a,513),[4/3 if uniform(seed,i)>0.25 else 0 for i in range(513)])
            checked('xavier_init_f32',a,513,8,seed)
            close(download(a,513),[math.sqrt(-2*math.log(uniform(seed,2*i)))*math.cos(2*math.pi*uniform(seed,2*i+1))*0.5 for i in range(513)])
    case('seeded_cpu_oracle',seeded_oracle)

    def gemm_beta_zero():
        for name,kind in [('gemm_f32',c.c_float),('gemm_f64',c.c_double)]:
            a=upload([2],kind);b=upload([3],kind);d=upload([float('nan')],kind)
            checked(name,a,b,d,1,1,1,1,0)
            close(download(d,1,kind),[6],0)
    case('gemm_zero_beta_nan_output',gemm_beta_zero)

    def optional_normalization():
        for g,b in [(None,None),([2,3],None),(None,[1,2])]:
            a=upload([1,3]);gamma=upload(g) if g else 0;beta=upload(b) if b else 0
            checked('layernorm_f32',a,gamma,beta,1,2,1e-5)
            close(download(a,2),[v/math.sqrt(1+1e-5)*(g[i] if g else 1)+(b[i] if b else 0) for i,v in enumerate([-1,1])])
    case('optional_normalization',optional_normalization)
    def training_convergence():
        # Fit y=2*x+1 using only GPU forward/backward/reduction/SGD kernels.
        x=upload([-2,-1,0,1,2]);target=upload([-3,-1,1,3,5])
        w=upload([0]);b=upload([0]);vw=upload([0]);vb=upload([0])
        pred=upload([0]*5);grad=upload([0]*5);dw=upload([0]);db=upload([0]);loss=upload([0]*5)
        for step in range(200):
            checked('gemm_f32',x,w,pred,5,1,1,1,0)
            checked('add_bias_f32',pred,b,5,1)
            checked('mse_bwd_f32',pred,target,grad,5)
            checked('gemm_tn_f32',x,grad,dw,1,5,1,1,0)
            checked('fill_f32',db,1,0)
            checked('reduce_sum_cols_f32',grad,db,5,1)
            checked('sgd_f32',w,dw,vw,0.03,0.8,0,1)
            checked('sgd_f32',b,db,vb,0.03,0.8,0,1)
        checked('gemm_f32',x,w,pred,5,1,1,1,0)
        checked('add_bias_f32',pred,b,5,1)
        checked('mse_loss_f32',pred,target,loss,5)
        close(download(w,1),[2],1e-5);close(download(b,1),[1],1e-5)
        assert sum(download(loss,5))/5<1e-9
    case('gpu_training_convergence',training_convergence)
    def temporal_convolution():
        # The full finite-difference/boundary matrix lives in temporal/check_conv1d.py.
        x=upload([1,2,3]);w=upload([2,3,5]);bias=upload([1]);out=upload([0]*3)
        dy=upload([1,2,3]);dx=upload([0]*3);dw=upload([0]*3);db=upload([0])
        checked('conv1d_f32',x,w,bias,out,1,3,1,1,3,1,1)
        close(download(out,3),[14,24,14])
        checked('conv1d_bwd_f32',dy,x,w,dx,dw,db,1,3,1,1,3,1,1)
        close(download(dx,3),[7,17,19]);close(download(dw,3),[8,14,8]);close(download(db,1),[6])
        assert call('conv1d_f32',x,w,bias,x,1,3,1,1,3,1,1)<0
        assert call('conv1d_bwd_f32',dy,x,w,dx,dw,db,1,3,1,1,3,0,1)<0
    case('temporal_convolution',temporal_convolution)

    def grouped_attention():
        doubles = c.c_double
        for causal, queries, keys, batch in ((1, 3, 5, 2), (0, 133, 513, 1)):
            heads, kv_heads, width, value_width = 4, 2, 2, 3
            group = heads // kv_heads
            descriptor = (c.c_int64 * 8)(batch, heads, kv_heads, queries, keys, width, value_width, causal)
            shape = c.addressof(descriptor)
            nq, nk = batch*heads*queries*width, batch*kv_heads*keys*width
            nv, ny = batch*kv_heads*keys*value_width, batch*heads*queries*value_width
            q, k, v, dy = [[math.sin(i * 0.377 + phase) for i in range(n)]
                           for n, phase in ((nq, 0), (nk, 1), (nv, 2), (ny, 3))]
            reference, dq, dk, dv = [[0.0]*n for n in (ny, nq, nk, nv)]
            scale = 1 / math.sqrt(width)
            for row in range(batch*heads*queries):
                plane, position = divmod(row, queries)
                sample, h = divmod(plane, heads)
                kv = (sample*kv_heads + h // group)*keys
                allowed = min(keys, position + 1) if causal else keys
                score = [math.fsum(q[row*width+d]*k[(kv+j)*width+d] for d in range(width))*scale
                         for j in range(allowed)]
                peak = max(score)
                prob = [math.exp(s - peak) for s in score]
                total = math.fsum(prob)
                prob = [x/total for x in prob]
                dp = [math.fsum(dy[row*value_width+d]*v[(kv+j)*value_width+d] for d in range(value_width))
                      for j in range(allowed)]
                mean = math.fsum(p*g for p, g in zip(prob, dp))
                for j, p in enumerate(prob):
                    ds = scale*p*(dp[j]-mean)
                    for d in range(value_width):
                        i, f = row*value_width+d, (kv+j)*value_width+d
                        reference[i] += p*v[f]
                        dv[f] += p*dy[i]
                    for d in range(width):
                        i, f = row*width+d, (kv+j)*width+d
                        dq[i] += ds*k[f]
                        dk[f] += ds*q[i]
            a, b, cdev, grad = [upload(x, doubles) for x in (q, k, v, dy)]
            y, ga, gb, gc = [upload([17.0]*n, doubles) for n in (ny, nq, nk, nv)]
            checked('sdpa_f64', a, b, cdev, y, 0, 0, 0, 0, shape)
            close(download(y, ny, doubles), reference, 1e-9)
            checked('sdpa_f64', a, b, cdev, 0, grad, ga, gb, gc, shape)
            for ptr, want in zip((ga, gb, gc), (dq, dk, dv)):
                close(download(ptr, len(want), doubles), want, 1e-9)
            assert call('sdpa_f64', a, b, cdev, a, 0, 0, 0, 0, shape) < 0
            assert call('sdpa_f64', a, b, cdev, 0, grad, ga, ga, gc, shape) < 0
            hosts = [(doubles*len(x))(*x) for x in (q, k, v, dy)]
            addr = list(map(c.addressof, hosts))
            host_out = (doubles*ny)()
            host_grad = [(doubles*n)(*([0.25]*n)) for n in (nq, nk, nv)]
            checked('sdpa_host_f64', *addr[:3], c.addressof(host_out), 0, 0, 0, 0, shape)
            close(list(host_out), reference, 1e-9)
            checked('sdpa_host_f64', *addr[:3], 0, addr[3], *map(c.addressof, host_grad), shape)
            for result, want in zip(host_grad, (dq, dk, dv)):
                close(list(result), [0.25+x for x in want], 1e-9)
            a, b, cdev, grad = [upload(x) for x in (q, k, v, dy)]
            y, ga, gb, gc = [upload([0.25]*n) for n in (ny, nq, nk, nv)]
            checked('sdpa_f32', a, b, cdev, y, 0, 0, 0, 0, shape, 0)
            close(download(y, ny), reference, 1e-6)
            checked('sdpa_f32', a, b, cdev, 0, grad, ga, gb, gc, shape, 1)
            for ptr, want in zip((ga, gb, gc), (dq, dk, dv)):
                close(download(ptr, len(want)), [0.25+x for x in want], 2e-6)
            checked('sdpa_f32', a, b, cdev, 0, grad, 0, gb, 0, shape, 0)
            close(download(gb, nk), dk, 1e-6)
            assert call('sdpa_f32', a, b, cdev, a, 0, 0, 0, 0, shape, 0) < 0
            descriptor[1] = 3
            assert call('sdpa_host_f64', *addr[:3], c.addressof(host_out), 0, 0, 0, 0, shape) < 0
            assert call('sdpa_f32', a, b, cdev, y, 0, 0, 0, 0, shape, 0) < 0
            close(list(host_out), reference, 1e-9)
        descriptor = (c.c_int64 * 8)(1, 1, 1, 2, 2, 1, 1, 0)
        shape = c.addressof(descriptor)
        operand, seed = upload([1, 2]), upload([1, 3])
        qg, kg, vg = (upload([0, 0]) for _ in range(3))
        combined = upload([7, 8])
        checked('sdpa_f32', operand, operand, operand, 0, seed, qg, kg, vg, shape, 0)
        checked('sdpa_f32', operand, operand, operand, 0, seed, combined, combined, combined, shape, 1)
        pieces = [download(p, 2) for p in (qg, kg, vg)]
        close(download(combined, 2), [base+sum(v[i] for v in pieces) for i,base in enumerate([7, 8])])
        assert call('sdpa_f32', operand, operand, operand, 0, seed, combined, combined, combined, shape, 0) < 0
    case('grouped_scaled_dot_product_attention',grouped_attention)

    def single_row_projection():
        inner, cols = 27, 35
        activation = [(i % 9 - 4) / 8 for i in range(inner)]
        weights = [((i * 7) % 19 - 9) / 8 for i in range(inner * cols)]
        residual = [(i % 11 - 5) / 8 for i in range(cols)]
        sums = [sum(activation[k] * weights[k * cols + j] for k in range(inner))
                for j in range(cols)]
        a, b, out = [upload(values) for values in (activation, weights, residual)]
        checked("gemm_f32", a, b, out, 1, inner, cols, 0.75, -0.5)
        close(download(out, cols), [0.75 * s - 0.5 * r for s, r in zip(sums, residual)])
        rerun = upload([math.nan] * cols)
        checked("gemv_relu_f32", a, b, rerun, inner, cols)
        close(download(rerun, cols), [max(0, s) for s in sums])
        assert call("gemv_relu_f32", a, b, b, inner, cols) < 0
    case("single_row_projection", single_row_projection)

    def decoder_layernorm():
        rows, cols, eps = 5, 37, 1e-5
        values = [((i * 7) % 29 - 14) / 8 for i in range(rows * cols + 1)]
        gamma = [1 + (i % 7 - 3) / 8 for i in range(cols)]
        beta = [(i % 5 - 2) / 8 for i in range(cols)]
        normalized = []
        for row in range(rows):
            xs = values[row * cols:(row + 1) * cols]
            mean = sum(xs) / cols
            deviation = math.sqrt(sum((x - mean) ** 2 for x in xs) / cols + eps)
            normalized.extend((x - mean) / deviation for x in xs)
        expected = [x * gamma[i % cols] + beta[i % cols] for i, x in enumerate(normalized)]
        src, scale, bias = [upload(data) for data in (values, gamma, beta)]
        out = upload([math.nan] * (rows * cols))
        checked("layernorm_into_f32", src, out, scale, bias, rows, cols, eps)
        close(download(out, rows * cols), expected, 2e-6)
        assert download(src, len(values)) == values
        assert call("layernorm_into_f32", src, src + 4, 0, 0, rows, cols, eps) < 0
        assert call("layernorm_into_f32", src, out, 0, 0, rows, cols, 0) < 0
        checked("layernorm_into_f32", src, src, 0, 0, rows, cols, eps)
        close(download(src, len(values)), normalized + values[-1:], 2e-6)
    case("decoder_layernorm", decoder_layernorm)

    def decoder_attention(rows, dim, heads):
        keys = [(i % 11 - 5) / 8 for i in range(rows * dim)]
        values = [(i % 13 - 6) / 8 for i in range(rows * dim)]
        projection = [(i % 7 - 3) / 4 for i in range(3 * dim)]
        qkv, k, v = upload(projection), upload(keys), upload(values)
        scores, output = upload([0] * (rows * heads)), upload([0] * dim)
        checked("cached_attention_f32", qkv, k, v, output, scores, dim, heads, rows - 1)
        keys[-dim:] = projection[dim:2 * dim]
        values[-dim:] = projection[2 * dim:]
        assert download(k, rows * dim) == keys
        assert download(v, rows * dim) == values
        width = dim // heads
        expected = []
        for head in range(heads):
            start = head * width
            logits = [
                sum(projection[start + j] * keys[i * dim + start + j] for j in range(width)) / math.sqrt(width)
                for i in range(rows)
            ]
            peak = max(logits)
            weights = [math.exp(value - peak) for value in logits]
            total = sum(weights)
            expected.extend(sum(w * values[i * dim + start + j] for i, w in enumerate(weights)) / total
                            for j in range(width))
        close(download(output, dim), expected, 1e-6)
        assert call("cached_attention_f32", qkv, k, k, output, scores, dim, heads, rows - 1) < 0
        assert call("cached_attention_f32", qkv, k, v, output, scores, dim, dim + 1, rows - 1) < 0
        assert call("cached_attention_f32", qkv, k, v, output, scores, dim, heads, rows) < 0

    def decoder_cache_and_argmax():
        for shape in ((1, 6, 2), (33, 78, 2), (256, 64, 2), (270, 6, 2), (10, 129, 1)):
            decoder_attention(*shape)
        logits = [-10.0] * 513
        logits[17] = logits[256] = logits[-1] = -1.0
        data, index = upload(logits), upload([0], c.c_int32)
        checked("argmax_f32", data, index, len(logits))
        assert download(index, 1, c.c_int32) == [17]
        assert call("argmax_f32", data, data, len(logits)) < 0
        checked("argmax_f32", upload([0, math.nan]), index, 2)
        assert download(index, 1, c.c_int32) == [-1]
    case("decoder_cache_and_argmax", decoder_cache_and_argmax)

    def decoder_token_chain():
        table, projected = upload([1, 2, 3, 4, 5, 6]), upload([0., 0.])
        logits = upload([1, 4, 4])
        previous, next_token = upload([2], c.c_int32), upload([0], c.c_int32)
        checked("decoder_embed_f32", table, previous, projected, 3, 2)
        assert download(projected, 2) == [5, 6]
        checked("decoder_next_f32", logits, previous, next_token, 3)
        assert download(next_token, 1, c.c_int32) == [1]
        checked("decoder_embed_f32", table, next_token, projected, 3, 2)
        assert download(projected, 2) == [3, 4]
        assert call("decoder_next_f32", logits, previous, previous, 3) < 0
        assert call("decoder_embed_f32", table, previous, table, 3, 2) < 0
        for invalid in (-1, 3):
            token = upload([invalid], c.c_int32)
            checked("decoder_next_f32", logits, token, next_token, 3)
            assert download(next_token, 1, c.c_int32) == [-1]
            checked("decoder_embed_f32", table, token, projected, 3, 2)
            assert download(projected, 2) == [0, 0]
    case("decoder_token_chain", decoder_token_chain)

    def decoder_prefill():
        vocab, dim, rows, heads, past = 6, 10, 29, 2, 5
        ids = [j % vocab for j in range(rows - 2)] + [-1, vocab]
        table = [float(j) for j in range(vocab * dim)]
        table_dev = upload(table)
        ids_dev = upload(ids, c.c_int32)
        out = upload([0] * (rows * dim))
        checked("prefill_embed_f32", table_dev, ids_dev, out, vocab, dim, rows)
        want = [table[token * dim + j] if 0 <= token < vocab else 0
                for token in ids for j in range(dim)]
        assert download(out, rows * dim) == want
        assert call("prefill_embed_f32", table_dev, ids_dev, table_dev, vocab, dim, 1) < 0

        prefix = past + rows
        keys = [((j * 5) % 17 - 8) / 8 for j in range(prefix * dim)]
        values = [((j * 7) % 19 - 9) / 8 for j in range(prefix * dim)]
        projection = [((j * 11) % 23 - 11) / 8 for j in range(rows * 3 * dim)]
        qkv, k, v = [upload(buf) for buf in (projection, keys, values)]
        scores = upload([0] * (rows * heads * prefix))
        checked("prefill_attention_f32", qkv, k, v, out, scores, dim, heads, past, rows)
        width = dim // heads
        expected = []
        for query in range(rows):
            base = query * 3 * dim
            cache = (past + query) * dim
            keys[cache:cache + dim] = projection[base + dim:base + 2 * dim]
            values[cache:cache + dim] = projection[base + 2 * dim:base + 3 * dim]
            for head in range(heads):
                channels = range(head * width, (head + 1) * width)
                positions = range(past + query + 1)
                logits = [sum(projection[base + j] * keys[i * dim + j] for j in channels) / math.sqrt(width)
                          for i in positions]
                peak = max(logits)
                weights = [math.exp(score - peak) for score in logits]
                expected.extend(sum(w * values[i * dim + j] for i, w in enumerate(weights)) / sum(weights)
                                for j in channels)
        assert download(k, prefix * dim) == keys
        assert download(v, prefix * dim) == values
        close(download(out, rows * dim), expected, 1e-6)
        assert call("prefill_attention_f32", qkv, k, k, out, scores, dim, heads, past, rows) < 0
        assert call("prefill_attention_f32", qkv, k, v, out, scores, dim, heads, past + 1, rows) < 0
        assert call("prefill_attention_f32", qkv, k, v, out, scores, dim, heads, past, 0) < 0
    case("decoder_prefill", decoder_prefill)

    def grouped_rotary_decode():
        heads, kv_heads, width, position, base = 4, 2, 4, 2, 10000.0
        stride = kv_heads * width
        count = position + 1
        query = [(i - 7) / 8 for i in range(heads * width)]
        keys = [((i * 5) % 27 - 13) / 8 for i in range(count * stride)]
        values = [((i * 7) % 19 - 9) / 8 for i in range(count * stride)]
        q, k, v = [upload(data) for data in (query, keys, values)]
        out = upload([0] * len(query))
        scores = upload([0] * (heads * count))
        assert call("gqa_rope_decode_f32", q, k, v, q, scores, heads, kv_heads, width, position, base) < 0
        assert call("gqa_rope_decode_f32", q, k, v, out, scores, heads, 3, width, position, base) < 0
        assert call("gqa_rope_decode_f32", q, k, v, out, scores, heads, kv_heads, width, count, base) < 0
        assert download(q, len(query)) == query
        assert download(k, len(keys)) == keys
        checked("gqa_rope_decode_f32", q, k, v, out, scores, heads, kv_heads, width, position, base)

        def rotate(data, start):
            for i in range(start, len(data), 2):
                angle = position * base ** (-(i % width) / width)
                a, b = data[i:i + 2]
                data[i:i + 2] = [a * math.cos(angle) - b * math.sin(angle),
                                 a * math.sin(angle) + b * math.cos(angle)]

        rotate(query, 0)
        rotate(keys, position * stride)
        expected = []
        for head in range(heads):
            group = head // (heads // kv_heads) * width
            logits = [sum(query[head * width + j] * keys[t * stride + group + j] for j in range(width))
                      / math.sqrt(width) for t in range(count)]
            probabilities = [math.exp(logit - max(logits)) for logit in logits]
            expected.extend(sum(probabilities[t] * values[t * stride + group + j] for t in range(count))
                            / sum(probabilities) for j in range(width))
        close(download(q, len(query)), query)
        close(download(k, len(keys)), keys)
        close(download(out, len(query)), expected)
        assert download(v, len(values)) == values
    case("grouped_rotary_decode", grouped_rotary_decode)

    def typed_rotary():
        groups, seq, width, offset, base = 2, 3, 4, -1, 16.0
        values = [float(i%13-6) for i in range(groups*seq*width)]
        expected = []
        for i in range(0, len(values), 2):
            position = offset+(i//width)%seq
            angle = position*base**(-(i%width)/width)
            x, y = values[i:i+2]
            expected.extend((x*math.cos(angle)-y*math.sin(angle), x*math.sin(angle)+y*math.cos(angle)))
        source = upload(values)
        out = upload([0]*len(values))
        inverse = upload([2]*len(values))
        checked('typed_rope_f32', source, out, groups, seq, width, offset, base, 0)
        close(download(out, len(values)), expected)
        checked('typed_rope_f32', out, inverse, groups, seq, width, offset, base, 2)
        close(download(inverse, len(values)), [x+2 for x in values])
        checked('typed_rope_f32', out, inverse, groups, seq, width, offset, base, 1)
        close(download(inverse, len(values)), values)
        special = upload([-0.0, math.inf])
        checked('typed_rope_f32', special, out, 1, 1, 2, 0, base, 0)
        zero, inf = download(out, 2)
        assert math.copysign(1, zero) < 0 and inf == math.inf
        assert call('typed_rope_f32', source, out, 1, 2, width, 2**63-1, base, 0) < 0
        assert call('typed_rope_f32', source, out, 1, 2, width, offset, 0, 0) < 0
        assert call('typed_rope_f32', source, source, 1, 2, width, offset, base, 0) < 0
    case('typed_rotary_embedding', typed_rotary)

    # Track validation-only calls separately from the functional cases.
    functional = called.copy()
    def invalid_accelerator_inputs():
        assert call("tz_cuda_profiler",2) == -1
        assert call("tz_cuda_memcpy_peer",0,0,0,0,0) == -1
        for name in ("int8_linear","nf4_linear","q8_embedding","q8_linear","q8_output_rows",
                     "kv8_append","kv8_attention","paged_attention","paged_attention_inline"):
            status = call(name,*([0]*len(types["tz_gpu_"+name])))
            expected = -2 if name == "paged_attention_inline" else -1
            assert status == expected, (name,status)
        for name in ("decoder_graph_create","decoder_graph_create_v2","decoder_graph_words",
                     "decoder_graph_words_v2","decoder_sample_graph_create","decoder_sample_words"):
            status = call(name,*([0]*len(types["tz_gpu_"+name])))
            assert status == 0, (name,status)
        assert call("decoder_graph_next",0) == -1
        checked("decoder_graph_free",0)
    case("invalid_accelerator_inputs", invalid_accelerator_inputs)
    report['validation_only_exports']=sorted(called-functional)
    report['covered_exports']=sorted(called)
    report['uncovered_exports']=sorted(set(types)-called)
    report['summary']={status:sum(r['status']==status for r in records) for status in ('pass','fail')}
    if report['uncovered_exports']:
        report['summary']['fail']+=1
    (out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    print('CUDA_DEVICE_SUMMARY',report['summary'],'uncovered',report['uncovered_exports'])
    return bool(report['summary']['fail'])


if __name__ == '__main__':
    raise SystemExit(main())
