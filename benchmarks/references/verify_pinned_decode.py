"""Reproduce the pinned Windows Qwen2.5 and TinyMoE decoder comparisons."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def execute(*args, code=0):
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True, timeout=600)
    require(result.returncode == code,
            f"{args} returned {result.returncode}, expected {code}: {result.stderr} {result.stdout}")
    return result.stdout


def counters(output):
    fields = output.split()
    return {key: int(value) for key, value in zip(fields[::2], fields[1::2], strict=True)}


def invalid_headers(generate, gguf):
    # A metadata-only prefix is sufficient for inspection. Keep the remainder
    # identical between each rejection test and the positive control.
    with gguf.open("rb") as f:
        prefix = f.read(16 << 20)
    require(prefix[:8] == b"GGUF\x03\0\0\0", "expected GGUF v3")
    count, = struct.unpack_from("<Q", prefix, 16)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "metadata.gguf"
        command = [generate, "--inspect-gguf", "qwen2", path]
        path.write_bytes(prefix)
        execute(*command)
        for key, value in [(b"qwen2.context_length", struct.pack("<II", 4, 1024)),
                           (b"qwen3.context_length", struct.pack("<II", 4, 1024)),
                           (b"", struct.pack("<II", 4, 1024)),
                           (b"invalid.boolean", struct.pack("<IB", 7, 2))]:
            path.write_bytes(prefix[:16] + struct.pack("<QQ", count + 1, len(key)) +
                             key + value + prefix[24:])
            execute(*command, code=2)
        path.write_bytes(prefix[:24])
        execute(*command, code=2)


def limits(args, model):
    case = model["cases"][0]
    size = len(case["ids"]) + 4

    def check(device, *flags, code=0, status=0, fallback=0):
        text = execute(args.generate, args.archive, device, 4, case["prompt"], "--ids", 1,
                       "--stats", 1, "--cpu-threads", 6, *flags, code=code)
        lines = text.splitlines()
        ids = [int(line) for line in lines if line.isdigit()]
        require(ids == ([] if code else case["expected"][:4]), f"unexpected output: {text}")
        if code in (1, 2, 3):
            return
        row = counters(" ".join(line for line in lines if not line.isdigit()))
        require(row["status"] == status and row["generated"] == len(ids) and
                row["fallback"] == fallback and row["device"] == (0 if device == "cuda" else -1),
                f"invalid placement or status: {row}")
        return row

    row = check("cpu", "--context", size, "--kv-page-rows", 4)
    require(row["cache_bytes"] == (size - 1) * 24576 and row["available"] == 4,
            f"wrong bounded KV allocation: {row}")
    check("cpu", "--context", size - 1, code=4, status=-2)
    check("cpu", "--context", 0, code=1)
    check("cpu", "--context", size, "--context", size, code=1)
    check("cpu", "--context", model["metadata"]["context"] + 1, code=3)
    check("cpu", "--host-bytes", 1, code=4, status=-3)
    if args.device == "cuda":
        check("cuda", "--cuda-bytes", 1, code=4, status=-3)
        recovered = check("auto", "--cuda-bytes", 1, fallback=3)
    else:
        check("cuda", code=2)
        recovered = check("auto", fallback=1)
    return {"exact_fit_cache_bytes": row["cache_bytes"], "auto_fallback": recovered["fallback"]}


def validate_report(report, pins):
    require(report["profile"] in pins["binaries"], "unknown reference platform")
    cuda = report["profile"] == "x64"
    require(not report["cuda_integer"] or cuda, "wrong integer profile")
    require(report["limits"] == {"exact_fit_cache_bytes": 196608, "auto_fallback": 3 if cuda else 1},
            "unexpected cache limit or fallback")
    for arch, model in pins["models"].items():
        result = report[arch]
        require(pins["reference"] in result["llama_cpp_version"], "unrecognized llama.cpp revision")
        require(result["model_sha256"] == model["sha256"] and result["context"] == 1024 and
                result["threads"] == 6 and result["runs"] > 0 and result["server_peak_rss_bytes"] > 0 and
                result["device"] == ("cuda" if cuda else "cpu"), "invalid model or device configuration")
        for case, row in zip(model["cases"], result["results"], strict=True):
            reference = case.get("expected_cuda", case["expected"]) if cuda else case["expected"]
            target = case.get("tezz_integer", reference) if report["cuda_integer"] else case["expected"]
            require(row["prompt"] == case["prompt"] and row["prompt_ids"] == case["ids"],
                    f"prompt drift: {arch}")
            require(row["reference_generated_ids"] == reference, f"reference drift: {arch}")
            require(row["generated_ids"] == target, f"TezzNative output drift: {arch}")
            prefix = next((i for i, (a, b) in enumerate(zip(reference, target)) if a != b), 32)
            require(row["reference_matching_prefix"] == prefix, "incorrect matching prefix")
            samples = row["samples"]
            native = samples["tezznative"][result["expert_cache_policy"] or "lru"]
            require(len(native) == len(samples["llama_cpp"]) == result["runs"], "missing samples")
            for t in samples["llama_cpp"]:
                require(t["prompt_n"] == len(case["ids"]) and t["predicted_n"] == 32 and
                        t["loopback_first_token_ns"] > 0 and t["predicted_ms"] > 0,
                        "incomplete reference request")
            for sample in native:
                require(sample["status"] == sample["fallback"] == 0 and sample["context"] == 1024 and
                        sample["device"] == (0 if cuda else -1) and sample["generated"] == 32 and
                        sample["prompt_tokens"] == len(case["ids"]) and sample["peak_process_rss_bytes"] > 0
                        and 0 < sample["first_token_ns"] < sample["elapsed_ns"], "invalid generator stats")
                row_bytes = 24576 if arch == "qwen2" else 15360
                require(sample["cache_bytes"] == (len(case["ids"]) + 31) * row_bytes,
                        "wrong KV allocation")
                if cuda:
                    require(0 < sample["cuda_tensor_peak"] <= sample["cuda_tensor_limit"],
                            "device tensor budget exceeded")
                    if arch == "qwen2":
                        require(sample["graph_steps"] == 31, "missing CUDA graph replay")
                    else:
                        require(sample["expert_cache_hits"] > 0 and sample["expert_cpu_fallbacks"] == 0
                                and 0 < sample["expert_cuda_peak_bytes"] <= 283115520,
                                "expected bounded CUDA expert reuse without CPU fallback")
            print(arch, "matching prefix", prefix, "of 32", flush=True)


def main():
    pins = json.loads((HERE / "gguf-pins.json").read_text())
    if sys.argv[1:] == ["--check-records"]:
        for name in ("arm64", "x64", "integer"):
            print(name)
            path = HERE / "results" / f"pinned-gguf-{name}.json"
            validate_report(json.loads(path.read_text()), pins)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("generate", "llama-server", "qwen2", "archive", "tinymoe", "output"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True,
                        help="cpu on ARM64 without CUDA, cuda on x64 with a CUDA device")
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--cuda-integer", action="store_true",
                        help="use CUDA Q8 integer products and default attention for dense Qwen")
    args = parser.parse_args()
    if args.cuda_integer and args.device != "cuda":
        parser.error("--cuda-integer requires --device cuda")
    cuda = args.device == "cuda"
    profile = "x64" if cuda else "arm64"
    for name, expected in pins["binaries"][profile].items():
        path = args.llama_server if name == "llama-server.exe" else args.llama_server.with_name(name)
        require(digest(path) == expected, f"wrong reference binary: {name}")
    models = pins["models"]
    require(digest(args.archive) == models["qwen2"]["archive_sha256"], "wrong Qwen archive")
    for arch, path in (("qwen2", args.qwen2), ("llama", args.tinymoe)):
        model = models[arch]
        require(digest(path) == model["sha256"], f"wrong {arch} GGUF")
        metadata = counters(execute(args.generate, "--inspect-gguf", arch, path))
        require(metadata == model["metadata"], f"wrong {arch} metadata: {metadata}")
        for case in model["cases"]:
            for source in ([path, args.archive] if arch == "qwen2" else [path]):
                ids = execute(args.generate, "--tokenize", source, case["prompt"])
                require(list(map(int, ids.split())) == case["ids"], f"wrong tokenizer IDs: {ids}")
    invalid_headers(args.generate, args.qwen2)
    report = {"profile": profile, "limits": limits(args, models["qwen2"]),
              "runtime": {p.name: digest(p) for p in [args.generate, *sorted(args.generate.parent.glob("tz*.dll")),
                                                       args.generate.with_name("tnrt.dll")]}}
    print("PASS pins, metadata, tokenizer IDs, malformed headers, limits and fallback", flush=True)
    report["cuda_integer"] = args.cuda_integer
    for arch, path in (("qwen2", args.qwen2), ("llama", args.tinymoe)):
        command = [sys.executable, HERE / "compare_moe.py", "--generate", args.generate,
                   "--llama-server", args.llama_server, "--device", args.device, "--model", path,
                   "--context", 1024, "--tokens", 32, "--runs", args.runs, "--threads", 6,
                   "--stream", "--report-reference-divergence"]
        if cuda:
            integer = args.cuda_integer and arch == "qwen2"
            os.environ.update(TEZZ_CUDA_Q8_INT8="1" if integer else "0",
                              TEZZ_CUDA_FAST_ATTENTION="0" if integer else "1",
                              TEZZ_CUDA_Q8_FP16="1", NVIDIA_TF32_OVERRIDE="0")
            command += ["--reference-flash-attention"]
        if arch == "qwen2":
            command += ["--archive", args.archive, "--require-cuda-graph" if cuda else "--weight-int8"]
        else:
            command += ["--moe-source-q8", "--expert-cache-policy", "reuse",
                        "--expert-cache-bytes", 283115520]
        for case in models[arch]["cases"]:
            command += ["--prompt", case["prompt"]]
        result = json.loads(execute(*command))
        report[arch] = result
    validate_report(report, pins)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
