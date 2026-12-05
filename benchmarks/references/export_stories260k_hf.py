#!/usr/bin/env python3
"""Convert the pinned FP32 stories260K GGUF into a tokenizer-free HF fixture."""

import argparse
import hashlib
import json
from pathlib import Path

from gguf import GGUFReader
import torch
from safetensors.torch import save_file

from compare_stories260k import MODEL_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.model.read_bytes()).hexdigest() != MODEL_SHA256:
        parser.error("model SHA-256 differs from the pinned stories260K fixture")
    weights = {
        field.name: torch.from_numpy(field.data.copy())
        for field in GGUFReader(args.model).tensors
    }
    export = {
        "model.embed_tokens.weight": weights["token_embd.weight"],
        "model.norm.weight": weights["output_norm.weight"],
        "lm_head.weight": weights["output.weight"],
    }
    mappings = {
        "attn_q": "self_attn.q_proj", "attn_k": "self_attn.k_proj",
        "attn_v": "self_attn.v_proj", "attn_output": "self_attn.o_proj",
        "attn_norm": "input_layernorm", "ffn_norm": "post_attention_layernorm",
        "ffn_gate": "mlp.gate_proj", "ffn_up": "mlp.up_proj", "ffn_down": "mlp.down_proj",
    }
    for layer in range(5):
        for source, target in mappings.items():
            weight = weights[f"blk.{layer}.{source}.weight"]
            if source in ("attn_q", "attn_k"):
                # GGUF uses adjacent RoPE pairs. Hugging Face rotates two halves.
                weight = weight.reshape(-1, 4, 2, 64).transpose(1, 2).reshape(-1, 64)
            export[f"model.layers.{layer}.{target}.weight"] = weight.contiguous()
    config = {
        "architectures": ["LlamaForCausalLM"], "model_type": "llama",
        "torch_dtype": "float32", "hidden_size": 64, "intermediate_size": 172,
        "num_attention_heads": 8, "num_key_value_heads": 4, "num_hidden_layers": 5,
        "max_position_embeddings": 128, "rms_norm_eps": 1e-5, "rope_theta": 10000.0,
        "hidden_act": "silu", "tie_word_embeddings": False,
        "vocab_size": 512, "bos_token_id": 1, "eos_token_id": 2,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    save_file(export, args.out / "model.safetensors", metadata={"format": "pt", "source_sha256": MODEL_SHA256})


if __name__ == "__main__":
    main()
