#!/usr/bin/env python3
"""Verify and unpack the original Fashion-MNIST IDX files for model_workloads.tn."""

import argparse
import gzip
import hashlib
import shutil
import urllib.request
from pathlib import Path


BASE = "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion"
FILES = {
    "train-images-idx3-ubyte": "8d4fb7e6c68d591d4c3dfef9ec88bf0d",
    "train-labels-idx1-ubyte": "25c81989df183df01b3e8a0aad5dffbe",
    "t10k-images-idx3-ubyte": "bef4ecab320f06d8554ea6380940ec79",
    "t10k-labels-idx1-ubyte": "bb300cfdad3c16e7a12a480ee83cd310",
}


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, checksum in FILES.items():
        compressed = directory / f"{name}.gz"
        if not compressed.exists():
            with urllib.request.urlopen(f"{BASE}/{name}.gz", timeout=60) as response:
                temporary = compressed.with_suffix(".part")
                with temporary.open("wb") as destination:
                    shutil.copyfileobj(response, destination)
                temporary.replace(compressed)
        with compressed.open("rb") as source:
            actual = hashlib.file_digest(source, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
        if actual != checksum:
            raise ValueError(f"Publisher checksum mismatch in {compressed}")
        temporary = directory / f"{name}.part"
        with gzip.open(compressed, "rb") as source, temporary.open("wb") as destination:
            shutil.copyfileobj(source, destination)
        temporary.replace(directory / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    prepare(parser.parse_args().directory)
