"""Check the published paired CPU and CUDA decoder trials without a GPU or model downloads."""

import hashlib
import json
import math

from verify_pinned_decode import HERE, counters, require, validate_graph, validate_medians, validate_report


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


def check_decoder_update(folder, pins, previous):
    update = json.loads((folder / "q8-decoder-update.json").read_text())
    for profile in ("arm64", "x64"):
        report = update["reports"][profile]
        cuda = profile == "x64"
        require(report["profile"] == profile and not report["cuda_integer"], "wrong decoder profile")
        validate_report(report, pins)
        trials = update["trials"][profile]
        require(len(trials) == (3 if cuda else 2), "missing paired comparison")
        if cuda:
            # Compare even the divergent continuations with the archived runs.
            for trial, old in zip(trials[:2], previous, strict=True):
                check_pair(old["model_sha256"], trial, [r["prompt"] for r in old["results"]], 32, 3)
                for row, original in zip(trial["results"], old["results"], strict=True):
                    for key in ("prompt_ids", "generated_ids", "reference_generated_ids"):
                        require(row[key] == original[key], f"changed CUDA sequence: {key}")
        for arch, trial in (("qwen2", trials[0]), ("llama", trials[-1])):
            pinned = report[arch]
            require(pinned["runs"] == 4 and trial["alternate_profile"] == "control", "missing control")
            for key in ("model_sha256", "context", "device", "threads", "expert_cache_bytes",
                        "expert_cache_policy", "moe_source_q8", "reference_flash_attention",
                        "reference_cpu_experts", "require_cuda_graph", "tezznative_cuda_vram_percent",
                        "lookup_tokens", "llama_cpp_version"):
                require(trial[key] == pinned[key], f"paired benchmark mismatch: {key}")
            if cuda and arch == "qwen2":
                continue
            require(trial["runs"] == 4, "wrong trial count")
            policy = trial["expert_cache_policy"] or "lru"
            for row, original in zip(trial["results"], pinned["results"], strict=True):
                for key in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids",
                            "reference_matching_prefix"):
                    require(row[key] == original[key], f"paired token drift: {key}")
                samples = row["samples"]
                ref = samples["llama_cpp"]
                require(len(ref) == 4 and all(t["predicted_n"] == 32 and t["predicted_ms"] > 0
                        and t["prompt_n"] == len(row["prompt_ids"]) for t in ref), "bad reference run")
                for name, summary in ((policy, "tezznative"), ("control", "tezznative_alternate")):
                    native = samples["tezznative"][name]
                    require(len(native) == 4, "missing paired samples")
                    for t in native:
                        require(t["device"] == (0 if cuda else -1) and t["status"] == t["fallback"] == 0
                                and t["generated"] == 32 and t["prompt_tokens"] == len(row["prompt_ids"])
                                and t["context"] == 1024 and 0 < t["first_token_ns"] < t["elapsed_ns"],
                                "invalid paired sample")
                        if cuda:
                            require(t["expert_cpu_fallbacks"] == 0 and t["expert_cache_hits"] > 0 and
                                    0 < t["expert_cuda_peak_bytes"] <= trial["expert_cache_bytes"],
                                    "invalid expert placement")
                    validate_medians(row, native, ref, summary=summary)


def check_mixed(folder, pins, previous):
    """Recompute all rates and compare IDs to the earlier reference independently."""
    update = json.loads((folder / "q8-mixed.json").read_text())
    binaries = {
        "arm64": {
            "generate.exe": "777ba2e2900dfa4a0c29578c6678f44861963249d9eb132c185cb4fa8f59fb0c",
            "tzcpu.dll": "171d58bb58320241c63df938b5d786ae8a0179fb4a0ca665df1b5ac97a40e660",
            "tnrt.dll": "14330d061ee87a2f26e03d556df90fde67aa11bf32c8a5454adbfca06db3dc14",
        },
        "x64": {
            "generate.exe": "483389b8ec477b3e36f73b7a25c07b59952fe13426f629daba3f7fd3e78913bc",
            "tzcpu.dll": "9392549b2219959da339f6b36ab8daf90747882503ac049a23d1d7bd48033271",
            "tzgpu.dll": "25e4afc91dc14199c8a1ef505e6e32d965685e23839a2a0dce356e458a623cca",
            "tnrt.dll": "de4ee963e83852bb12c16a9c6c96afd180848a4836d3a0723cec62a386ff43ba",
        },
    }
    check_pinned_profiles(update, pins, binaries)

    # Prompt and llama.cpp continuation from the first 766-token trial.
    long_pins = ("72a960601e1de7c14087d9307cdef21a70e73d0d0d43df507b2b080fc9dc1918",
                 "b1c9a7877a5bb7d284cd5d9ea1cb0bb32b6d2cd3eb6c985e477a359ed2b936d6")
    for trial, prior, pin in zip(update["dense"], previous, long_pins, strict=True):
        for key in ("model_sha256", "llama_cpp_version", "context", "device", "threads",
                    "tezznative_cuda_vram_percent", "reference_flash_attention", "require_cuda_graph"):
            require(trial[key] == prior[key], f"mixed configuration drift: {key}")
        require(trial["alternate_profile"] is None and trial["runs"] == 4, "expected four samples")
        for i, (row, size) in enumerate(zip(trial["results"], (5, 8, 250, 766), strict=True)):
            if i < 3:
                for key in ("prompt", "prompt_ids", "reference_generated_ids"):
                    require(row[key] == prior["results"][i][key], f"reference changed: {key}")
            else:
                source = json.dumps([row["prompt_ids"], row["reference_generated_ids"]]).encode()
                require(row["prompt"] == " blue" * 761 + " The capital of France is" and
                        hashlib.sha256(source).hexdigest() == pin, "long reference drift")
            actual, expected = row["generated_ids"], row["reference_generated_ids"]
            require(len(row["prompt_ids"]) == size and len(actual) == len(expected) == 32, "bad ID count")
            prefix = next((n for n in range(32) if actual[n] != expected[n]), 32)
            require(row["reference_matching_prefix"] == prefix and (prefix == 32 or
                    (size == 766 and pin == long_pins[0] and prefix == 27 and
                     actual[27:] == [1008, 3108, 315, 279, 829])), "unexpected token drift")
            check_samples(row, size, 256)


