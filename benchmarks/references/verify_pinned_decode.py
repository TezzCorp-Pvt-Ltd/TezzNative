"""Reproduce the pinned Windows Qwen2.5 and TinyMoE decoder comparisons."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from statistics import median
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
    require(len(fields[::2]) == len(set(fields[::2])), "duplicate counter")
    return {key: int(value) for key, value in zip(fields[::2], fields[1::2], strict=True)}


def invalid_headers(generate, gguf, arch):
    # A metadata-only prefix is sufficient for inspection. Keep the remainder
    # identical between each rejection test and the positive control.
    with gguf.open("rb") as f:
        prefix = f.read(16 << 20)
    require(prefix[:8] == b"GGUF\x03\0\0\0", "expected GGUF v3")
    count, = struct.unpack_from("<Q", prefix, 16)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "metadata.gguf"
        command = [generate, "--inspect-gguf", arch, path]
        path.write_bytes(prefix)
        execute(*command)
        family = arch.encode()
        for key, value in [(family + b".context_length", struct.pack("<II", 4, 1024)),
                           (b"qwen3.context_length", struct.pack("<II", 4, 1024)),
                           (family + b".attention.key_length", struct.pack("<II", 4, 0)),
                           (family + b".attention.value_length", struct.pack("<IB", 7, 1)),
                           (b"", struct.pack("<II", 4, 1024)),
                           (b"invalid.boolean", struct.pack("<IB", 7, 2))]:
            path.write_bytes(prefix[:16] + struct.pack("<QQ", count + 1, len(key)) +
                             key + value + prefix[24:])
            execute(*command, code=2)
        path.write_bytes(prefix[:24])
        execute(*command, code=2)


def limit_cases(model, cuda):
    case = model["cases"][0]
    size = len(case["ids"]) + 4
    expected = {
        f"cpu --context {size} --kv-page-rows 4": (0, 0, 0),
        f"cpu --context {size - 1}": (4, -2, 0),
        "cpu --context 0": (1, None, 0),
        f"cpu --context {size} --context {size}": (1, None, 0),
        f'cpu --context {model["metadata"]["context"] + 1}': (3, None, 0),
        "cpu --host-bytes 1": (4, -3, 0),
    }
    if cuda:
        expected.update({
            f"cuda --context {size} --cuda-graph 1": (0, 0, 0),
            f"cuda --context {size - 1} --cuda-graph 1": (4, -2, 0),
            "cuda --cuda-bytes 1": (4, -3, 0),
            "auto --cuda-bytes 1": (0, 0, 3),
        })
    else:
        expected.update({"cuda": (2, None, 0), "auto": (0, 0, 1)})
    return expected


def limits(args, model):
    probes = {}
    cuda = args.device == "cuda"
    for key, (code, status, _) in limit_cases(model, cuda).items():
        device, *flags = key.split()
        text = execute(args.generate, args.archive, device, 4, model["cases"][0]["prompt"],
                       "--ids", 1, "--stats", 1, "--cpu-threads", 6, *flags, code=code)
        lines = text.splitlines()
        probes[key] = {"exit": code, "ids": [int(line) for line in lines if line.isdigit()]}
        if status is not None:
            probes[key]["stats"] = counters(" ".join(line for line in lines if not line.isdigit()))
    validate_limits(probes, model, cuda)
    return probes


def validate_limits(probes, model, cuda):
    case = model["cases"][0]
    size = len(case["ids"]) + 4
    expected = limit_cases(model, cuda)
    require(probes.keys() == expected.keys(), "wrong set of limit probes")
    for key, (code, status, fallback) in expected.items():
        probe = probes[key]
        ids = [] if code else case["expected"][:4]
        require(probe["exit"] == code and probe["ids"] == ids, f"unexpected probe output: {key}")
        if status is None:
            continue
        stats = probe["stats"]
        device = 0 if key.startswith("cuda") else -1
        require((stats["status"], stats["generated"], stats["fallback"], stats["device"]) ==
                (status, len(ids), fallback, device), f"invalid placement or status: {key}")
        if status == -2:
            require(stats["context"] == size - 1 and stats["available"] == 3 and
                    stats["cache_bytes"] == 0 and stats.get("graph_steps", 0) == 0,
                    f"work done on an undersized context: {key}")
        if not code and "--context" in key:
            require(stats["context"] == size and stats["available"] == 4 and
                    stats["cache_bytes"] == (size - 1) * 24576, f"wrong bounded KV allocation: {key}")
            if device == 0:
                validate_graph(stats, 3)


def validate_graph(stats, steps):
    require(stats["graph_steps"] == steps and stats["graph_recoveries"] == 0 and
            stats["graph_workspace_bytes"] > 0, "incomplete CUDA graph replay")


def validate_medians(row, native, reference, tokens=32, summary="tezznative"):
    # Recompute published metrics from raw runs. Rates are medians of per-run rates.
    native_stats = {key: median(t[key] for t in native) for key in native[0]}
    native_stats["decode_tokens_per_second"] = median(
        (tokens - 1) * 1e9 / (t["elapsed_ns"] - t["first_token_ns"]) for t in native)
    ref_stats = {key: median(t[key] for t in reference)
                 for key in ("prompt_ms", "predicted_ms", "predicted_per_second", "loopback_first_token_ns")}
    ref_stats["decode_tokens_per_second"] = median(
        (tokens - 1) * 1000 / t["predicted_ms"] for t in reference)
    require(native_stats == row[summary] and ref_stats == row["llama_cpp"],
            "summary differs from recorded samples")


def validate_report(report, pins, *, record=None):
    require(report["profile"] in pins["binaries"], "unknown reference platform")
    cuda = report["profile"] == "x64"
    require(type(report["cuda_integer"]) is bool and (not report["cuda_integer"] or cuda),
            "wrong integer profile")
    mixed = report.get("cuda_mixed", False)
    dot = report.get("cpu_q8_dot", False)
    generation = report.get("cpu_generation_q8", False)
    require(type(generation) is bool and (not generation or not cuda) and
            all(report[arch].get("cpu_generation_q8", False) is generation for arch in ("qwen2", "llama")),
            "inconsistent CPU Q8 generation profile")
    rms = report.get("cpu_generation_rms_f32", False)
    require(type(rms) is bool and (not rms or not cuda) and
            all(report[arch].get("cpu_generation_rms_f32", False) is rms for arch in ("qwen2", "llama")),
            "inconsistent CPU generation RMS profile")
    require(type(mixed) is bool and type(dot) is bool and
            (not mixed or (cuda and not report["cuda_integer"])) and (not dot or not cuda),
            "incompatible Q8 profile")
    if record is not None:
        require(not mixed and not dot and not rms and not generation, "historical report cannot change precision")
        require(record == ("integer" if report["cuda_integer"] else report["profile"]),
                "report does not match published profile")
        require(report["runtime"] == pins["published_runtime"][report["profile"]], "wrong runtime hashes")
    evidence = report["inputs"]
    require(evidence["binaries"] == pins["binaries"][report["profile"]] and
            evidence["archive_sha256"] == pins["models"]["qwen2"]["archive_sha256"],
            "unrecognized reference binaries or archive")
    validate_limits(report["limits"], pins["models"]["qwen2"], cuda)
    matches = total = 0
    require(set(pins["models"]) == {"qwen2", "llama"}, "missing pinned architecture")
    for arch, model in pins["models"].items():
        require(len(model["cases"]) == 2, f"missing prompts: {arch}")
        dense = arch == "qwen2"
        require(evidence["metadata"][arch] == model["metadata"], f"metadata drift: {arch}")
        expected_ids = [case["ids"] for case in model["cases"]]
        sources = ("gguf", "archive") if dense else ("gguf",)
        require(evidence["tokenizers"][arch] == {source: expected_ids for source in sources},
                f"tokenizer drift: {arch}")
        result = report[arch]
        build = 1 if cuda else 187
        require(f'build {build}, commit {pins["reference"]})' in result["llama_cpp_version"],
                "unrecognized llama.cpp revision")
        require(result["require_cuda_graph"] is (cuda and (dense or mixed)) and
                result["reference_flash_attention"] is cuda and result["reference_cpu_experts"] is False and
                result["tezznative_cuda_vram_percent"] == (95 if cuda else None) and
                result["expert_cache_policy"] == (None if dense else "reuse") and
                result["expert_cache_bytes"] == (None if dense else 283115520) and
                result["moe_source_q8"] is (not dense) and result["alternate_profile"] is None and
                result["lookup_tokens"] is None, "unexpected decoder configuration")
        if record is not None:
            require(result["runs"] == 4, "published records require four runs")
        require(result["model_sha256"] == model["sha256"] and result["context"] == 1024 and
                result["threads"] == 6 and result["runs"] > 0 and result["server_peak_rss_bytes"] > 0 and
                result["device"] == ("cuda" if cuda else "cpu"), "invalid model or device configuration")
        for case, row in zip(model["cases"], result["results"], strict=True):
            reference = case.get("expected_cuda", case["expected"]) if cuda else case["expected"]
            target = case.get("tezz_integer", reference) if report["cuda_integer"] else case["expected"]
            if mixed:
                target = reference
            for key in ("reference_generated_ids", "generated_ids", "prompt_ids"):
                tokens = row[key]
                require(len(tokens) == (len(case["ids"]) if key == "prompt_ids" else 32) and
                        all(type(x) is int and 0 <= x < model["metadata"]["vocabulary"] for x in tokens),
                        f"invalid token sequence: {arch} {key}")
            require(row["prompt"] == case["prompt"] and row["prompt_ids"] == case["ids"],
                    f"prompt drift: {arch}")
            require(row["reference_generated_ids"] == reference, f"reference drift: {arch}")
            require(row["generated_ids"] == target, f"TezzNative output drift: {arch}")
            prefix = next((i for i, (a, b) in enumerate(zip(reference, target)) if a != b), 32)
            require(row["reference_matching_prefix"] == prefix, "incorrect matching prefix")
            samples = row["samples"]
            policy = result["expert_cache_policy"] or "lru"
            require(set(samples["tezznative"]) == {policy}, "wrong sample profile")
            native = samples["tezznative"][policy]
            require(len(native) == len(samples["llama_cpp"]) == result["runs"], "missing samples")
            for t in samples["llama_cpp"]:
                require(t["prompt_n"] == len(case["ids"]) and t["predicted_n"] == 32 and
                        t["loopback_first_token_ns"] > 0 and t["predicted_ms"] > 0,
                        "incomplete reference request")
            for sample in native:
                require(sample["status"] == sample["fallback"] == 0 and sample["context"] == 1024 and
                        sample["device"] == (0 if cuda else -1) and sample["generated"] == 32 and
                        sample["prompt_tokens"] == len(case["ids"]) and sample["peak_process_rss_bytes"] > 0
                        and sample["available"] == 1024 - len(case["ids"]) and sample["model_tensor_bytes"] > 0
                        and 0 < sample["first_token_ns"] < sample["elapsed_ns"] <= sample["wall_ns"], "invalid generator stats")
                row_bytes = 24576 if arch == "qwen2" else 15360
                require(sample["cache_bytes"] == (len(case["ids"]) + 31) * row_bytes,
                        "wrong KV allocation")
                if cuda:
                    require(0 < sample["cuda_tensor_peak"] <= sample["cuda_tensor_limit"],
                            "device tensor budget exceeded")
                    if arch == "qwen2":
                        validate_graph(sample, 31)
                    else:
                        if mixed:
                            validate_graph(sample, 31)
                            require(sample["expert_cache_evictions"] == sample["expert_cache_bypasses"] == 0
                                    and sample["expert_cuda_peak_bytes"] == sample["expert_host_bytes"],
                                    "expected a fully resident packed expert bank")
                        require(sample["expert_cache_hits"] > 0 and sample["expert_cpu_fallbacks"] == 0
                                and 0 < sample["expert_cuda_peak_bytes"] <= 283115520,
                                "expected bounded CUDA expert reuse without CPU fallback")
            validate_medians(row, native, samples["llama_cpp"])
            total += 1
            matches += prefix == 32
            if prefix != 32:
                print(f'{arch} {case["prompt"]!r}: first difference at token {prefix + 1}, '
                      f'TezzNative {target[prefix]}, llama.cpp {reference[prefix]}')
    print(f"Verified {total} pinned sequences. Exact llama.cpp agreement: {matches}/{total}.", flush=True)
    return matches == total


def main():
    pins = json.loads((HERE / "gguf-pins.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-records", action="store_true", help="verify the published JSON offline")
    parser.add_argument("--require-parity", action="store_true", help="fail even on known token differences")
    paths = ("generate", "llama-server", "qwen2", "archive", "tinymoe", "output")
    for name in paths:
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve())
    parser.add_argument("--device", choices=("cpu", "cuda"),
                        help="cpu on ARM64 without CUDA, cuda on x64 with a CUDA device")
    parser.add_argument("--runs", type=int)
    parser.add_argument("--cuda-integer", action="store_true",
                        help="use CUDA Q8 integer products and default attention for dense Qwen")
    parser.add_argument("--cuda-mixed", action="store_true",
                        help="quantize short prompts and feed-forward activations for CUDA Qwen")
    parser.add_argument("--cpu-q8-dot", action="store_true",
                        help="enable ARM64 Q8_0 activation dot products for CPU inference")
    args = parser.parse_args()
    if args.cuda_mixed and (args.device != "cuda" or args.cuda_integer):
        parser.error("--cuda-mixed requires CUDA without --cuda-integer")
    if args.cpu_q8_dot and args.device != "cpu":
        parser.error("--cpu-q8-dot requires --device cpu")
    supplied = {name for name in (*paths, "device", "runs")
                if getattr(args, name.replace("-", "_")) is not None}
    if args.check_records:
        if supplied or args.cuda_integer:
            parser.error("--check-records accepts only --require-parity")
        exact = True
        for name in ("arm64", "x64", "integer"):
            print(name)
            path = HERE / "results" / f"pinned-gguf-{name}.json"
            exact &= validate_report(json.loads(path.read_text()), pins, record=name)
        return int(args.require_parity and not exact)
    for name in (*paths, "device"):
        if name not in supplied:
            parser.error(f"missing --{name}")
    if args.runs is None:
        args.runs = 4
    if args.runs < 1:
        parser.error("--runs must be positive")
    if args.cuda_integer and args.device != "cuda":
        parser.error("--cuda-integer requires --device cuda")
    cuda = args.device == "cuda"
    profile = "x64" if cuda else "arm64"
    evidence = {"binaries": {}, "metadata": {}, "tokenizers": {},
                "archive_sha256": digest(args.archive)}
    for name, expected in pins["binaries"][profile].items():
        path = args.llama_server if name == "llama-server.exe" else args.llama_server.with_name(name)
        evidence["binaries"][name] = digest(path)
        require(evidence["binaries"][name] == expected, f"wrong reference binary: {name}")
    models = pins["models"]
    require(evidence["archive_sha256"] == models["qwen2"]["archive_sha256"], "wrong Qwen archive")
    for arch, path in (("qwen2", args.qwen2), ("llama", args.tinymoe)):
        model = models[arch]
        require(digest(path) == model["sha256"], f"wrong {arch} GGUF")
        metadata = counters(execute(args.generate, "--inspect-gguf", arch, path))
        require(metadata == model["metadata"], f"wrong {arch} metadata: {metadata}")
        evidence["metadata"][arch] = metadata
        invalid_headers(args.generate, path, arch)
        sources = {"gguf": path}
        if arch == "qwen2":
            sources["archive"] = args.archive
        evidence["tokenizers"][arch] = {}
        for name, source in sources.items():
            observed = evidence["tokenizers"][arch][name] = []
            for case in model["cases"]:
                ids = execute(args.generate, "--tokenize", source, case["prompt"])
                observed.append(list(map(int, ids.split())))
                require(observed[-1] == case["ids"], f"wrong tokenizer IDs: {ids}")
    if cuda:
        os.environ.update(TEZZ_CUDA_Q8_INT8="0", TEZZ_CUDA_Q8_MMA="0", TEZZ_CUDA_FAST_ATTENTION="1",
                          TEZZ_CUDA_Q8_WIDE_FFN="0", TEZZ_CUDA_PROMPT_MMA="0",
                          TEZZ_CUDA_Q8_FP16="1", NVIDIA_TF32_OVERRIDE="0")
    report = {"profile": profile, "inputs": evidence, "limits": limits(args, models["qwen2"]),
              "runtime": {p.name: digest(p) for p in [args.generate, *sorted(args.generate.parent.glob("tz*.dll")),
                                                       args.generate.with_name("tnrt.dll")]}}
    print("PASS pins, metadata, tokenizer IDs, malformed headers, limits and fallback", flush=True)
    report["cuda_integer"] = args.cuda_integer
    report["cuda_mixed"] = args.cuda_mixed
    report["cpu_q8_dot"] = args.cpu_q8_dot
    report["cpu_generation_q8"] = args.device == "cpu" and os.environ.get("TEZZ_CPU_GENERATION_Q8") == "1"
    report["cpu_generation_rms_f32"] = args.device == "cpu" and os.environ.get("TEZZ_CPU_GENERATION_RMS_F32") == "1"
    os.environ["TEZZ_CPU_Q8_DOT"] = "1" if args.cpu_q8_dot else "0"
    for arch, path in (("qwen2", args.qwen2), ("llama", args.tinymoe)):
        command = [sys.executable, HERE / "compare_moe.py", "--generate", args.generate,
                   "--llama-server", args.llama_server, "--device", args.device, "--model", path,
                   "--context", 1024, "--tokens", 32, "--runs", args.runs, "--threads", 6,
                   "--stream", "--report-reference-divergence"]
        if cuda:
            integer = args.cuda_integer and arch == "qwen2"
            os.environ.update(TEZZ_CUDA_Q8_MIXED="1" if args.cuda_mixed and arch == "qwen2" else "0",
                              TEZZ_CUDA_Q8_INT8="1" if integer else "0",
                              TEZZ_CUDA_FAST_ATTENTION="0" if integer else "1",
                              TEZZ_CUDA_Q8_FP16="1", NVIDIA_TF32_OVERRIDE="0")
            command += ["--reference-flash-attention"]
        if arch == "qwen2":
            command += ["--archive", args.archive, "--require-cuda-graph" if cuda else "--weight-int8"]
        else:
            if args.cuda_mixed:
                command += ["--require-cuda-graph"]
            command += ["--moe-source-q8", "--expert-cache-policy", "reuse",
                        "--expert-cache-bytes", 283115520]
        for case in models[arch]["cases"]:
            command += ["--prompt", case["prompt"]]
        result = json.loads(execute(*command))
        report[arch] = result
    exact = validate_report(report, pins)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(args.require_parity and not exact)


if __name__ == "__main__":
    sys.exit(main())
