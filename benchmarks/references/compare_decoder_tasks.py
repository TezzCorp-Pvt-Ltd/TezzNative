#!/usr/bin/env python3
"""Check fixed-prompt task answers and token equality across decoder backends."""

import argparse
import json
import re
import tempfile
from pathlib import Path

from compare_long_context import invoke, tokenizer, tokens
from compare_stories260k_serving import write_trace


def tasks():
    colors = ("cobalt", "amber", "silver", "violet", "green", "orange", "black")
    for index, column in ((43, "color"), (18, "locker"), (31, "color"), (7, "locker")):
        table = "\n".join(f"parcel {number:03d}, color {colors[number % 7]}, locker {820 + number * 11}"
                          for number in range(1, 49))
        prefix = "Read the parcel inventory and fill in the final answer. Use the exact value from its row.\n"
        prompt = f"{prefix}{table}\n\nQuestion: What is the {column} for parcel {index:03d}?\nAnswer:"
        answer = colors[index % 7] if column == "color" else str(820 + index * 11)
        yield f"parcel-{index:03d}-{column}", prompt, answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--gguf", required=True)
    parser.add_argument("--generator", required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--serving-trace", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence, rows = [], []
    with tempfile.TemporaryDirectory() as working:
        scratch = Path(working)
        text_file = scratch / "task.txt"
        ids_file = scratch / "task.ids"
        trace = scratch / "task.trace"
        for label, prompt, answer in tasks():
            text_file.write_text(prompt, encoding="ascii")
            ids = tokenizer(args.reference, args.gguf, text_file)
            actual_ids = list(map(int, invoke(args.generator, "--tokenize-text", args.archive, text_file)))
            if actual_ids != [len(ids), *ids] or not 256 <= len(ids) <= 1008:
                raise ValueError(f"different prompt tokenization for {label}")
            ids_file.write_text(" ".join(map(str, ids)), encoding="ascii")
            reference = invoke(args.reference, args.gguf, 16, ids_file, "--cuda", "--context", 1024,
                               "--token-file", "--prefill", 128)
            expected = tokens(reference, "token ")
            if len(expected) != 16 or tokens(reference, "prompt_token ") != ids:
                raise ValueError(f"incomplete reference request for {label}")
            generated = "\n".join(invoke(args.generator, args.archive, "cuda", 16, prompt, "--prefill-rows", 128))
            correct = re.search(r"(?<!\w)" + re.escape(answer) + r"(?!\w)", generated, re.IGNORECASE) is not None
            rows.append({"prompt_ids": ids, "tokens": expected})
            evidence.append({"task": label, "input_tokens": len(ids), "answer": answer,
                             "generated_text": generated, "answer_found": correct, "reference_ids": expected})
            print(label, "input", len(ids), "answer", correct, flush=True)
        write_trace(trace, rows, [0] * len(rows), 1024)
        for lane, tuning in (("paged", (0, 128, 1073741824, 1, 128)),
                             ("graph", (0, 128, 1073741824, 1, 0, 1))):
            output = invoke(args.serving_trace, args.archive, trace, 4, *tuning)
            for index, record in enumerate(evidence):
                observed = [int(line.split()[2]) for line in output if line.startswith(f"token {index} ")]
                record[lane] = {"ids": observed, "identical": observed == record["reference_ids"]}
            if lane == "graph" and not any(line.startswith(f"graph {15 * len(rows)} ") for line in output):
                raise ValueError("requested graph replay did not execute for every generated continuation")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return int(any(not row["paged"]["identical"] or not row["graph"]["identical"] for row in evidence))


if __name__ == "__main__":
    raise SystemExit(main())