def check_pinned_profiles(update, pins, binaries):
    for platform in ("arm64", "x64"):
        report = update[platform]
        require(report["runtime"] == binaries[platform], "wrong decoder binaries")
        require(report["profile"] == platform and report["cpu_q8_dot"] is (platform == "arm64")
                and report["cuda_mixed"] is (platform == "x64") and not report["cuda_integer"]
                and report["qwen2"]["runs"] == report["llama"]["runs"] == 4, "wrong mixed profile")
        require(validate_report(report, pins), "mixed profile pinned drift")

    reference = update["x64"]["llama"]["results"][0]["reference_generated_ids"]
    for run, mode in zip(update["small_cache"], ("auto", "required", "off"), strict=True):
        size = 1 if mode == "required" else 8
        require(run["mode"] == mode and run["code"] == (4 if size == 1 else 0), "wrong cache policy")
        require(run["data"][:size] == list(map(str, reference[:size])), "small cache token drift")
        stats = counters("\n".join(run["data"][size:]))
        require(stats["generated"] == size and stats["status"] == (-5 if size == 1 else 0)
                and stats["expert_cuda_peak_bytes"] == 1880064 and stats["expert_cache_evictions"] > 0
                and stats.get("graph_steps", 0) == 0, "unexpected small cache replay")


def check_samples(row, size, chunk):
    native = row["samples"]["tezznative"]["lru"]
    reference = row["samples"]["llama_cpp"]
    require(len(native) == len(reference) == 4, "missing round")
    for t, ref in zip(native, reference):
        validate_graph(t, 31)
        require(t["status"] == t["device"] == t["fallback"] == 0 and
                t["generated"] == ref["predicted_n"] == 32 and
                t["prompt_tokens"] == ref["prompt_n"] == size and
                t["prefill_chunks"] == (size + chunk - 1) // chunk and
                0 < t["first_token_ns"] < t["elapsed_ns"] and
                0 < t["cuda_tensor_peak"] <= t["cuda_tensor_limit"] and
                ref["loopback_first_token_ns"] > 0 and ref["predicted_ms"] > 0,
                "invalid mixed sample")
    validate_medians(row, native, reference)


