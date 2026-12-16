"""Compare matched greedy inference on a GGUF or its TezzNative archive."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import statistics
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from compare_stories260k import run_process, windows_peak_rss


def request(port, endpoint, data=None):
    body = None if data is None else json.dumps(data).encode()
    with urlopen(Request(f"http://127.0.0.1:{port}/{endpoint}", body,
                         {"Content-Type": "application/json"}), timeout=60) as response:
        return json.load(response)


def completion(port, body, stream):
    if not stream:
        return request(port, "completion", body)
    query = Request(f"http://127.0.0.1:{port}/completion",
                    json.dumps(dict(body, stream=True)).encode(),
                    {"Content-Type": "application/json"})
    tokens = []
    start = time.perf_counter_ns()
    with urlopen(query, timeout=120) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            event = json.loads(line[5:])
            if event.get("tokens"):
                if not tokens:
                    first = time.perf_counter_ns() - start
                tokens.extend(event["tokens"])
            if event.get("stop"):
                if not tokens or event.get("truncated") or event["timings"]["predicted_n"] != len(tokens):
                    raise RuntimeError("invalid or truncated llama.cpp stream")
                event["timings"]["loopback_first_token_ns"] = first
                event["tokens"] = tokens
                return event
    raise RuntimeError("missing final llama.cpp timing event")


def configure_q8(args):
    """Select one precision profile for a whole sweep, independent of prompt content."""
    if not args.cuda_q8_profile:
        return
    if args.device != "cuda" or not args.archive or args.weight_int8:
        raise ValueError("CUDA Q8 profiles require a dense CUDA archive without --weight-int8")
    compact = args.cuda_q8_profile == "compact"
    if args.kv_fp16 and not compact:
        raise ValueError("only the compact preset uses --kv-fp16")
    args.kv_fp16 = compact
    if args.prefill_rows is None:
        args.prefill_rows = 1024
    os.environ.update(
        TEZZ_CUDA_FAST_ATTENTION="1", TEZZ_CUDA_Q8_FP16="1", TEZZ_CUDA_Q8_MIXED="1",
        TEZZ_CUDA_Q8_INT8=("prefill" if args.cuda_q8_profile == "adaptive-mma" else
                           "1" if compact or args.cuda_q8_profile == "integer" else "0"),
        TEZZ_CUDA_Q8_MMA={"mixed": "0", "mixed-mma": "1", "wide-mma": "1", "integer": "1",
                          "adaptive-mma": "1", "warp-mma": "1", "compact": "fp16-scale"}[args.cuda_q8_profile],
        TEZZ_CUDA_Q8_WIDE_FFN={"wide-mma": "1", "warp-mma": "warp"}.get(args.cuda_q8_profile, "0"),
        TEZZ_CUDA_PROMPT_MMA="1" if args.cuda_q8_profile in ("adaptive-mma", "warp-mma") else "0",
        NVIDIA_TF32_OVERRIDE="0",
    )


def tezz(args, prompt, policy, rss_path, source_q8, executable=None):
    flags = ["--stats", "1", "--ids", "1", "--cpu-threads", str(args.threads)]
    if getattr(args, "context", None):
        flags += ["--context", str(args.context)]
    if getattr(args, "kv_fp16", False):
        flags += ["--kv-fp16", "1"]
    if getattr(args, "prefill_rows", None) is not None:
        flags += ["--prefill-rows", str(args.prefill_rows)]
    if args.device == "cuda" and args.archive is None:
        flags += ["--expert-cache-bytes", str(args.expert_cache_bytes),
                  "--expert-cache-policy", policy]
    vram_percent = getattr(args, "cuda_vram_percent", 95)
    if args.device == "cuda":
        flags += ["--cuda-vram-percent", str(vram_percent)]
    if args.weight_int8:
        flags += ["--weight-int8", "1"]
    lookup = getattr(args, "lookup", 0)
    if lookup:
        flags += ["--lookup-tokens", str(lookup)]
    if source_q8:
        flags += ["--moe-source-q8", "1"]
    command = [str(executable or args.generate), str(args.archive or args.model), args.device,
               str(args.tokens), prompt, *flags]
    stdout, wall_ns, rss = run_process(command, rss_path)
    lines = stdout.splitlines()
    tokens = [int(line) for line in lines if line.isdigit()]
    stats = {}
    used_int8 = False
    for line in lines:
        fields = line.split()
        if fields and not line.isdigit():
            if fields == ["weight_profile", "int8"]:
                used_int8 = True
                continue
            for key, value in zip(fields[::2], fields[1::2], strict=True):
                if key in stats:
                    raise RuntimeError(f"duplicate decoder counter: {key}")
                stats[key] = int(value)
    if stats["status"] != 0 or stats["generated"] != len(tokens):
        raise RuntimeError(f"invalid TezzNative counters: {stats}")
    if stats["device"] != (-1 if args.device == "cpu" else 0) or used_int8 != args.weight_int8:
        raise RuntimeError("TezzNative reported a different execution profile")
    if getattr(args, "require_cuda_graph", False) and stats.get("graph_steps") != len(tokens) - 1:
        raise RuntimeError(f"expected every decode step to use a CUDA Graph: {stats}")
    if args.device == "cuda" and vram_percent:
        if not 0 <= stats["cuda_tensor_peak"] <= stats.get("cuda_tensor_limit", -1):
            raise RuntimeError(f"generation exceeded the profiled CUDA limit: {stats}")
    if args.device == "cuda" and args.archive is None:
        if not 0 <= stats["expert_cuda_peak_bytes"] <= args.expert_cache_bytes:
            raise RuntimeError(f"CUDA expert cache exceeded its configured budget: {stats}")
    stats.update(wall_ns=wall_ns, peak_process_rss_bytes=rss)
    return tokens, stats


def wait_for_server(server, port, log):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and server.poll() is None:
        try:
            if request(port, "health").get("status") == "ok":
                return
        except (URLError, TimeoutError):
            time.sleep(.1)
    log.seek(0)
    raise RuntimeError(log.read().decode(errors="replace"))


def summarize_native(samples, token_count):
    result = {key: statistics.median(row[key] for row in samples) for key in samples[0]}
    decode_rates = [(token_count - 1) * 1e9 / (row["elapsed_ns"] - row["first_token_ns"])
                    for row in samples if row["elapsed_ns"] > row["first_token_ns"]]
    if token_count > 1 and len(decode_rates) == len(samples):
        result["decode_tokens_per_second"] = statistics.median(decode_rates)
    return result


def diagnose_divergence(port, row):
    """Replay the original request outside the timing loop, preserving its prefill boundaries."""
    prefix = row["reference_matching_prefix"]
    expected = row["reference_generated_ids"]
    if prefix == len(expected):
        return None
    reply = request(port, "completion", {
        "prompt": row["prompt_ids"], "n_predict": len(expected), "temperature": 0,
        "cache_prompt": False, "return_tokens": True, "repeat_penalty": 1.0, "n_probs": 8,
    })
    if reply["tokens"] != expected:
        raise RuntimeError("diagnostic replay changed the reference continuation")
    scores = reply["completion_probabilities"][prefix]["top_logprobs"]
    if not scores or scores[0]["id"] != expected[prefix]:
        raise RuntimeError("diagnostic ranking disagrees with the reference token")
    return {"first_difference": prefix + 1,
            "reference_top": [{"id": item["id"], "logprob": item["logprob"]} for item in scores]}


def compare(args, port, prompt, rss_path):
    command = [str(args.generate), "--tokenize", str(args.archive or args.model), prompt]
    ids = [int(line) for line in subprocess.check_output(command, encoding="utf-8").splitlines()]
    reference_ids = request(port, "tokenize", {"content": prompt, "add_special": True})["tokens"]
    if ids != reference_ids:
        raise RuntimeError(f"prompt token mismatch: {ids} != {reference_ids}")
    body = {"prompt": ids, "n_predict": args.tokens, "temperature": 0,
            "cache_prompt": False, "return_tokens": True, "repeat_penalty": 1.0}
    profiles = [(args.expert_cache_policy, args.expert_cache_policy, args.moe_source_q8,
                 args.generate)]
    if args.against_expert_cache_policy:
        profiles.append((args.against_expert_cache_policy, args.against_expert_cache_policy,
                         args.moe_source_q8, args.generate))
    if args.against_expanded_q8:
        profiles.append(("expanded-q8", args.expert_cache_policy, False, args.generate))
    if args.against_generate:
        profiles.append(("control", args.expert_cache_policy, args.moe_source_q8,
                         args.against_generate))
    native = {name: [] for name, *_ in profiles}
    reference = []
    generated = None
    reference_tokens = None
    for sample in range(args.runs + 1):
        # Reverse the order of the profiles and the reference on paired rounds.
        if sample % 2:
            rows = [(name, *tezz(args, prompt, policy, rss_path, packed, executable))
                    for name, policy, packed, executable in reversed(profiles)]
            reply = completion(port, body, args.stream)
        else:
            reply = completion(port, body, args.stream)
            rows = [(name, *tezz(args, prompt, policy, rss_path, packed, executable))
                    for name, policy, packed, executable in profiles]
        if reference_tokens is None:
            reference_tokens = reply["tokens"]
        if reference_tokens != reply["tokens"] or len(reference_tokens) != args.tokens:
            raise RuntimeError(f"reference generation changed or stopped before {args.tokens} tokens")
        for policy, target, stats in rows:
            if args.context and (stats.get("context"), stats.get("prompt_tokens"),
                                 stats.get("fallback")) != (args.context, len(ids), 0):
                raise RuntimeError(f"unexpected decoder configuration: {stats}")
            if generated is None:
                generated = target
            if target != generated or len(target) != args.tokens:
                raise RuntimeError(f"{policy} changed TezzNative's output or stopped early: {target}")
            if target != reference_tokens and not args.report_reference_divergence:
                raise RuntimeError(f"{policy} generated token mismatch: {target} != {reference_tokens}")
            if sample:
                native[policy].append(stats)
        if sample:
            reference.append(reply["timings"])
    matching = next((i for i, (a, b) in enumerate(zip(generated, reference_tokens)) if a != b), len(generated))
    result = {"prompt": prompt, "prompt_ids": ids, "generated_ids": generated,
              "reference_generated_ids": reference_tokens, "reference_matching_prefix": matching,
              "tezznative": summarize_native(native[profiles[0][0]], len(generated)),
              "llama_cpp": {}, "samples": {"tezznative": native, "llama_cpp": reference}}
    if len(profiles) == 2:
        result["tezznative_alternate"] = summarize_native(native[profiles[1][0]], len(generated))
    for key in ("prompt_ms", "predicted_ms", "predicted_per_second"):
        result["llama_cpp"][key] = statistics.median(row[key] for row in reference)
    if args.stream:
        result["llama_cpp"]["loopback_first_token_ns"] = statistics.median(
            row["loopback_first_token_ns"] for row in reference)
        result["llama_cpp"]["decode_tokens_per_second"] = statistics.median(
            (args.tokens - 1) * 1000 / row["predicted_ms"] for row in reference)
    if args.diagnose_divergence and matching < len(reference_tokens):
        result["diagnostic"] = diagnose_divergence(port, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--llama-server", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--model", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--archive", type=lambda p: Path(p).resolve(),
                        help="dense TezzNative archive imported from the GGUF")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--expert-cache-bytes", type=int, default=268435456)
    parser.add_argument("--expert-cache-policy", choices=("lru", "reuse"), default="lru")
    parser.add_argument("--moe-source-q8", action="store_true")
    alternate = parser.add_mutually_exclusive_group()
    alternate.add_argument("--against-expert-cache-policy", choices=("lru", "reuse"))
    alternate.add_argument("--against-expanded-q8", action="store_true")
    alternate.add_argument("--against-generate", type=lambda p: Path(p).resolve(),
                           help="check and time a control executable with the same options")
    parser.add_argument("--reference-cpu-experts", action="store_true")
    parser.add_argument("--reference-flash-attention", action="store_true",
                        help="turn on Flash Attention in the llama.cpp reference")
    parser.add_argument("--require-cuda-graph", action="store_true",
                        help="verify TezzNative used CUDA Graph replay for every decode step")
    parser.add_argument("--cuda-vram-percent", type=int, choices=range(96), metavar="0..95", default=95,
                        help="TezzNative device memory ceiling for CUDA runs (default: 95)")
    parser.add_argument("--report-reference-divergence", action="store_true",
                        help="record differences from llama.cpp while requiring TezzNative profiles to agree")
    parser.add_argument("--weight-int8", action="store_true")
    parser.add_argument("--lookup", type=int, choices=range(1, 16), metavar="1..15",
                        help="enable prompt lookup in both engines with this maximum draft length")
    parser.add_argument("--context", type=int)
    parser.add_argument("--cuda-q8-profile", choices=("mixed", "mixed-mma", "wide-mma", "adaptive-mma", "warp-mma", "integer", "compact"),
                        help="set CUDA precision for all prompts, defaulting to 1024 prefill rows")
    parser.add_argument("--kv-fp16", action="store_true",
                        help="use FP16 KV storage in TezzNative and retain the FP32 reference")
    parser.add_argument("--prefill-rows", type=int, choices=range(1025), metavar="0..1024",
                        help="override TezzNative prompt chunk size")
    parser.add_argument("--stream", action="store_true",
                        help="measure llama.cpp loopback time to first token and server peak RSS")
    parser.add_argument("--diagnose-divergence", action="store_true",
                        help="replay mismatches after timing to record the reference top eight tokens")
    parser.add_argument("--prompt", action="append", required=True)
    parser.add_argument("--tokens", type=int, default=32)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.diagnose_divergence and not args.report_reference_divergence:
        parser.error("--diagnose-divergence requires --report-reference-divergence")
    try:
        configure_q8(args)
    except ValueError as error:
        parser.error(str(error))
    if args.context is not None and args.context < 1:
        parser.error("context must be positive")
    if args.stream and (args.tokens < 2 or platform.system() not in ("Windows", "Linux")):
        parser.error("stream measurements require Windows or Linux and at least two tokens")
    if args.runs < 1 or args.tokens < 1 or not 1 <= args.threads <= 32 or args.expert_cache_bytes < 0:
        parser.error("expected positive runs, tokens and threads, and a nonnegative expert cache")
    if args.against_expert_cache_policy and (args.archive or args.device != "cuda" or
                                            args.against_expert_cache_policy == args.expert_cache_policy):
        parser.error("compare two distinct expert policies on a CUDA GGUF run")
    if args.weight_int8 and args.archive is None:
        parser.error("integer dot products require a packed dense archive")
    if args.require_cuda_graph and (args.device != "cuda" or (args.archive is None and not args.moe_source_q8) or args.lookup):
        parser.error("CUDA Graph verification requires a CUDA archive or packed MoE without prompt lookup")
    if (args.moe_source_q8 and args.archive is not None) or (args.against_expanded_q8 and not args.moe_source_q8):
        parser.error("compare resident and expanded Q8 using --moe-source-q8 and its GGUF")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    gpu_layers = "999" if args.device == "cuda" else "0"
    flash_attention = "on" if args.reference_flash_attention else "off"
    command = [str(args.llama_server), "-m", str(args.model), "-ngl", gpu_layers,
               "-t", str(args.threads), "-ctk", "f32", "-ctv", "f32", "-fa", flash_attention,
               "--host", "127.0.0.1", "--port", str(port), "-np", "1"]
    if args.context:
        command += ["-c", str(args.context)]
    if args.reference_cpu_experts:
        command += ["-cmoe"]
    if args.lookup:
        command += ["--spec-type", "ngram-simple", "--spec-ngram-simple-size-n", "3",
                    "--spec-ngram-simple-size-m", str(args.lookup)]
    server_peak = None
    with tempfile.TemporaryDirectory() as workdir, tempfile.TemporaryFile() as log:
        with subprocess.Popen(command, stdout=log, stderr=log) as server:
            try:
                wait_for_server(server, port, log)
                results = [compare(args, port, prompt, Path(workdir) / "rss.txt") for prompt in args.prompt]
                if args.stream:
                    if platform.system() == "Windows":
                        server_peak = windows_peak_rss(server._handle)
                    else:
                        lines = Path(f"/proc/{server.pid}/status").read_text().splitlines()
                        server_peak = next(int(s.split()[1]) * 1024 for s in lines if s.startswith("VmHWM:"))
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
    version = subprocess.check_output([str(args.llama_server), "--version"], encoding="utf-8",
                                      stderr=subprocess.STDOUT, timeout=15).strip()
    with args.model.open("rb") as model:
        checksum = hashlib.file_digest(model, "sha256").hexdigest()
    print(json.dumps({"device": args.device, "platform": platform.platform(),
                      "threads": args.threads, "runs": args.runs,
                      "server_peak_rss_bytes": server_peak,
                      "weight_int8": args.weight_int8,
                      "cpu_generation_q8": args.device == "cpu" and os.environ.get("TEZZ_CPU_GENERATION_Q8") == "1",
                      "cpu_generation_rms_f32": args.device == "cpu" and os.environ.get("TEZZ_CPU_GENERATION_RMS_F32") == "1",
                      "cpu_q8_dot": os.environ.get("TEZZ_CPU_Q8_DOT") == "1",
                      "prefill_rows": args.prefill_rows,
                      "tezznative_kv": "f16" if args.kv_fp16 else "f32",
                      "reference_kv": "f32",
                      "cuda_flags": {name: os.environ.get(name) for name in (
                          "TEZZ_CUDA_FAST_ATTENTION", "TEZZ_CUDA_Q8_FP16", "TEZZ_CUDA_Q8_INT8",
                          "TEZZ_CUDA_Q8_MIXED", "TEZZ_CUDA_Q8_MMA", "TEZZ_CUDA_Q8_WIDE_FFN",
                          "TEZZ_CUDA_PROMPT_MMA", "NVIDIA_TF32_OVERRIDE"
                      )} if args.device == "cuda" else None,
                      "model_sha256": checksum, "context": args.context,
                      "expert_cache_bytes": args.expert_cache_bytes if args.archive is None else None,
                      "expert_cache_policy": args.expert_cache_policy if args.archive is None else None,
                      "moe_source_q8": args.moe_source_q8,
                      "alternate_profile": ("control" if args.against_generate else
                                            "expanded-q8" if args.against_expanded_q8 else
                                            args.against_expert_cache_policy),
                      "reference_cpu_experts": args.reference_cpu_experts,
                      "reference_flash_attention": args.reference_flash_attention,
                      "require_cuda_graph": args.require_cuda_graph,
                      "tezznative_cuda_vram_percent": args.cuda_vram_percent if args.device == "cuda" else None,
                      "lookup_tokens": args.lookup,
                      "llama_cpp_version": version, "results": results}, indent=2))


if __name__ == "__main__":
    main()
