#!/usr/bin/env python3
"""Compare all FP32 tensors in portable inference checkpoints from model_workloads.tn."""

import argparse
import json
import math
import struct
from pathlib import Path


def read_checkpoint(path):
    contents = path.read_bytes()
    checksum = 14695981039346656037
    for byte in contents[:-8]:
        checksum = ((checksum ^ byte) * 1099511628211) & ((1 << 64) - 1)
    if checksum != struct.unpack_from("<Q", contents, len(contents) - 8)[0]:
        raise ValueError(f"Invalid checkpoint checksum in {path}")

    position = 0

    def read(layout):
        nonlocal position
        values = struct.unpack_from(layout, contents, position)
        position += struct.calcsize(layout)
        return values

    magic, version, signature, precision, _, step = read("<8sQQQQQ")
    if (magic, version, precision, step) != (b"TNNCKPT1", 1, 3, 0):
        raise ValueError(f"Expected a version 1 FP32 inference checkpoint in {path}")
    read("<6Q")
    states, groups, entries, random = read("<4Q")
    position += 8 * (random + groups * 8)
    tensors = {}
    for index in range(states):
        size, = read("<Q")
        name = contents[position:position + size].decode("utf-8")
        position += size
        canonical, _ = read("<2Q")
        if canonical != index:
            raise ValueError(f"Unexpected shared parameter in benchmark checkpoint {path}")
        dtype, rank = read("<2Q")
        if dtype != 3 or not 1 <= rank <= 8 or name in tensors:
            raise ValueError(f"Invalid tensor descriptor in {path}")
        shape = read(f"<{rank}Q")
        values = read(f"<{math.prod(shape)}f")
        if not values or not all(map(math.isfinite, values)):
            raise ValueError(f"Invalid weights in {path}")
        tensors[name] = (shape, values)
    if position + entries * 16 + 8 != len(contents):
        raise ValueError(f"Unexpected checkpoint size in {path}")
    return signature, tensors


def compare(baseline, candidate):
    signature, reference = baseline
    other_signature, other = candidate
    if signature != other_signature or reference.keys() != other.keys():
        raise ValueError("Model layouts differ")
    count = 0
    sum_squared = 0.0
    peak = 0.0
    for name, (shape, values) in reference.items():
        other_shape, other_values = other[name]
        if shape != other_shape:
            raise ValueError(f"Tensor layouts differ for {name}")
        for a, b in zip(values, other_values):
            error = abs(a - b)
            peak = max(peak, error)
            sum_squared += error * error
        count += len(values)
    return {"elements": count, "max_abs_error": peak, "rmse": math.sqrt(sum_squared / count)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-absolute-error", type=float, required=True)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path, nargs="+")
    args = parser.parse_args()
    if not math.isfinite(args.max_absolute_error) or args.max_absolute_error < 0:
        parser.error("the error limit must be finite and nonnegative")
    baseline = read_checkpoint(args.baseline)
    results = {
        str(path): compare(baseline, read_checkpoint(path))
        for path in args.candidate
    }
    print(json.dumps(results, indent=2))
    return int(any(row["max_abs_error"] > args.max_absolute_error for row in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