def validate_additional_cpu(holdout, prior, integer, prefixes, pin):
    require(holdout["cpu_q8_dot"] is integer and holdout["weight_int8"] is integer,
            "wrong CPU precision")
    for key in ("model_sha256", "llama_cpp_version", "context", "device", "threads", "runs"):
        require(holdout[key] == prior[key], f"ARM64 configuration drift: {key}")
    ids = [[row[k] for k in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids")]
           for row in holdout["results"]]
    require(hashlib.sha256(json.dumps(ids).encode()).hexdigest() == pin, "additional ARM64 sequences changed")
    for row, expected in zip(holdout["results"], prefixes, strict=True):
        prefix = next((i for i in range(32) if row["generated_ids"][i] != row["reference_generated_ids"][i]), 32)
        require(row["reference_matching_prefix"] == prefix == expected, "wrong ARM64 prefix")
        native, refs = row["samples"]["tezznative"]["lru"], row["samples"]["llama_cpp"]
        require(len(native) == len(refs) == prior["runs"], "missing CPU round")
        for sample, ref in zip(native, refs):
            require(sample["device"] == -1 and sample["status"] == sample["fallback"] == 0 and
                    sample["context"] == prior["context"] and sample["prompt_tokens"] == ref["prompt_n"] == len(row["prompt_ids"]) and
                    sample["generated"] == ref["predicted_n"] == 32 and
                    0 < sample["first_token_ns"] < sample["elapsed_ns"] and ref["predicted_ms"] > 0,
                    "unexpected ARM64 execution")
        validate_medians(row, native, refs)


def check_extended(folder, pins):
    update = json.loads((folder / "q8-extended.json").read_text())
    previous = json.loads((folder / "q8-mixed.json").read_text())
    binaries = {
        "arm64": {
            "generate.exe": "0cbe10012e0823a48688a7f76ba698d51895674195f90cf2787f6ed6d43e3aaf",
            "tzcpu.dll": "171d58bb58320241c63df938b5d786ae8a0179fb4a0ca665df1b5ac97a40e660",
            "tnrt.dll": "bf2588bc7279a11bcfbd86c071d58a302ea7d984e0df5fb512aca2565de7e651"
        },
        "x64": {
            "generate.exe": "55b22d0467aaeeeacb07b720e9854b73cabeb7c56fb07ed0f8ec16d6188089a4",
            "tzcpu.dll": "e9284f2f3949b3f92425af79590704e1595f8a957925addc22982a813b63af7d",
            "tzgpu.dll": "b3b1135b08917a4ff280ec65bef16e93e1eeb8579fae3206db1d266e5f319fd1",
            "tnrt.dll": "3cba295d0c7f6a3153b7b33aa4642c9468658f29c0bdb25340b8a9415ac1fc70"
        }
    }
    check_pinned_profiles(update, pins, binaries)
    for key, integer, prefixes, pin in (
        ("additional_arm64", True, (7, 32, 17), "4fba55cffb9baabc7ad715eb9017e365960cd7ee2b0e5d6362fb04315306c16b"),
        ("additional_arm64_float", False, (32, 19, 32), "315440783d000cf50de26432f775748695a2062976f81f2c94d3baf21f7a80d9"),
    ):
        validate_additional_cpu(update[key], update["arm64"]["qwen2"], integer, prefixes, pin)
    # Verify actual storage counters alongside the requested precision.
    for compact, full in zip(update["compact"]["results"], update["integer"]["results"], strict=True):
        for small, large in zip(compact["samples"]["tezznative"]["lru"],
                                full["samples"]["tezznative"]["lru"], strict=True):
            require(0 < small["cache_bytes"] * 2 == large["cache_bytes"], "wrong compact KV allocation")
    profiles = (
        ("mixed", 0, "0", "0", "f32", (32, 32, 32, 27)),
        ("integer", 0, "1", "1", "f32", (13, 32, 10, 32)),
        ("compact", 0, "1", "fp16-scale", "f16", (32, 32, 32, 32)),
        ("qwen3", 1, "0", "1", "f32", (32, 32, 32, 32)),
        ("tinyllama", None, "0", "0", "f32", (32, 32, 32)),
    )
    for name, model, integer, mma, kv, prefixes in profiles:
        trial = update[name]
        prior = previous["dense"][model or 0]
        for key in ("llama_cpp_version", "context", "device", "threads", "tezznative_cuda_vram_percent",
                    "reference_flash_attention", "require_cuda_graph"):
            require(trial[key] == prior[key], f"{name} comparison changed: {key}")
        flags = {"TEZZ_CUDA_FAST_ATTENTION": "1", "TEZZ_CUDA_Q8_FP16": "1",
                 "TEZZ_CUDA_Q8_INT8": integer, "TEZZ_CUDA_Q8_MIXED": "1",
                 "TEZZ_CUDA_Q8_MMA": mma, "NVIDIA_TF32_OVERRIDE": "0"}
        require(trial["cuda_flags"] == flags and trial["tezznative_kv"] == kv and
                trial["reference_kv"] == "f32", "unexpected precision settings")
        require(trial["alternate_profile"] is None and trial["runs"] == 4 and
                trial["prefill_rows"] == (None if model is None else 1024), "unexpected run settings")
        if model is None:
            require(trial["model_sha256"] == "a4c9bb1dbaa372f6381a035fa5c02ef087aaa1ff1f843a56a22328114f03fc59", "wrong TinyLlama checkpoint")
            ref = [[row[k] for k in ("prompt", "prompt_ids", "reference_generated_ids")] for row in trial["results"]]
            require(hashlib.sha256(json.dumps(ref).encode()).hexdigest() ==
                    "9a720a705ec93d7c0bf0c7cdef3846de7f5c12603c3d21afc789a148733f0dc0", "TinyLlama reference changed")
        else:
            require(trial["model_sha256"] == prior["model_sha256"], "wrong Qwen checkpoint")
        for i, (row, expected) in enumerate(zip(trial["results"], prefixes, strict=True)):
            if model is not None:
                for key in ("prompt", "prompt_ids", "reference_generated_ids"):
                    require(row[key] == prior["results"][i][key], f"changed reference: {key}")
            actual, reference = row["generated_ids"], row["reference_generated_ids"]
            require(len(actual) == len(reference) == 32, "incomplete sequence")
            prefix = next((n for n in range(32) if actual[n] != reference[n]), 32)
            require(prefix == row["reference_matching_prefix"] == expected, f"{name} output drift")
            check_samples(row, len(row["prompt_ids"]), trial["prefill_rows"] or 256)


def check_runtime(folder, pins):
    previous = json.loads((folder / "q8-extended.json").read_text())
    trial = json.loads((folder / "q8-runtime.json").read_text())
    binaries = {
        "arm64": {
            "generate.exe": "e02b54269c7ddc6121ee9068c7cd902a9c38f13c50a7840c44c1eec32309aee4",
            "tzcpu.dll": "fe7e3edcf717bd8304c4f14c5c25902031afaae6045936b4adb3f41ec08d6a4c",
            "tnrt.dll": "de8448579fc36083aee0438c88844edcc6c48d8ad8935dcdf8d741005395da59"
        },
        "x64": {
            "generate.exe": "f7cee2c464ecf1dcee5e7a3d46c89c46fa75c4ce08446472b90a2fd1c618d2e5",
            "tzcpu.dll": "4723710097dd1f076f3490abb2abcaf96652aa038b310b1990b78bd5f8040565",
            "tzgpu.dll": "6ec225fb0ffeb75f2d27b46b233bf38d3535a314d26f3be51c668061e8bfddae",
            "tnrt.dll": "df27b37083c385bf2c4eb1168fc714c2b5a8946690545bbcad34add9d9409f40"
        }
    }
    check_pinned_profiles(trial, pins, binaries)
    validate_additional_cpu(trial["additional_arm64"], trial["arm64"]["qwen2"], True, (7, 32, 17),
                            "4fba55cffb9baabc7ad715eb9017e365960cd7ee2b0e5d6362fb04315306c16b")
    for key, model, prefixes, pin in (
        ("stories15", "60e7f3915c882b2cb0f61ad45b54ee6feeb384c6cd27b6487111f26160e4fc57",
         (13, 17, 32), "9d0c051e7b4494bc3af10234c087c3524753259f44b042c40f4dc01f16152b03"),
        ("stories42", "daf5ec2c43a73d6c2bfe1cdae2ce56d016515259cfe9ee14aba276ea254a4c2b",
         (16, 26, 32), "4dd26917f4f350070c4a4afc950fb6a98b6fc5af9cf518a85af5eaa5aa25fc00"),
    ):
        settings = dict(trial["arm64"]["qwen2"], context=128, model_sha256=model)
        validate_additional_cpu(trial[key], settings, True, prefixes, pin)

    check_runtime_cases(trial, previous, ("compact", "qwen3"), (26, 20, 16))


def check_gpu_continuations(trial, previous):
    for name in ("compact", "qwen3", "tinyllama", "integer", "mixed"):
        current, prior = trial[name], previous[name]
        require(not current["weight_int8"] and not current["cpu_q8_dot"], "wrong GPU weight profile")
        for key in ("llama_cpp_version", "model_sha256", "context", "device", "threads", "runs",
                    "tezznative_cuda_vram_percent", "require_cuda_graph", "reference_flash_attention",
                    "tezznative_kv", "reference_kv", "cuda_flags", "prefill_rows",
                    "alternate_profile", "lookup_tokens"):
            require(current[key] == prior[key], f"{name} changed settings: {key}")
        for row, expected in zip(current["results"], prior["results"], strict=True):
            for key in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids",
                        "reference_matching_prefix"):
                require(row[key] == expected[key], f"{name} changed sequence: {key}")
            check_samples(row, len(row["prompt_ids"]), current["prefill_rows"] or 256)


