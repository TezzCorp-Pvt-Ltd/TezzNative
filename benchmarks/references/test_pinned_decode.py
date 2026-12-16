"""Offline regression checks for the Windows decoder evidence."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import os

import compare_moe

import check_cuda_q8
import verify_pinned_decode as verifier


class PinnedDecodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = json.loads((verifier.HERE / "gguf-pins.json").read_text())
        cls.cuda = json.loads((verifier.HERE / "results/pinned-gguf-x64.json").read_text())

    def test_parity_and_reproducibility_are_separate(self):
        for strict in (False, True):
            command = [sys.executable, verifier.__file__, "--check-records"]
            if strict:
                command.append("--require-parity")
            run = subprocess.run(command, text=True, capture_output=True, timeout=30)
            self.assertEqual(run.returncode, int(strict), run.stderr)
            self.assertEqual(run.stdout.count("agreement: 4/4"), 1)
            self.assertEqual(run.stdout.count("agreement: 3/4"), 2)
            self.assertIn("token 14, TezzNative 304, llama.cpp 3283", run.stdout)
            self.assertIn("token 20, TezzNative 1741, llama.cpp 429", run.stdout)

    def test_reject_inconsistent_records(self):
        dense = "qwen2/results/0/"
        sample = dense + "samples/tezznative/lru/0/"
        mutations = {
            "runtime/tzgpu.dll": "",
            "inputs/binaries/llama-server.exe": "",
            "inputs/archive_sha256": "",
            "inputs/metadata/llama/experts": 0,
            "inputs/tokenizers/qwen2/archive/0/0": -1,
            "limits/cuda --context 9 --cuda-graph 1/stats/graph_steps": 2,
            "limits/cuda --context 8 --cuda-graph 1/ids": [1],
            "limits/cpu --context 8/stats/cache_bytes": 1,
            "limits/auto --cuda-bytes 1/stats/fallback": 0,
            "qwen2/require_cuda_graph": False,
            "llama/expert_cache_bytes": 0,
            "llama/results/0/samples/tezznative/reuse/0/expert_cpu_fallbacks": 1,
            dense + "generated_ids/13": 3283,
            dense + "reference_matching_prefix": 32,
            dense + "reference_generated_ids": [],
            dense + "tezznative/first_token_ns": 1,
            dense + "llama_cpp/decode_tokens_per_second": 1,
            dense + "samples/llama_cpp/0/predicted_n": 31,
            sample + "device": -1,
            sample + "cache_bytes": 0,
            sample + "graph_recoveries": 1,
            sample + "graph_steps": 30,
        }
        for path, value in mutations.items():
            with self.subTest(path=path), redirect_stdout(io.StringIO()):
                report = deepcopy(self.cuda)
                node = report
                keys = [int(k) if k.isdigit() else k for k in path.split("/")]
                for key in keys[:-1]:
                    node = node[key]
                self.assertNotEqual(node[keys[-1]], value)
                node[keys[-1]] = value
                with self.assertRaises(RuntimeError):
                    verifier.validate_report(report, self.pins, record="x64")

    def test_resident_graph_requires_parity_and_replay(self):
        report = json.loads((verifier.HERE / "results/q8-mixed.json").read_text())["x64"]
        with redirect_stdout(io.StringIO()):
            self.assertTrue(verifier.validate_report(report, self.pins))
            for field, value in (("graph_steps", 30), ("graph_recoveries", 1),
                                 ("expert_cache_evictions", 1), ("expert_cpu_fallbacks", 1),
                                 ("expert_cuda_peak_bytes", 1)):
                with self.subTest(field=field):
                    changed = deepcopy(report)
                    changed["llama"]["results"][0]["samples"]["tezznative"]["reuse"][0][field] = value
                    with self.assertRaises(RuntimeError):
                        verifier.validate_report(changed, self.pins)
            for flag in ("cpu_q8_dot", "cuda_integer"):
                changed = deepcopy(report)
                changed[flag] = True
                with self.assertRaises(RuntimeError):
                    verifier.validate_report(changed, self.pins)
            report["qwen2"]["results"][0]["generated_ids"][13] = 304
            with self.assertRaises(RuntimeError):
                verifier.validate_report(report, self.pins)

    def test_q8_presets_reproduce_recorded_precision(self):
        trials = json.loads((verifier.HERE / "results/q8-extended.json").read_text())
        for name, key in (("mixed", "mixed"), ("mixed-mma", "qwen3"), ("wide-mma", "qwen3"),
                          ("integer", "integer"), ("compact", "compact"),
                          ("adaptive-mma", "qwen3"), ("warp-mma", "qwen3")):
            with self.subTest(profile=name), patch.dict(os.environ, {}, clear=True):
                args = SimpleNamespace(cuda_q8_profile=name, device="cuda", archive="test.tnmodel",
                                       weight_int8=False, kv_fp16=False, prefill_rows=None)
                compare_moe.configure_q8(args)
                flags = dict(trials[key]["cuda_flags"], TEZZ_CUDA_Q8_WIDE_FFN="0", TEZZ_CUDA_PROMPT_MMA="0")
                if name == "wide-mma":
                    flags["TEZZ_CUDA_Q8_WIDE_FFN"] = "1"
                if name == "warp-mma":
                    flags.update(TEZZ_CUDA_Q8_WIDE_FFN="warp", TEZZ_CUDA_PROMPT_MMA="1")
                if name == "adaptive-mma":
                    flags.update(TEZZ_CUDA_Q8_INT8="prefill", TEZZ_CUDA_PROMPT_MMA="1")
                self.assertEqual(dict(os.environ), flags)
                self.assertEqual(args.prefill_rows, trials[key]["prefill_rows"])
                self.assertEqual(args.kv_fp16, trials[key]["tezznative_kv"] == "f16")
                args.device = "cpu"
                with self.assertRaises(ValueError):
                    compare_moe.configure_q8(args)

    def test_extended_q8_profiles(self):
        folder = verifier.HERE / "results"
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            staging = Path(temp)
            (staging / "q8-mixed.json").write_bytes((folder / "q8-mixed.json").read_bytes())
            source = folder / "q8-extended.json"
            target = staging / source.name
            target.write_bytes(source.read_bytes())
            check_cuda_q8.check_extended(staging, self.pins)
            for path, value in (
                ("compact/cuda_flags/TEZZ_CUDA_Q8_MMA", "0"),
                ("compact/tezznative_kv", "f32"),
                ("integer/results/3/generated_ids/27", -1),
                ("mixed/results/3/reference_matching_prefix", 32),
                ("qwen3/results/3/samples/tezznative/lru/0/prefill_chunks", 3),
                ("tinyllama/results/0/reference_generated_ids/1", -1),
                ("additional_arm64/results/0/reference_matching_prefix", 32),
                ("additional_arm64_float/weight_int8", True),
                ("compact/results/3/samples/tezznative/lru/0/cache_bytes", 19587072),
            ):
                with self.subTest(path=path):
                    record = json.loads(source.read_bytes())
                    node = record
                    keys = [int(k) if k.isdigit() else k for k in path.split("/")]
                    for key in keys[:-1]:
                        node = node[key]
                    self.assertNotEqual(node[keys[-1]], value)
                    node[keys[-1]] = value
                    target.write_text(json.dumps(record))
                    with self.assertRaises(RuntimeError):
                        check_cuda_q8.check_extended(staging, self.pins)

    def check_evidence(self, name, control, validator, changes):
        folder = verifier.HERE / "results"
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            staging = Path(tmp)
            for dependency in (control,) if isinstance(control, str) else control:
                (staging / dependency).write_bytes((folder / dependency).read_bytes())
            target = staging / name
            source = (folder / name).read_bytes()
            target.write_bytes(source)
            validator(staging, self.pins)
            for path, value in changes:
                with self.subTest(path=path):
                    record = json.loads(source)
                    node = record
                    for part in path.split("/")[:-1]:
                        node = node[int(part) if isinstance(node, list) else part]
                    leaf = path.split("/")[-1]
                    key = int(leaf) if isinstance(node, list) else leaf
                    self.assertNotEqual(node[key], value)
                    node[key] = value
                    target.write_text(json.dumps(record))
                    with self.assertRaises(RuntimeError):
                        validator(staging, self.pins)

    def test_prefill_evidence(self):
        self.check_evidence("q8-prefill.json", "q8-runtime.json", check_cuda_q8.check_prefill, (
            ("arm64/qwen2/cpu_generation_rms_f32", False),
            ("extra/default/qwen/cpu_generation_rms_f32", True),
            ("extra/f32/15/results/1/generated_ids/14", -1),
            ("stories42/results/0/reference_matching_prefix", 16),
            ("paired/tinyllama/results/1/tezznative_alternate/decode_tokens_per_second", 999),
            ("paired/qwen3/results/0/samples/tezznative/control/0/first_token_ns", -1),
        ))

    def test_attention_evidence(self):
        self.check_evidence("q8-attention.json", "q8-prefill.json", check_cuda_q8.check_attention, (
            ("arm64_diagnostics/1/first_difference", 0),
            ("arm64_diagnostics/2/reference_top/0/id", -1),
            ("control_runtime/tzgpu.dll", "unknown"),
            ("paired/compact/results/0/tezznative_alternate/first_token_ns", 0),
            ("paired/qwen3/results/0/samples/tezznative/lru/0/fallback", 1),
            ("paired/tinyllama/results/0/generated_ids/1", -1),
        ))

    def test_execution_evidence(self):
        self.check_evidence("q8-execution.json", ("q8-prefill.json", "q8-attention.json"),
                            check_cuda_q8.check_execution, (
            ("arm64/qwen2/cpu_generation_q8", False),
            ("cpu/15/results/2/generated_ids/3", -1),
            ("cpu/42/results/0/tezznative/decode_tokens_per_second", 0),
            ("holdout/qwen/results/1/reference_generated_ids/2", -1),
            ("tinyllama/cuda_flags/TEZZ_CUDA_Q8_WIDE_FFN", "0"),
            ("tinyllama/results/1/tezznative_alternate/first_token_ns", 0),
            ("qwen3/results/2/reference_matching_prefix", 32),
        ))

    def test_prompt_evidence(self):
        self.check_evidence("q8-prompt.json", "q8-execution.json", check_cuda_q8.check_prompt, (
            ("x64/runtime/tzgpu.dll", "unverified"),
            ("arm_replay/33/31", -1),
            ("additional_arm64/15/results/0/generated_ids/5", -1),
            ("qwen3/cuda_flags/TEZZ_CUDA_Q8_INT8", "0"),
            ("qwen3/results/2/generated_ids/1", 334),
            ("qwen3/results/2/reference_generated_ids/1", 334),
            ("qwen3/results/2/prompt_ids/1", -1),
            ("tinyllama/cuda_flags/TEZZ_CUDA_PROMPT_MMA", "0"),
            ("tinyllama/results/3/samples/tezznative/lru/1/graph_recoveries", 1),
            ("compact/results/4/tezznative/first_token_ns", 0),
        ))

    def test_divergence_replay(self):
        row = {"prompt_ids": [9, 8], "reference_generated_ids": [1, 5],
               "reference_matching_prefix": 2}
        scores = [{"id": 5, "logprob": -1.25}, {"id": 7, "logprob": -1.5}]
        with patch.object(compare_moe, "request") as request:
            self.assertIsNone(compare_moe.diagnose_divergence(42, row))
            request.assert_not_called()
            row["reference_matching_prefix"] = 1
            request.return_value = {"tokens": [1, 5], "completion_probabilities": [{}, {"top_logprobs": scores}]}
            self.assertEqual(compare_moe.diagnose_divergence(42, row),
                             {"first_difference": 2, "reference_top": scores})
            self.assertEqual(request.call_args.args[2]["prompt"], [9, 8])
            self.assertFalse(request.call_args.args[2]["cache_prompt"])
            request.return_value["tokens"] = [1, 7]
            with self.assertRaisesRegex(RuntimeError, "changed the reference"):
                compare_moe.diagnose_divergence(42, row)
            request.return_value["tokens"] = [1, 5]
            scores.reverse()
            with self.assertRaisesRegex(RuntimeError, "ranking disagrees"):
                compare_moe.diagnose_divergence(42, row)

    def test_wrong_profile_and_duplicate_counter(self):
        with self.assertRaisesRegex(RuntimeError, "published profile"):
            verifier.validate_report(self.cuda, self.pins, record="integer")
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            verifier.counters("status 0 status 0")


if __name__ == "__main__":
    unittest.main()
