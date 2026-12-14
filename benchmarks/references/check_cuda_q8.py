"""Check the published paired CUDA decoder trials without a GPU or model downloads."""

import json

from verify_pinned_decode import HERE, require, validate_graph, validate_medians, validate_report


def check_pair(model, result, prompts, tokens, rounds):
    require(result["model_sha256"] == model and result["device"] == "cuda" and
            result["threads"] == 6 and result["context"] == 1024 and result["runs"] == rounds and
            result["reference_flash_attention"] and result["require_cuda_graph"] and
            result["alternate_profile"] == "control" and result["tezznative_cuda_vram_percent"] == 95 and
            "build 1, commit 4c0ad42)" in result["llama_cpp_version"], "unexpected comparison settings")
    for prompt, row in zip(prompts, result["results"], strict=True):
        require(row["prompt"] == prompt, "prompt mismatch")
        actual, expected = row["generated_ids"], row["reference_generated_ids"]
        require(len(actual) == len(expected) == tokens, "incomplete generation")
        prefix = next((i for i in range(tokens) if actual[i] != expected[i]), tokens)
        require(prefix == row["reference_matching_prefix"], "wrong matching prefix")
        inputs = len(row["prompt_ids"])
        reference = row["samples"]["llama_cpp"]
        require(len(reference) == rounds and all(t["prompt_n"] == inputs and t["predicted_n"] == tokens
                and t["predicted_ms"] > 0 for t in reference), "incomplete llama.cpp measurements")
        for name, summary in (("lru", "tezznative"), ("control", "tezznative_alternate")):
            samples = row["samples"]["tezznative"][name]
            require(len(samples) == rounds, "incomplete TezzNative measurements")
            for sample in samples:
                validate_graph(sample, tokens - 1)
                require(sample["device"] == sample["status"] == sample["fallback"] == 0 and
                        sample["generated"] == tokens and sample["prompt_tokens"] == inputs and
                        sample["context"] == 1024 and 0 < sample["first_token_ns"] < sample["elapsed_ns"],
                        "unexpected execution path")
            validate_medians(row, samples, reference, tokens, summary)
        current, old, llama = (row[key]["decode_tokens_per_second"]
                               for key in ("tezznative", "tezznative_alternate", "llama_cpp"))
        print(f"{inputs} in, {tokens} out. CUDA {current:.1f}, previous {old:.1f}, "
              f"llama.cpp {llama:.1f} tok/s. Matching prefix {prefix}/{tokens}.")


def main():
    pins = json.loads((HERE / "gguf-pins.json").read_text())
    folder = HERE / "results"
    current = json.loads((folder / "cuda-q8-pinned.json").read_text())
    validate_report(current, pins)
    require(current["profile"] == "x64" and not current["cuda_integer"] and
            current["qwen2"]["runs"] == current["llama"]["runs"] == 6, "wrong CUDA profile")
    qwen = pins["models"]["qwen2"]
    prompts = [case["prompt"] for case in qwen["cases"]]
    runtime = pins["published_runtime"]["x64"].copy()
    runtime["tzgpu.dll"] = "d806329c5ef07ee3b30f8c1b1d76d948856958ae99f1eda00c055fc5ab4af176"
    require(current["runtime"] == runtime, "unexpected CUDA runtime")
    integer = json.loads((folder / "cuda-q8-integer.json").read_text())
    validate_report(integer, pins)
    require(integer["cuda_integer"] and integer["runtime"] == runtime, "wrong integer profile")
    dense = json.loads((folder / "cuda-q8-paired.json").read_text())
    for result, model in zip(dense, (qwen["sha256"], "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"),
                             strict=True):
        check_pair(model, result, prompts + [" blue" * 245 + " The capital of France is"], 32, 3)
        require(len(result["results"][2]["prompt_ids"]) == 250, "missing scratch boundary transition")
    longer = json.loads((folder / "cuda-q8-128.json").read_text())
    check_pair(qwen["sha256"], longer, prompts, 128, 5)
    for short, long, right in zip(dense[0]["results"][:2], longer["results"], current["qwen2"]["results"],
                                  strict=True):
        for key in ("prompt_ids", "generated_ids", "reference_generated_ids"):
            require(short[key] == right[key] == long[key][:32], "paired run differs from pinned result")


if __name__ == "__main__":
    main()