def check_control_samples(row, count, pair):
    check_samples(row, count, pair['prefill_rows'] or 256)
    control = row["samples"]["tezznative"]["control"]
    require(len(control) == 4, "missing paired control")
    for sample in control:
        validate_graph(sample, 31)
        require(sample["device"] == sample["status"] == sample["fallback"] == 0 and
                sample["context"] == 1024 and sample["prompt_tokens"] == count and
                sample["prefill_chunks"] == 1 and sample["generated"] == 32 and
                0 < sample["first_token_ns"] < sample["elapsed_ns"] and
                0 < sample["cuda_tensor_peak"] <= sample["cuda_tensor_limit"], "bad control")
    validate_medians(row, control, row["samples"]["llama_cpp"], summary="tezznative_alternate")


def check_runtime_cases(trial, previous, paired_gpu, totals):
    check_gpu_continuations(trial, previous)
    for name, primary, index in (("sky", trial["arm64"]["qwen2"], 1), ("dragon", trial["stories42"], 2)):
        pair = trial["paired"][name]
        require(pair["alternate_profile"] == "control", "missing CPU control")
        for key in ("model_sha256", "llama_cpp_version", "context", "device", "threads", "runs",
                    "weight_int8", "cpu_q8_dot", "reference_kv", "tezznative_kv"):
            require(pair[key] == primary[key], f"unexpected CPU pair setting: {key}")
        row, = pair["results"]
        for key in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids",
                    "reference_matching_prefix"):
            require(row[key] == primary["results"][index][key], f"paired CPU sequence drift: {key}")
        refs = row["samples"]["llama_cpp"]
        require(len(refs) == 4 and all(s["predicted_n"] == 32 and s["prompt_n"] == len(row["prompt_ids"])
                and s["predicted_ms"] > 0 for s in refs), "missing CPU reference timing")
        for key, summary in (("lru", "tezznative"), ("control", "tezznative_alternate")):
            samples = row["samples"]["tezznative"][key]
            require(len(samples) == 4 and all(s["status"] == s["fallback"] == 0 and s["device"] == -1
                    and s["generated"] == 32 and s["context"] == primary["context"]
                    and s["prompt_tokens"] == len(row["prompt_ids"])
                    and 0 < s["first_token_ns"] < s["elapsed_ns"] < s["wall_ns"] for s in samples),
                    "unexpected CPU timing")
            validate_medians(row, samples, refs, summary=summary)

    for name in paired_gpu:
        pair = trial["paired"][name]
        require(pair["alternate_profile"] == "control", "missing control decoder")
        for key in ("model_sha256", "cuda_flags", "tezznative_kv", "reference_kv", "runs",
                    "prefill_rows", "llama_cpp_version", "device", "context", "threads",
                    "tezznative_cuda_vram_percent", "require_cuda_graph", "reference_flash_attention"):
            require(pair[key] == trial[name][key], f"paired settings drift: {key}")
        expected = trial[name]["results"]
        if name != "tinyllama":
            expected = expected[-1:]
        for row, baseline in zip(pair["results"], expected, strict=True):
            count = len(baseline["prompt_ids"])
            for key in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids",
                        "reference_matching_prefix"):
                require(row[key] == baseline[key], f"paired sequence drift: {key}")
            check_control_samples(row, count, pair)

    rows = [row for group in (trial["arm64"]["qwen2"], trial["arm64"]["llama"], trial["x64"]["llama"],
                              trial["additional_arm64"], trial["stories15"], trial["stories42"],
                              trial["compact"], trial["qwen3"], trial["tinyllama"]) for row in group["results"]]
    matches = [row for row in rows if row["generated_ids"] == row["reference_generated_ids"]]
    wins = sum(row["tezznative"]["decode_tokens_per_second"] > row["llama_cpp"]["decode_tokens_per_second"]
               for row in matches)
    require((len(rows), len(matches), wins) == totals, "published Q8 summary mismatch")
    print(f"Q8 verified. {len(matches)}/{len(rows)} exact matches, {wins} faster matched decodes.")


