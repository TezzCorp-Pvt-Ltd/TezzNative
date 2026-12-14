"""Verify dedicated AMD/Qualcomm adapters against the official ORT C API.

--fetch-headers downloads only pinned, SHA256-checked vendor headers.
--require-device fails unless the selected physical NPU executes the fixture.
Contract test doubles and real-runtime absence checks are reported separately.
"""
import argparse
import ctypes
import hashlib
from itertools import product
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
SDK = ROOT.parent / "TEZZC"
HEADERS = {
    "onnxruntime_c_api.h": "71125e66180a991d65c9bdbad4aa20daaa1f7a48c7a5c0fa5f18f250ac839a02",
    "onnxruntime_ep_c_api.h": "b92778f50c36ecdf53d0344e0129a78b306afed653f81bba8a9597e3e6e9546f",
}


def fixture_model(quantized=False, operator="Relu", *, width=4):
    """Small owned ONNX graphs with f32 ports and optional QDQ."""
    if operator not in ("Relu", "MatMul", "Conv") or (operator != "Relu" and not quantized):
        raise ValueError("Unsupported test graph")
    def varint(number):
        result = bytearray()
        while number > 127:
            result.append((number & 127) | 128)
            number >>= 7
        return bytes(result)+bytes([number])

    def number(field, value):
        return varint(field*8)+varint(value)

    def message(field, value):
        if isinstance(value, str):
            value = value.encode()
        return varint(field*8+2)+varint(len(value))+value

    if width < 1 or (operator != "Relu" and width != 4):
        raise ValueError("Only ReLU fixtures allow a variable width")
    dimensions = (1, 1, 2, 2) if operator == "Conv" else (1, width)
    shape = b"".join(message(1, number(1, size)) for size in dimensions)
    tensor_type = message(1, number(1, 1)+message(2, shape))
    value = lambda name: message(1, name)+message(2, tensor_type)
    def node(op, inputs, output):
        data = b"".join(message(1, name) for name in inputs)
        return message(1, data+message(2, output)+message(4, op))

    graph = message(2, "tezz_npu_" + operator.lower())+message(11, value("input"))+message(12, value("output"))
    if quantized:
        def quantizer(op, source, output):
            return node(op, (source, "scale", "zero"), output)

        graph += quantizer("QuantizeLinear", "input", "xq")
        graph += quantizer("DequantizeLinear", "xq", "x")
        if operator == "Relu":
            graph += node("Relu", ("x",), "y")
        else:
            # Weights share the activation grid. The dense columns compute
            # pairwise sums/differences, the 1x1 convolution negates each pixel.
            weights = (-1,) if operator == "Conv" else (
                1, 1, 0, 0,  1, -1, 0, 0,  0, 0, 1, 1,  0, 0, 1, -1)
            dims = (1, 1, 1, 1) if operator == "Conv" else (4, 4)
            initializer = b"".join(number(1, dim) for dim in dims)
            initializer += number(2, 2) + message(8, "weights_q")
            initializer += message(9, bytes(128 + 4 * weight for weight in weights))
            graph += message(5, initializer)
            graph += quantizer("DequantizeLinear", "weights_q", "weights")
            graph += node(operator, ("x", "weights"), "y")
        graph += quantizer("QuantizeLinear", "y", "yq")
        graph += quantizer("DequantizeLinear", "yq", "output")
        graph += message(5, number(2, 1)+message(8, "scale")+message(9, struct.pack("<f", 0.25)))
        graph += message(5, number(2, 2)+message(8, "zero")+message(9, bytes([128])))
    else:
        graph += node("Relu", ("input",), "output")
    return number(1, 9)+message(7, graph)+message(8, number(2, 13))


