"""PyTorch CPU reference for the seeded TezzNative FP32 decoder."""

import argparse
from time import perf_counter_ns

import torch
from torch.nn import functional as F


class Decoder:
    def __init__(self, dim, vocab, context):
        self.dim = dim
        self.vocab = vocab
        self.heads = 4
        self.context = context
        self.width = dim // self.heads
        seed = 1337

        def weights(rows, cols):
            nonlocal seed
            values = []
            for _ in range(rows * cols):
                seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
                values.append(((seed >> 8) / 16777216 - 0.5) * 0.02)
            return torch.tensor(values, dtype=torch.float32).reshape(rows, cols)

        self.embedding = weights(vocab, dim)
        self.layers = []
        for _ in range(2):
            qkv = weights(dim, 3 * dim)
            projection = weights(dim, dim)
            up = weights(dim, 4 * dim)
            down = weights(4 * dim, dim)
            norm1 = tuple(weights(1, dim)[0] for _ in range(2))
            norm2 = tuple(weights(1, dim)[0] for _ in range(2))
            self.layers.append((qkv, projection, up, down, norm1, norm2))
        self.final_norm = tuple(weights(1, dim)[0] for _ in range(2))
        self.output = weights(dim, vocab)
        self.keys = torch.empty((2, self.heads, context, self.width), dtype=torch.float32)
        self.values = torch.empty_like(self.keys)
        self.position = 0

    def append(self, token):
        if self.position >= self.context or not 0 <= token < self.vocab:
            raise ValueError("decoder token or context limit is invalid")
        x = self.embedding[token]
        stop = self.position + 1
        for layer, (qkv, projection, up, down, norm1, norm2) in enumerate(self.layers):
            normalized = F.layer_norm(x, (self.dim,), *norm1, eps=1e-5)
            q, k, v = (normalized @ qkv).view(3, self.heads, 1, self.width)
            self.keys[layer, :, self.position:stop, :].copy_(k)
            self.values[layer, :, self.position:stop, :].copy_(v)
            attention = F.scaled_dot_product_attention(
                q, self.keys[layer, :, :stop, :], self.values[layer, :, :stop, :]
            )
            x = x + attention.flatten() @ projection
            normalized = F.layer_norm(x, (self.dim,), *norm2, eps=1e-5)
            x = x + (normalized @ up).relu() @ down
        self.position = stop
        self.hidden = x

    def predict(self):
        normalized = F.layer_norm(self.hidden, (self.dim,), *self.final_norm, eps=1e-5)
        logits = normalized @ self.output
        if not torch.isfinite(logits).all():
            raise ValueError("nonfinite decoder logits")
        return logits.argmax().item()


def request(model, prompt, output):
    model.position = 0
    start = perf_counter_ns()
    for position in range(prompt):
        model.append((3 + position * 7) % model.vocab)
    prefilled = perf_counter_ns()
    token = model.predict()
    first = perf_counter_ns()
    token_hash = token + 1
    times = []
    for _ in range(output - 1):
        step = perf_counter_ns()
        model.append(token)
        token = model.predict()
        times.append(perf_counter_ns() - step)
        token_hash = (token_hash * 131 + token + 1) & 0x7FFFFFFF
    print(f"decoder_f32 {prompt} {output} {token_hash}")
    print(f"prefill_ns {prefilled - start}")
    print(f"first_token_ns {first - start}")
    for elapsed in times:
        print(f"decode_ns {elapsed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wide", action="store_true")
    options = parser.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    shape = (128, 256, 128) if options.wide else (24, 64, 32)
    requests = [(32, 96)] if options.wide else [(4, 8), (16, 16)]
    with torch.inference_mode():
        model = Decoder(*shape)
        print(f"pytorch_version {torch.__version__}")
        for prompt, output in requests:
            request(model, prompt, output)


if __name__ == "__main__":
    main()