def check_prefill(folder, pins):
    previous = json.loads((folder / "q8-runtime.json").read_text())
    trial = json.loads((folder / "q8-prefill.json").read_text())
    binaries = {
        "arm64": {
            "generate.exe": "ed3a4692309f043168de523ce2ca063dba88cf6a51eaeb53b2a7d7a531924436",
            "tzcpu.dll": "fe7e3edcf717bd8304c4f14c5c25902031afaae6045936b4adb3f41ec08d6a4c",
            "tnrt.dll": "caaf00cf04519d1f8c7c188cb37337503e88479fafd1fc697b05e555c2d15fc8"
        },
        "x64": {
            "generate.exe": "78314613cf06489c6b5a458ba3ae1f6a639e14ba8ae532bb28e6cc9377ac407b",
            "tzcpu.dll": "d7a3e43828196e249354b898b7ba427f7902984299919ef09063a311c4c8fb71",
            "tzgpu.dll": "acece902b148480e235d6f621fa0f3708a2a271a0d8ecf46945a63e4aceb7ad8",
            "tnrt.dll": "e14db1ad977746a26fe9118262afd51d288453bc08c07e5add48b49471b17a6e"
        }
    }
    check_pinned_profiles(trial, pins, binaries)
    require(trial["arm64"]["cpu_generation_rms_f32"] is True, "missing RMS profile")
    for name in ("sky", "dragon"):
        require(trial["paired"][name]["cpu_generation_rms_f32"] is True, "wrong paired RMS profile")
    check_runtime_cases(trial, previous, ("compact", "qwen3", "tinyllama"), (26, 22, 19))
    sequences = (
        ('additional_arm64', (7, 32, 5), "1f88d0f1e021291b215a9275027099489442ec58a50e26366155de0e1af436b6"),
        ('stories15', (13, 17, 32), "9d0c051e7b4494bc3af10234c087c3524753259f44b042c40f4dc01f16152b03"),
        ('stories42', (32, 32, 32), "d59d6f086a81f396e5dae33b94238c47e1bee9cd6ce38f50f848253913dc0aad"),
        ('default/15', (15, 32, 11), "47315200182af43cbee03c17daa9df664acea70f1e2ab8d674d90a86151b8ef6"),
        ('default/42', (32, 32, 30), "13d3e409543044f3c7c4f5988ba098b28c6c27d4b6ec681d8d558dbd3a6c1902"),
        ('default/qwen', (31, 11, 23), "45e04846759e3bf499b41ad3a63277e04db1301ed5ad4d6e5561ba5de5ca79a5"),
        ('f32/15', (15, 14, 11), "b6de4372be4580300e98cc009fad5e128d1c4dfbcb23ef295580b997edbf8f49"),
        ('f32/42', (32, 32, 30), "13d3e409543044f3c7c4f5988ba098b28c6c27d4b6ec681d8d558dbd3a6c1902"),
        ('f32/qwen', (12, 32, 23), "6f26175c9f11a15e65a712b01785c576e1e5f62606bc69915bc081b9d4744b35"),
    )
    for name, prefixes, digest in sequences:
        profile, _, model = name.partition("/")
        if model:
            case = trial["extra"][profile][model]
            parent = trial["arm64"]["qwen2"] if model == "qwen" else trial["stories" + model]
            settings = dict(parent, context=128)
            for row, other in zip(case["results"], trial["extra"]["default"][model]["results"], strict=True):
                for key in ("prompt", "prompt_ids", "reference_generated_ids"):
                    require(row[key] == other[key], "unmatched ARM64 holdout")
        else:
            case = trial[name]
            settings = previous[name]
        require(case["cpu_generation_rms_f32"] is (profile != "default"), "wrong RMS setting")
        validate_additional_cpu(case, settings, True, prefixes, digest)

    for profile in ("default", "f32"):
        rows = [row for model in ("15", "42", "qwen") for row in trial["extra"][profile][model]["results"]]
        exact = [row for row in rows if row["generated_ids"] == row["reference_generated_ids"]]
        require(len(rows) == 9 and len(exact) == 3, "wrong extra prompt agreement")
        if profile == "f32":
            require(sum(row["tezznative"]["decode_tokens_per_second"] > row["llama_cpp"]["decode_tokens_per_second"]
                        for row in exact) == 2, "wrong extra prompt win count")


def check_rankings(trial, previous):
    expected = {}
    for model, extra in (("stories15", "15"), ("stories42", "42"), ("additional_arm64", "qwen")):
        for group in (previous[model], previous["extra"]["f32"][extra]):
            for row in group["results"]:
                if row["reference_matching_prefix"] < 32:
                    expected[model, row["prompt"]] = row
    ranks = []
    for diagnostic in trial["arm64_diagnostics"]:
        key = diagnostic["model"], diagnostic["prompt"]
        require(key in expected, "unknown or duplicated ARM64 replay")
        row = expected.pop(key)
        i = row["reference_matching_prefix"]
        top = diagnostic["reference_top"]
        require(diagnostic["first_difference"] == i + 1 and len(top) == 8, "wrong replay position")
        ids = [item["id"] for item in top]
        scores = [item["logprob"] for item in top]
        require(len(set(ids)) == 8 and ids[0] == row["reference_generated_ids"][i] and
                all(type(t) is int and t >= 0 for t in ids) and
                all(math.isfinite(x) and x <= 0 for x in scores) and scores == sorted(scores, reverse=True),
                "invalid reference ranking")
        token = row["generated_ids"][i]
        require(token in ids, "missing first divergent token")
        ranks.append(ids.index(token) + 1)
    require(hashlib.sha256(json.dumps(trial["arm64_diagnostics"]).encode()).hexdigest() ==
            "5a1cbdf4f594a123e154ea2ed92597d5a8db629e12270819f64a8ee945022727", "replay logprob drift")
    require(not expected and sorted(ranks) == [2] * 9 + [3], "wrong ARM64 divergence ranks")


