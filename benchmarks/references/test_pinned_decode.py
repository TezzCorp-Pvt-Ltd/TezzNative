"""Offline regression checks for the Windows decoder evidence."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import subprocess
import sys
import unittest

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

    def test_wrong_profile_and_duplicate_counter(self):
        with self.assertRaisesRegex(RuntimeError, "published profile"):
            verifier.validate_report(self.cuda, self.pins, record="integer")
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            verifier.counters("status 0 status 0")


if __name__ == "__main__":
    unittest.main()
