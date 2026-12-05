#!/usr/bin/env python3
"""Tokenize two separate sets of short stories with the pinned GGUF tokenizer."""

import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from threading import Timer
import urllib.request

from compare_stories260k import MODEL_SHA256

FIXTURES = {
    MODEL_SHA256: (b"STZ1", 512),
    "61b50d457809a5194818fd22e6724b456cd7bb9a6264c52c8110684c53f3704a": (b"STZ2", 32000),
}

TINYSTORIES_REVISION = "f54c09fd23315a6f9c86f9dc80f725de7d8f9c64"
TINYSTORIES_SEQUENCE = 64
TINYSTORIES_ROWS = 8

TRAINING = (
    "Once upon a time, a little dragon lived in a green forest. The dragon was kind and helped a bird find its way home. They became good friends and played together every day.",
    "One day a little girl met a small dragon. The dragon was lost, so she showed him the path to the forest. They smiled and went home before the sun went down.",
    "There was a little dragon who could not fly. A kind bird helped him learn. The dragon tried every day until he could fly over the trees with his friend.",
    "A little boy went into the forest and saw a dragon by a tree. The dragon was sad. The boy gave him a red apple and they sat together until the dragon felt happy.",
    "One morning a little dragon found a blue ball in the grass. He took the ball to a little girl and asked if it was hers. They played with the ball by the river.",
    "In a green forest there lived a kind dragon and a little bird. They made a home in a big tree. When it rained they stayed inside and told each other stories.",
)

VALIDATION = (
    "Once upon a time a kind dragon found a little girl in the forest. He helped her find the path home. She thanked the dragon and promised to visit him again.",
    "One day a boy gave a little dragon an apple. The dragon was happy and took the boy to see his friend, a bird who lived high up in a tree.",
    "A small bird was lost in a big forest. A little dragon flew over the trees and found the bird. Together they went home and had a good meal.",
    "A little dragon took a red ball out to play. It fell into the river. His friend helped him get it back and they played together until the sun went down.",
)


def encode(reference, model, text, length, vocabulary):
    result = subprocess.run(
        [str(reference), str(model), "1", text],
        capture_output=True, text=True, check=True, timeout=30,
    )
    tokens = [int(line.split()[1]) for line in result.stdout.splitlines()
              if line.startswith("prompt_token ")]
    if len(tokens) < length + 1 or any(token < 0 or token >= vocabulary for token in tokens):
        raise ValueError("the pinned tokenizer returned an invalid training row")
    return tokens[:length + 1]


def tinystories_rows(generator, bundle, split, length, count, seen):
    url = (
        "https://huggingface.co/datasets/roneneldan/TinyStories/resolve/"
        f"{TINYSTORIES_REVISION}/TinyStories-{split}.txt"
    )
    limit = max(65536, count * max(length, 64) * 64)
    request = urllib.request.Request(url, headers={"Range": f"bytes=0-{limit - 1}"})
    pending = b""
    rows = []
    with tempfile.TemporaryDirectory() as workdir:
        source = Path(workdir) / "stories.txt"
        with source.open("w", encoding="utf-8", newline="\n") as stories:
            with urllib.request.urlopen(request, timeout=45) as response:
                remaining = limit
                while remaining:
                    chunk = response.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    parts = (pending + chunk).split(b"<|endoftext|>")
                    pending = parts.pop()
                    for part in parts:
                        story = " ".join(part.decode("utf-8", errors="ignore").split())
                        if len(story) > 400:
                            stories.write(story.replace('"', " ") + "\n")
        with subprocess.Popen([str(generator), "--tokenize-file", str(bundle), str(source)],
                              stdout=subprocess.PIPE, text=True, encoding="ascii") as process:
            timer = Timer(300, process.kill)
            timer.start()
            try:
                lines = iter(process.stdout)
                for line in lines:
                    size = int(line)
                    if size < 0:
                        continue
                    tokens = tuple(int(next(lines)) for _ in range(size))
                    if size > length:
                        row = tokens[:length + 1]
                        if row not in seen:
                            seen.add(row)
                            rows.append(row)
                    if len(rows) == count:
                        return rows
                if process.wait() != 0:
                    raise RuntimeError(f"TinyStories {split} tokenizer did not complete within the fixture budget")
            finally:
                timer.cancel()
                if process.poll() is None:
                    process.terminate()
    raise ValueError(f"TinyStories {split} returned too few complete token rows")


def prepare_tinystories(generator, bundle, length, training_count, validation_count):
    seen = set()
    training = tinystories_rows(generator, bundle, "train", length, training_count, seen)
    validation = tinystories_rows(generator, bundle, "valid", length, validation_count, seen)
    return pack_rows(b"TNL1", len(training), len(validation), length,
                     training + validation)


def pack_rows(magic, training, validation, length, rows):
    return struct.pack("<4sIII", magic, training, validation, length) + b"".join(
        struct.pack(f"<{length + 1}i", *row) for row in rows
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="GGUF model or .tnmodel bundle with --tinystories")
    parser.add_argument("reference", type=Path,
                        help="built llama_stories260k reference or generate runner with --tinystories")
    parser.add_argument("output", type=Path)
    parser.add_argument("--tinystories", action="store_true", help="prepare the pinned TinyStories splits")
    parser.add_argument("--sequence", type=int, help="TinyStories tokens per row, default 64")
    parser.add_argument("--training-rows", type=int, help="TinyStories training rows, default 8")
    parser.add_argument("--validation-rows", type=int, help="TinyStories validation rows, default 8")
    args = parser.parse_args()
    model, tokenizer = args.model.resolve(), args.reference.resolve()
    if args.tinystories:
        length = TINYSTORIES_SEQUENCE if args.sequence is None else args.sequence
        if length < 2 or length > (1 << 20):
            parser.error("the sequence length is outside the Llama fixture range")
        training = TINYSTORIES_ROWS if args.training_rows is None else args.training_rows
        validation = TINYSTORIES_ROWS if args.validation_rows is None else args.validation_rows
        if not 2 <= training <= 2147483647 or not 1 <= validation <= 2147483647:
            parser.error("training requires at least two rows and validation requires at least one row")
        payload = prepare_tinystories(tokenizer, model, length, training, validation)
    else:
        if any(option is not None for option in (args.sequence, args.training_rows, args.validation_rows)):
            parser.error("fixture sizing options require --tinystories")
        digest = hashlib.sha256(model.read_bytes()).hexdigest()
        if digest not in FIXTURES:
            parser.error("the model differs from the pinned stories260K and stories15M GGUF files")
        magic, vocabulary = FIXTURES[digest]
        length = 24
        rows = [encode(tokenizer, model, story, length, vocabulary)
                for story in (*TRAINING, *VALIDATION)]
        payload = pack_rows(magic, len(TRAINING), len(VALIDATION), length, rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(payload)


if __name__ == "__main__":
    main()