def check_attention(folder, pins):
    previous = json.loads((folder / "q8-prefill.json").read_text())
    trial = json.loads((folder / "q8-attention.json").read_text())
    check_rankings(trial, previous)
    require(trial["control_runtime"] == previous["x64"]["runtime"], "wrong CUDA control")
    binaries = {"arm64": previous["arm64"]["runtime"], "x64": {
            "generate.exe": "78314613cf06489c6b5a458ba3ae1f6a639e14ba8ae532bb28e6cc9377ac407b",
            "tzcpu.dll": "9323ef281cc6ebdbe55bb34cca7846f8a752857448e1c16a09fda8a0d53d0261",
            "tzgpu.dll": "9595828d4e198ec16a451938dc1b5d2c6cd57e932c3a5f46babc3a3e5f0af436",
            "tnrt.dll": "e04ee2ee23bdbbc42ffc04c36fdb910161116db1c9a882bb80e77bed7109f419"
        }}
    check_pinned_profiles(dict(trial, arm64=previous["arm64"]), pins, binaries)
    check_gpu_continuations(trial, previous)
    paired = trial["paired"]
    for name, size, pin in (
        ("compact", 2, "014f5df3321e8054fa7c1c202872db09427a35a5983faae789e7df8cc05f504e"),
        ("qwen3", 2, "d538af6a18e4bd48e5c164403d3c4af5eaffe0a53129111759713cedfd43b9ed"),
        ("tinyllama", 4, "185d2192d28203f508783363df61b45e5f51a48ccd6f5579ee4253ac0c9b6f02"),
    ):
        pair = paired[name]
        require(pair["alternate_profile"] == "control" and pair["prefill_rows"] == 1024,
                "missing paired decoder")
        for key in ("model_sha256", "cuda_flags", "tezznative_kv", "reference_kv", "runs", "device",
                    "llama_cpp_version", "context", "threads", "tezznative_cuda_vram_percent",
                    "require_cuda_graph", "reference_flash_attention"):
            require(pair[key] == trial[name][key], f"changed paired settings: {key}")
        ids = [[row[k] for k in ("prompt", "prompt_ids", "generated_ids", "reference_generated_ids")]
               for row in pair["results"]]
        require(len(ids) == size and hashlib.sha256(json.dumps(ids).encode()).hexdigest() == pin,
                "changed paired token sequence")
        for row in pair["results"]:
            left, right = row["generated_ids"], row["reference_generated_ids"]
            require(len(left) == len(right) == 32 and row["reference_matching_prefix"] ==
                    next((i for i in range(32) if left[i] != right[i]), 32), "wrong matching prefix")
            check_control_samples(row, len(row["prompt_ids"]), pair)
    observatory = paired["qwen3"]["results"][1]
    replay = observatory["diagnostic"]
    top = replay["reference_top"]
    require(replay["first_difference"] == observatory["reference_matching_prefix"] + 1 == 2 and
            len(top) == 8 and top[0]["id"] == observatory["reference_generated_ids"][1] and
            top[1]["id"] == observatory["generated_ids"][1] and
            round(top[0]["logprob"] - top[1]["logprob"], 5) == 0.05846,
            "Qwen3 observatory replay changed")
    arm = (previous["arm64"]["qwen2"], previous["arm64"]["llama"], previous["additional_arm64"],
           previous["stories15"], previous["stories42"], *previous["extra"]["f32"].values())
    cuda = (trial["x64"]["llama"], trial["compact"], trial["qwen3"], trial["tinyllama"])
    cases = [(group, row) for group in (*arm, *cuda) for row in group["results"]]
    cases.extend((paired[name], paired[name]["results"][-1]) for name in ("compact", "qwen3", "tinyllama"))
    keys = {(group["device"], group["model_sha256"], row["prompt"]) for group, row in cases}
    matched = [row for _, row in cases if row["generated_ids"] == row["reference_generated_ids"]]
    faster = sum(row["tezznative"]["decode_tokens_per_second"] > row["llama_cpp"]["decode_tokens_per_second"]
                 for row in matched)
    require(len(keys) == len(cases) == 38 and len(matched) == 27 and faster == 22,
            "expanded comparison totals changed")
    print("Verified grouped CUDA prefill and replay rankings. 27/38 exact, 22/27 faster.")