def compare_qnn(runtime, handle, operator="Relu", *, check_nonfinite=True):
    """Compare HTP output with an independent scalar reference for the QDQ graph."""
    def reference(x):
        # The model has f32 ports, a 0.25 scale and a uint8 zero point of 128.
        value = ctypes.c_float(x).value
        code = max(0, min(255, round(value * 4) + 128))
        return (code - 128) / 4

    def predict(grid):
        a, b, c, d = grid
        if operator == "MatMul":
            return list(map(reference, (a+b, a-b, c+d, c-d)))
        if operator == "Conv":
            return list(map(reference, (-a, -b, -c, -d)))
        return [max(0, x) for x in (a, b, c, d)]

    def allowed_codes(raw, code):
        # Only admit the other adjacent code within 1/128 of a midpoint.
        # For a dense layer the pair of outputs must be possible together.
        yield code
        x = ctypes.c_float(raw).value
        for other in (code - 0.25, code + 0.25):
            if -32 <= other <= 31.75 and abs(x - (code + other) / 2) <= 1 / 128:
                yield other

    vector = ctypes.c_double * 4
    sentinel = [41, 42, 43, 44]
    inputs = [(-100, -32, 31.75, 100), (-0.25, 0, 0.25, 1.25)]
    # Exercise every input code, on-grid and on both sides of a rounding boundary.
    for offset in (0, -0.12, 0.12, -0.16, 0.16):
        for base in range(-128, 128, 4):
            inputs.append(tuple((base + i) / 4 + offset for i in range(4)))
    run = runtime.tn_npu_model_run_f64_1d
    invalid = [(3, 4, 0), (4, 3, 0)]
    if check_nonfinite:
        invalid += [(4, 4, float("nan")), (4, 4, float("inf"))]
    for n, m, x in invalid:
        output = vector(*sentinel)
        assert run(handle, vector(x, 0, 1, 2), n, output, m) == -1
        assert list(output) == sentinel
    differences = []
    on_grid = 0
    for values in inputs:
        data, output = vector(*values), vector(*sentinel)
        assert run(handle, data, 4, output, 4) == 0, values
        grid = list(map(reference, values))
        expected = predict(grid)
        if list(output) != expected:
            candidates = (allowed_codes(raw, code) for raw, code in zip(values, grid))
            assert any(list(output) == predict(codes) for codes in product(*candidates)), (
                operator, values, expected, list(output))
        for x, y, actual in zip(values, expected, output):
            if x * 4 == round(x * 4):
                on_grid += 1
            if actual != y:
                differences.append((x, y, actual))
        assert list(data) == list(values)
        # A second run separates conversion of off-grid f32 ports from the
        # quantized operation itself. Keep negative inputs through Q/DQ.
        prepared = vector(*sentinel)
        assert run(handle, vector(*grid), 4, prepared, 4) == 0
        assert list(prepared) == expected, (grid, expected, list(prepared))
    return {"vectors": len(inputs), "values": 4 * len(inputs),
            "on_grid_values": on_grid, "prepared_exact_values": 4 * len(inputs),
            "raw_exact_values": 4 * len(inputs) - len(differences),
            "max_abs_error": max((abs(y-a) for x, y, a in differences), default=0),
            "mismatches": differences, "rejected_inputs": len(invalid)}


def supervise(command, output, provider, timeout):
    """Keep a blocked vendor call or shutdown from hanging the test runner."""
    results = output / "results.json"
    progress = output / "device-stage.txt"
    results.unlink(missing_ok=True)
    progress.unlink(missing_ok=True)
    deadline = None
    expired = False
    with subprocess.Popen(command) as worker:
        while worker.poll() is None:
            if deadline is None and progress.is_file():
                deadline = time.monotonic() + timeout
            if deadline is not None and time.monotonic() >= deadline:
                expired = True
                worker.kill()
                worker.wait()
                break
            time.sleep(0.05)
    if not expired and results.is_file() and worker.returncode in (0, 1):
        return worker.returncode
    stage = progress.read_text(encoding="utf8") if progress.is_file() else "build"
    failure = {"provider": provider, "stage": stage, "worker_exit": worker.returncode,
               "device_execution": "timeout" if expired else "worker_failed"}
    results.write_text(json.dumps(failure, indent=2) + "\n", encoding="utf8")
    print(json.dumps(failure), file=sys.stderr)
    return 124 if expired else 1


