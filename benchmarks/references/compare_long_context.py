#!/usr/bin/env python3
"""Compare greedy CUDA serving against an independent batched llama.cpp prefill."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from compare_stories260k_serving import write_trace


def invoke(executable, *args):
    result = subprocess.run([str(Path(executable).resolve()), *map(str, args)], capture_output=True,
                            encoding="utf-8", errors="replace", timeout=600)
    if result.returncode:
        raise RuntimeError(f"{Path(executable).name} returned {result.returncode}: "
                           f"{result.stderr[-2000:]} {result.stdout[-2000:]}")
    return result.stdout.splitlines()


def tokens(lines, prefix):
    return [int(line[len(prefix):]) for line in lines if line.startswith(prefix)]


def tokenizer(executable, model, path):
    lines = invoke(executable, model, "--tokenize-text", path)
    ids = list(map(int, lines))
    if not ids or ids[0] != len(ids) - 1:
        raise ValueError("inconsistent tokenizer output")
    return ids[1:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--generator", required=True)
    parser.add_argument("--serving-trace", required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--length", action="append", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--prefill", type=int, default=128)
    parser.add_argument("--variants", choices=range(1, 5), type=int, default=4)
    args = parser.parse_args()
    if any(not 128 <= length <= 32736 for length in args.length) or not 1 <= args.prefill <= 256:
        parser.error("choose a prefill width of 1 through 256 and a prompt length of 128 through 32736")
    quality = []
    fixtures = []
    with tempfile.TemporaryDirectory() as scratch:
        workdir = Path(scratch)
        text_file = workdir / "passage.txt"
        ids_file = workdir / "prompt.ids"
        trace = workdir / "trace.bin"
        topics = ("mountain weather", "railway timetables", "orchard harvests", "coastal tides")
        for variant, topic in enumerate(topics[:args.variants]):
            paragraphs = [f"Notebook entry {i} on {topic}. The first observation differs from the previous report. "
                          f"Team {i % 7} read {i * 19 % 137} records and archived the original notes.\n" for i in range(52)]
            text_file.write_text("".join(paragraphs), encoding="utf-8")
            ref = tokenizer(args.reference, args.gguf, text_file)
            tezz = invoke(args.generator, "--tokenize-text", args.archive, text_file)
            if len(ref) < 2 or not tezz or int(tezz[0]) != len(ref) or ref != list(map(int, tezz[1:])):
                raise ValueError(f"tokenizer mismatch on {topic}")
            for length in args.length:
                # Keep the tokenized BOS once and extend the passage before slicing at a fixed position.
                tiled = ref + ref[1:] * (length // max(1, len(ref) - 1))
                prompt = tiled[:length]
                context = min(32768, ((length + 32 + 127) // 128) * 128)
                ids_file.write_text(" ".join(map(str, prompt)), encoding="ascii")
                reference = invoke(args.reference, args.gguf, 32, ids_file, "--cuda", "--token-file",
                                   "--context", context, "--prefill", args.prefill)
                expected = tokens(reference, "token ")
                if len(expected) != 32 or tokens(reference, "prompt_token ") != prompt:
                    raise ValueError("reference did not process the complete context")
                label = f"{topic}, {length} tokens"
                row = {"engine": "llama.cpp", "iteration": 1, "output_count": 32,
                       "prompt": label, "prompt_ids": prompt, "tokens": expected}
                write_trace(trace, [row], [0], context)
                observed = invoke(args.serving_trace, args.archive, trace, 1, 0, args.prefill, 1610612736, 0, args.prefill)
                ids = [int(line.split()[2]) for line in observed if line.startswith("token 0 ")]
                length_match = next((i for i, (a, b) in enumerate(zip(expected, ids)) if a != b), min(len(ids), 32))
                print(label, "matching tokens", length_match, flush=True)
                quality.append({"variant": variant, "input_tokens": length, "matching_prefix": length_match,
                                "identical": ids == expected, "tezz_tokens": ids, "reference_tokens": expected})
                if ids == expected:
                    fixtures.append(row)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"quality": quality, "samples": fixtures}, indent=2) + "\n", encoding="utf-8")
    return int(any(not row["identical"] for row in quality))


if __name__ == "__main__":
    raise SystemExit(main())