def check_execution(folder, pins):
    trial = json.loads((folder / "q8-execution.json").read_text())
    old_cpu = json.loads((folder / "q8-prefill.json").read_text())
    old_gpu = json.loads((folder / "q8-attention.json").read_text())
    binaries = {
        "arm64": {
            "generate.exe": "6f5c77d1ef09fe01d6aa47d3033f577b790a1747c00d3ae8f48db2bd15bf711b",
            "tzcpu.dll": "fe7e3edcf717bd8304c4f14c5c25902031afaae6045936b4adb3f41ec08d6a4c",
            "tnrt.dll": "46c3f99b97cf8d715054db237a1c0c9c0fa4a4d1060921a4501bab6e91f79fb1"
        },
        "x64": {
            "generate.exe": "c32d5b061bbecc7c49344772731a71b90531535c1138caffb8e43269a57d4cf6",
            "tzcpu.dll": "e738946623fa7955bdfad91ac1ab689d1e03e845e854c1299be23fc4d6cc1d61",
            "tzgpu.dll": "32532f6123e143ef2722573ff1cf82501e595f329851ad151061af69ddecd0df",
            "tnrt.dll": "73cffb46af7be7d5637299ec5a5bcc1a391a9c0c831e09354144bef78fa64adf"
        }
    }
    check_pinned_profiles(trial, pins, binaries)
    require(trial["arm64"]["cpu_generation_q8"] is True and
            trial["control_runtime"] == old_gpu["x64"]["runtime"], "wrong generation runtime")
    seen = set()
    matched = faster = 0

    def count(group, row):
        nonlocal matched, faster
        key = group["device"], group["model_sha256"], row["prompt"]
        require(key not in seen, "duplicate decoder case")
        seen.add(key)
        ids, reference = row["generated_ids"], row["reference_generated_ids"]
        require(len(ids) == len(reference) == 32, "missing output IDs")
        prefix = next((i for i in range(32) if ids[i] != reference[i]), 32)
        require(row["reference_matching_prefix"] == prefix, "incorrect matching prefix")
        if prefix == 32:
            matched += 1
            faster += row["tezznative"]["decode_tokens_per_second"] > row["llama_cpp"]["decode_tokens_per_second"]

    for group in (trial["arm64"]["qwen2"], trial["arm64"]["llama"], trial["x64"]["llama"]):
        for row in group["results"]:
            count(group, row)
    for name in ("additional_arm64", "stories15", "stories42", "15", "42", "qwen"):
        baseline = old_cpu[name] if name in old_cpu else old_cpu["extra"]["f32"][name]
        group = trial["cpu"][name]
        require(group["cpu_generation_q8"] is True and group["cpu_generation_rms_f32"] is True,
                "missing CPU arithmetic profile")
        expected = [[row["prompt"], row["prompt_ids"]] + [row["reference_generated_ids"]] * 2
                    for row in baseline["results"]]
        validate_additional_cpu(group, baseline, True, (32,) * len(expected),
                                hashlib.sha256(json.dumps(expected).encode()).hexdigest())
        for row in group["results"]:
            count(group, row)

    for name in ("compact", "qwen3", "tinyllama"):
        baseline = old_gpu[name]
        group = trial[name]
        tiny = name == "tinyllama"
        expected = baseline["results"] + [old_gpu["paired"][name]["results"][-1]]
        expected_flags = dict(baseline["cuda_flags"], TEZZ_CUDA_Q8_WIDE_FFN="1" if tiny else None)
        if tiny:
            expected_flags["TEZZ_CUDA_Q8_MMA"] = "1"
        require(group["cuda_flags"] == expected_flags and group["prefill_rows"] == 1024 and
                group["alternate_profile"] == ("control" if tiny else None), "wrong CUDA profile")
        for key in ("model_sha256", "device", "llama_cpp_version", "threads", "context", "runs",
                    "tezznative_cuda_vram_percent", "require_cuda_graph", "reference_flash_attention",
                    "weight_int8", "tezznative_kv", "reference_kv"):
            require(group[key] == baseline[key], f"changed CUDA setting: {key}")
        by_prompt = {row["prompt"]: row for row in expected}
        for row in group["results"]:
            require(row["prompt"] in by_prompt, "unexpected CUDA prompt")
            other = by_prompt.pop(row["prompt"])
            for key in ("prompt_ids", "reference_generated_ids", "generated_ids", "diagnostic"):
                require(row.get(key) == other.get(key), f"changed CUDA continuation: {key}")
            if tiny:
                check_control_samples(row, len(row["prompt_ids"]), group)
            else:
                check_samples(row, len(row["prompt_ids"]), 1024)
            count(group, row)
        require(not by_prompt, "missing CUDA case")

    require((len(seen), matched, faster) == (38, 37, 33), "wrong decoder totals")
    print(f"Q8 generation verified. {matched}/38 exact, {faster}/{matched} faster.")
    holdout_pins = {
        "15": "1c6d51ffae44a8f642c77c50a44d096e66625f2bf3589cb1cb284cf3142d736e",
        "42": "cbeba887059a8f88c976eaaada2fd221dc6f418d1e0256234b71af7edf489573",
        "qwen": "ad5929aa06a78ed4e644b5ea1e2885fd25aec1c4c5f03df87874bf7886feed0d"
    }
    for name, pin in holdout_pins.items():
        extra = trial["holdout"][name]
        baseline = dict(old_cpu["extra"]["f32"][name], runs=2)
        require(extra["cpu_generation_q8"] is True, "missing ARM64 holdout profile")
        validate_additional_cpu(extra, baseline, True, (32,) * 4, pin)