def main():
    if not __debug__:
        raise RuntimeError("The device verifier requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["AMD", "QNN"], required=True)
    parser.add_argument("--headers", type=Path, default=ROOT/"build/deps/onnxruntime-headers")
    parser.add_argument("--runtime", type=Path, default=ROOT/"build/deps/onnxruntime/onnxruntime/capi")
    parser.add_argument("--plugin", type=Path, help="Register this local ORT plugin for the device check")
    parser.add_argument("--cc", help="C compiler matching the Python host architecture")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch-headers", action="store_true")
    parser.add_argument("--contract-only", action="store_true")
    parser.add_argument("--require-device", action="store_true")
    parser.add_argument("--device-timeout", type=float, default=90,
                        help="seconds allowed for device execution and teardown")
    parser.add_argument("--device-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.contract_only and args.require_device:
        parser.error("--require-device cannot be combined with --contract-only")
    output, headers, vendor = args.out.resolve(), args.headers.resolve(), args.runtime.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not math.isfinite(args.device_timeout) or args.device_timeout <= 0:
        parser.error("--device-timeout must be positive and finite")
    if not args.device_worker and not args.contract_only:
        return supervise([sys.executable, *sys.argv, "--device-worker"], output,
                         args.provider, args.device_timeout)
    headers.mkdir(parents=True, exist_ok=True)
    report = {"provider": args.provider, "contract": "pending", "device_execution": "not_run", "commands": []}

    def stage(name):
        path = output / "device-stage.txt"
        pending = path.with_suffix(".tmp")
        pending.write_text(name, encoding="utf8")
        pending.replace(path)
        report["stage"] = name
    try:
        for name, digest in HEADERS.items():
            path = headers/name
            if not path.is_file() and args.fetch_headers:
                url = "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.23.2/include/onnxruntime/core/session/"+name
                data = urllib.request.urlopen(url, timeout=60).read()
                if hashlib.sha256(data).hexdigest() != digest:
                    raise RuntimeError("Header checksum mismatch: "+name)
                path.write_bytes(data)
            if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest:
                raise RuntimeError("Expected pinned ORT1.23.2 header: "+name)
        cc = args.cc or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
        if not cc and os.name == "nt":
            cc = "C:/msys64/mingw64/bin/gcc.exe"
        if not cc:
            raise RuntimeError("C compiler required")
        env = {**os.environ, "PATH": str(Path(cc).parent)+os.pathsep+os.environ.get("PATH", "")}
        common = [cc, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                  "-DTN_NPU_ORT_"+args.provider+"=1", "-I"+str(SDK), "-isystem", str(headers)]

        def command(argv, run_env=env):
            argv = list(map(str, argv))
            result = subprocess.run(argv, env=run_env, capture_output=True, text=True, timeout=180)
            report["commands"].append({"argv": argv, "returncode": result.returncode,
                                       "stdout": result.stdout, "stderr": result.stderr})
            if result.returncode:
                raise RuntimeError(result.stdout+result.stderr)
            return result

        command(common+["-I"+str(SDK/"include"), "-DTN_ENABLE_HOST_GUI=1", "-DTN_NATIVE_X64_ABI=1",
                        "-Wno-error", "-fsyntax-only", SDK/"src/tnrt.c"])
        report["production_runtime_compile"] = "pass"
        fixture = Path(__file__).with_name("ort_contract.c")
        executable = output/("contract.exe" if os.name == "nt" else "contract")
        flags = ["-static-libgcc"] if os.name == "nt" else ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-pthread", "-lm"]
        command(common+[fixture, "-o", executable]+flags)
        result = command([executable], {**env, "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1", "UBSAN_OPTIONS": "halt_on_error=1"})
        if "PASS " not in result.stdout or "test double; no device" not in result.stdout:
            raise AssertionError("contract marker missing")
        report["contract"] = "pass_test_double"
        if args.contract_only:
            return 0
        libraries = [vendor/"onnxruntime.dll"] if os.name == "nt" else sorted(vendor.glob("libonnxruntime.so*"))
        if not libraries or not libraries[0].is_file():
            raise RuntimeError("Real vendor C runtime library is required")
        # Windows searches System32 before PATH for an executable's imports.
        # Pip's Linux wheel also omits the public SONAME symlink. Stage the
        # pinned C library beside the test binaries to make identity explicit.
        staged_runtime = output/("onnxruntime.dll" if os.name == "nt" else "libonnxruntime.so.1")
        shutil.copyfile(libraries[0], staged_runtime)
        library = output/("npu.dll" if os.name == "nt" else "npu.so")
        flags = ["-static-libgcc"] if os.name == "nt" else ["-fPIC", "-pthread", "-lm", "-Wl,-rpath,"+str(output)]
        command(common+["-shared", fixture.with_name("ort_bridge.c"), libraries[0], "-o", library]+flags)
        model = output/"relu.onnx"
        model.write_bytes(fixture_model(quantized=args.provider == "QNN" and bool(args.plugin)))
        parser_test = output/("fixture-parser.exe" if os.name == "nt" else "fixture-parser")
        command(common+[fixture.with_name("onnx_fixture.c"), libraries[0], "-o", parser_test]+flags)
        command([parser_test, model], {**env, "PATH": str(vendor)+os.pathsep+env["PATH"]})
        report["owned_fixture_parser"] = "pass_not_device_execution"
        stage("initialization")
        directory = os.add_dll_directory(str(vendor)) if os.name == "nt" else None
        runtime = ctypes.CDLL(str(library))
        integer, pointer = ctypes.c_longlong, ctypes.POINTER(ctypes.c_double)
        for name, arguments in {
            "has_backend": [], "device_count": [], "init": [], "shutdown": [],
            "set_device": [integer], "model_load": [ctypes.c_char_p], "model_free": [integer],
            "model_run_f64_1d": [integer, pointer, integer, pointer, integer],
        }.items():
            function = getattr(runtime, "tn_npu_"+name)
            function.argtypes, function.restype = arguments, integer
        plugin_dir = None
        if args.plugin:
            path = args.plugin.resolve(strict=True)
            if os.name == "nt":
                plugin_dir = os.add_dll_directory(str(path.parent))
            os.environ["TN_NPU_EP_LIBRARY"] = str(path)
            report["plugin_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        count = runtime.tn_npu_device_count()
        report["dedicated_devices"] = count
        assert runtime.tn_npu_has_backend() == int(count > 0)
        data = (ctypes.c_double*4)(-3, 0, 1.25, 4)
        result = (ctypes.c_double*4)(41, 42, 43, 44)
        if not count:
            assert runtime.tn_npu_init() == -1
            assert runtime.tn_npu_set_device(0) == -1
            assert runtime.tn_npu_model_load(str(model).encode()) == -1
            assert runtime.tn_npu_model_run_f64_1d(1, data, 4, result, 4) == -1
            assert list(result) == [41, 42, 43, 44]
            report["absence_contract"] = "pass_no_fallback"
            report["device_execution"] = "unverified_no_hardware"
            if args.require_device:
                raise RuntimeError("Required dedicated NPU is absent; no device execution verified")
        else:
            assert runtime.tn_npu_init() == 0
            stage("Relu")
            handle = runtime.tn_npu_model_load(str(model).encode())
            assert handle > 0, "NPU could not compile the owned ReLU fixture"
            assert runtime.tn_npu_model_run_f64_1d(handle, data, 4, result, 4) == 0
            assert list(result) == [0, 0, 1.25, 4]
            if args.provider == "QNN" and args.plugin:
                report["cpu_reference"] = compare_qnn(runtime, handle)
                # Require exact results except next to a half-step, where HTP
                # may round to the other adjacent code. Report every deviation.
                for x, expected, actual in report["cpu_reference"]["mismatches"]:
                    assert (0 <= actual <= 31.75 and abs(actual - expected) == 0.25 and
                            abs(x - (expected + actual) / 2) <= 1 / 128), (x, expected, actual)
            assert runtime.tn_npu_model_free(handle) == 0
            assert runtime.tn_npu_model_run_f64_1d(handle, data, 4, result, 4) == -1
            assert list(result) == [0, 0, 1.25, 4]
            if args.provider == "QNN" and args.plugin:
                report["additional_graphs"] = {}
                for operator in ("MatMul", "Conv"):
                    stage(operator)
                    path = output / (operator.lower() + ".onnx")
                    path.write_bytes(fixture_model(True, operator))
                    other = runtime.tn_npu_model_load(str(path).encode())
                    assert other > 0, "Could not compile " + operator
                    try:
                        stats = compare_qnn(runtime, other, operator)
                        report["additional_graphs"][operator] = stats
                        assert stats["max_abs_error"] <= (0.5 if operator == "MatMul" else 0.25), stats
                    finally:
                        assert runtime.tn_npu_model_free(other) == 0
            if (report.get("cpu_reference", {}).get("mismatches") or
                    any(stats["mismatches"] for stats in report.get("additional_graphs", {}).values())):
                report["device_execution"] = "bounded_qdq_rounding_differences"
            else:
                report["device_execution"] = "pass_qdq_f32_ports" if args.provider == "QNN" and args.plugin else "pass_relu_f32_only"
        stage("shutdown")
        assert runtime.tn_npu_shutdown() == 0
        report["adapter_sha256"] = hashlib.sha256(library.read_bytes()).hexdigest()
        report["vendor_runtime_sha256"] = hashlib.sha256(libraries[0].read_bytes()).hexdigest()
        if directory:
            directory.close()
        if plugin_dir:
            plugin_dir.close()
        stage("complete")
        return 0
    except (AssertionError, RuntimeError, OSError) as error:
        if report.get("stage"):
            report["device_execution"] = "failed"
        report["error"] = str(error)
        return 1
    finally:
        (output/"results.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "commands"}, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
