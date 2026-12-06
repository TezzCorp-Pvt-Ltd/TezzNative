"""Compare native Tezz generation and the llama_stories260k C++ reference."""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess


def run(executable, *arguments):
    command = [str(executable.resolve()), *(str(arg) for arg in arguments)]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=180)
    if result.returncode:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"{executable.name} exited with {result.returncode}\n{details}")
    return result.stdout.splitlines()


def field(lines, name):
    for line in lines:
        values = line.split()
        if name in values:
            return int(values[values.index(name) + 1])
    raise ValueError(f"Missing benchmark field {name}")


def tezz_measure(args, prompt, executable=None):
    prefill = getattr(args, "prefill_rows", None)
    tuning = []
    if executable is None:
        if getattr(args, "tezz_fast_prefill", False):
            tuning.extend(("--cuda-prefill-attention", 1))
        if getattr(args, "tezz_vram_percent", 0):
            tuning.extend(("--cuda-vram-percent", args.tezz_vram_percent))
    lines = run(
        executable or args.tezz, args.archive, args.device, args.tokens, prompt,
        "--cpu-threads", 1, "--ids", 1, "--stats", 1, "--cuda-graph", int(args.tezz_cuda_graph),
        *(("--prefill-rows", prefill) if prefill is not None else ()),
        *tuning,
    )
    tokens = [int(line) for line in lines if line.isdecimal()]
    first = field(lines, "first_token_ns")
    return tokens, first, field(lines, "elapsed_ns") - first


def llama_measure(args, prompt, prompt_tokens):
    device = ["--cuda"] if args.device == "cuda" else []
    context = getattr(args, "context", 128)
    prefill = getattr(args, "prefill_rows", None)
    shape = ["--context", context] if context != 128 else []
    if prefill is not None:
        shape.extend(("--prefill", prefill))
    lines = run(args.reference, args.gguf, args.tokens, prompt, *device, *shape)
    ids = [int(line.split()[1]) for line in lines if line.startswith("prompt_token ")]
    if ids != prompt_tokens:
        raise ValueError("TezzNative and llama.cpp produced different prompt token IDs")
    tokens = [int(line.split()[1]) for line in lines if line.startswith("token ")]
    elapsed = sum(int(line.split()[1]) for line in lines if line.startswith("decode_ns "))
    return tokens, field(lines, "first_token_ns"), elapsed


def compare(args, prompt):
    ids = [int(line) for line in run(args.tezz, "--tokenize", args.archive, prompt)]
    context = getattr(args, "context", 128)
    if not ids or len(ids) + args.tokens > context:
        raise ValueError(f"The prompt and outputs exceed the {context}-token reference context")
    baseline = getattr(args, "tezz_baseline", None)
    if baseline:
        baseline_ids = [int(line) for line in run(baseline, "--tokenize", args.archive, prompt)]
        if ids != baseline_ids:
            raise ValueError("The TezzNative builds produced different prompt token IDs")
    measurements = {"tezznative": [], "llama_cpp": []}
    if baseline:
        measurements["tezznative_baseline"] = []
    names = tuple(measurements)
    expected = None
    for trial in range(args.rounds + 1):
        offset = trial % len(names)
        order = names[offset:] + names[:offset]
        for name in order:
            if name == "tezznative_baseline":
                tokens, first, decode = tezz_measure(args, prompt, baseline)
            elif name == "tezznative":
                tokens, first, decode = tezz_measure(args, prompt)
            else:
                tokens, first, decode = llama_measure(args, prompt, ids)
            if len(tokens) != args.tokens or first <= 0 or decode <= 0:
                raise ValueError(f"{name} did not finish the requested decode")
            if expected is None:
                expected = tokens
            if tokens != expected:
                mismatch = next(i for i, pair in enumerate(zip(tokens, expected)) if pair[0] != pair[1])
                raise ValueError(f"{name} diverged at output token {mismatch + 1} of {args.tokens}")
            if trial:
                measurements[name].append((first, decode))
    return {
        "prompt": prompt,
        "input_tokens": len(ids),
        "output_tokens": len(expected),
        "token_ids": expected,
        "results": {
            name: {
                "median_first_token_ms": median(first for first, _ in samples) / 1e6,
                "median_decode_tokens_s": median((args.tokens - 1) * 1e9 / decode for _, decode in samples),
                "samples_ns": [{"first_token": first, "decode": decode} for first, decode in samples],
            }
            for name, samples in measurements.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezz", type=Path, required=True)
    parser.add_argument("--tezz-baseline", type=Path, help="Previous TezzNative executable to time alongside llama.cpp")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True, help="Tezz archive exported from the reference weights")
    parser.add_argument("--gguf", type=Path, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    parser.add_argument("--tezz-cuda-graph", action="store_true")
    parser.add_argument("--prompt", action="append")
    parser.add_argument("--tokens", type=int, default=16)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--context", type=int, default=128, help="Context capacity in the llama.cpp reference")
    parser.add_argument("--prefill-rows", type=int, help="Use the same prompt chunk size in both engines")
    parser.add_argument("--tezz-fast-prefill", action="store_true", help="Use contiguous CUDA prompt attention in the candidate")
    parser.add_argument("--tezz-vram-percent", type=int, choices=range(0, 96), metavar="0..95", default=0)
    args = parser.parse_args()
    if not 3 <= args.context <= 32768 or not 2 <= args.tokens < args.context or args.rounds < 1:
        parser.error("choose a context up to 32768, at least two output tokens within it, and at least one timed round")
    if args.prefill_rows is not None and not 1 <= args.prefill_rows <= min(256, args.context):
        parser.error("the prompt chunk size must be between 1 and 256 and fit within the context")
    if args.tezz_cuda_graph and args.device != "cuda":
        parser.error("--tezz-cuda-graph requires --device cuda")
    report = {
        "device": args.device,
        "rounds": args.rounds,
        "kv_dtype": "fp32",
        "tezz_cuda_graph": args.tezz_cuda_graph,
        "prompts": [],
        "failures": [],
    }
    if args.context != 128:
        report["context"] = args.context
    if args.prefill_rows is not None:
        report["prefill_rows"] = args.prefill_rows
    for prompt in args.prompt or ["Once upon a time"]:
        try:
            report["prompts"].append(compare(args, prompt))
        except (ValueError, RuntimeError) as error:
            report["failures"].append({"prompt": prompt, "error": str(error)})
    print(json.dumps(report, indent=2))
    return int(bool(report["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