def check_prompt(folder, pins):
    """Check the CUDA rerun against the same prompts and reference continuations."""
    previous = json.loads((folder / "q8-execution.json").read_text())
    trial = json.loads((folder / "q8-prompt.json").read_text())
    runtime = {
        "generate.exe": "c32d5b061bbecc7c49344772731a71b90531535c1138caffb8e43269a57d4cf6",
        "tzcpu.dll": "0ad06cc3dae1e704d1c5d7e55d67b92f9eba9f0b469284ac4ffa8c3106145c53",
        "tzgpu.dll": "07673e0acfd21275eb4ba501b2864652845ec2df65677001b47f9882c46c50b2",
        "tnrt.dll": "b1eb4b0c7eabc03ea81367205623e0dee5f48a3b97ec11ace4eb20e96817e7cf"
    }
    check_pinned_profiles(dict(trial, arm64=previous["arm64"]), pins,
                          {"arm64": previous["arm64"]["runtime"], "x64": runtime})
    cpu = [previous["arm64"]["qwen2"], previous["arm64"]["llama"]]
    cpu.extend(previous["cpu"][name] for name in ("additional_arm64", "stories15", "stories42", "15", "42", "qwen"))
    cpu.extend(previous["holdout"][name] for name in ("15", "42", "qwen"))
    expected = [row["reference_generated_ids"] for group in cpu for row in group["results"]]
    require(len(expected) == 34 and trial["arm_replay"] == expected, "ARM64 replay changed")
    extra = {
        "15": ((32, 32, 32), "10eb285c76eded4bdbaebbc046d81bc21ee9b1759b48d9c5a30bc9743283336c"),
        "42": ((32, 32, 32), "19fbb37dccd030cebef1687463a854576089f236fbb95daeed609cab37dbb131"),
        "qwen": ((32, 32, 2), "2dad9566aacbd33e9496a95df3db639447b59cf09b6701883541a7855c5e4ce6"),
    }
    for name, (prefixes, pin) in extra.items():
        group = trial["additional_arm64"][name]
        require(group["cpu_generation_q8"] and group["cpu_generation_rms_f32"], "wrong CPU generation mode")
        validate_additional_cpu(group, dict(previous["holdout"][name], runs=4), True, prefixes, pin)
    singles = trial["arm_single_row_qwen"]
    qwen = [previous["arm64"]["qwen2"], previous["cpu"]["additional_arm64"], previous["cpu"]["qwen"],
            previous["holdout"]["qwen"], trial["additional_arm64"]["qwen"]]
    controls = [row["reference_generated_ids"] for group in qwen for row in group["results"]]
    require(hashlib.sha256(json.dumps(singles).encode()).hexdigest() ==
            "6c5bf5d4e1df0e3693fa74a72ba81967c37bba124e6c5b58c96ce1553605db77" and
            sum(a == b for a, b in zip(singles, controls, strict=True)) == 9 and singles[-1] == controls[-1],
            "single-row trial drift")
    groups = [trial["x64"]["llama"]]
    for name, integer, ffn, attention in (("compact", "1", "0", "0"),
                                          ("qwen3", "prefill", "0", "1"),
                                          ("tinyllama", "0", "warp", "1")):
        baseline, group = previous[name], trial[name]
        flags = dict(baseline["cuda_flags"], TEZZ_CUDA_Q8_INT8=integer,
                     TEZZ_CUDA_Q8_WIDE_FFN=ffn, TEZZ_CUDA_PROMPT_MMA=attention)
        require(group["cuda_flags"] == flags and group["alternate_profile"] is None,
                "wrong prompt arithmetic profile")
        for key in ("model_sha256", "device", "llama_cpp_version", "threads", "context", "runs",
                    "tezznative_cuda_vram_percent", "require_cuda_graph", "reference_flash_attention",
                    "weight_int8", "tezznative_kv", "reference_kv", "prefill_rows"):
            require(group[key] == baseline[key], f"changed CUDA setting: {key}")
        require(len(group["results"]) == len(baseline["results"]), "missing CUDA rerun")
        for row, control in zip(group["results"], baseline["results"]):
            for key in ("prompt", "prompt_ids", "reference_generated_ids"):
                require(row[key] == control[key], f"changed reference input or output: {key}")
            check_samples(row, len(row["prompt_ids"]), group["prefill_rows"])
        groups.append(group)
    rows = [row for group in groups for row in group["results"]]
    require(len(rows) == 16 and all(len(row["generated_ids"]) == row["reference_matching_prefix"] == 32
                                   and row["generated_ids"] == row["reference_generated_ids"]
                                   for row in rows), "CUDA prompt token drift")
    wins = sum(row["tezznative"]["decode_tokens_per_second"] > row["llama_cpp"]["decode_tokens_per_second"]
               for row in rows)
    first = sum(row["tezznative"]["first_token_ns"] < row["llama_cpp"]["loopback_first_token_ns"]
                for row in rows)
    require((wins, first) == (12, 0), "incorrect CUDA comparison")
    print(f"Verified CUDA prompts. 16/16 exact, {wins}/16 faster decode, {first}/16 faster first token.")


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
    check_decoder_update(folder, pins, dense)
    check_mixed(folder, pins, dense)
    check_extended(folder, pins)
    check_runtime(folder, pins)
    check_prefill(folder, pins)
    check_attention(folder, pins)
    check_execution(folder, pins)
    check_prompt(folder, pins)
    longer = json.loads((folder / "cuda-q8-128.json").read_text())
    check_pair(qwen["sha256"], longer, prompts, 128, 5)
    for short, long, right in zip(dense[0]["results"][:2], longer["results"], current["qwen2"]["results"],
                                  strict=True):
        for key in ("prompt_ids", "generated_ids", "reference_generated_ids"):
            require(short[key] == right[key] == long[key][:32], "paired run differs from pinned result")


if __name__ == "__main__":
    main()
