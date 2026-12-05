"""Extract one pretrained projection for the standalone QLoRA benchmark."""

import argparse
from array import array
import json
from pathlib import Path
import struct
import sys
from urllib.request import Request, urlopen

MODEL = "HuggingFaceTB/SmolLM2-135M"
REVISION = "93efa2f097d58c2a74874c7e644dbc9b0cee75a2"
URL = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/model.safetensors"
KEY = "model.layers.0.mlp.up_proj.weight"
INPUTS, OUTPUTS = 576, 1536


def download_range(first, count):
    last = first + count - 1
    request = Request(
        f"{URL}?download=true&part={first}-{last}",
        headers={"Range": f"bytes={first}-{last}"},
    )
    with urlopen(request, timeout=45) as response:
        content_range = response.headers.get("Content-Range", "")
        if response.status != 206 or not content_range.startswith(f"bytes {first}-{last}/"):
            raise ValueError(f"server did not return bytes {first}–{last}")
        data = response.read(count + 1)
    if len(data) != count:
        raise ValueError("truncated range")
    return data


def projection():
    (header_bytes,) = struct.unpack("<Q", download_range(0, 8))
    if not 1 <= header_bytes <= 1 << 20:
        raise ValueError("invalid Safetensors header size")
    metadata = json.loads(download_range(8, header_bytes))[KEY]
    if metadata["dtype"] != "BF16" or metadata["shape"] != [OUTPUTS, INPUTS]:
        raise ValueError("unexpected projection dtype or shape")
    first, end = metadata["data_offsets"]
    if first < 0 or end - first != INPUTS * OUTPUTS * 2:
        raise ValueError("invalid projection payload")
    native = array("H")
    native.frombytes(download_range(8 + header_bytes + first, end - first))
    if sys.byteorder != "little":
        native.byteswap()
    fp32 = array(
        "I",
        (native[row * INPUTS + col] << 16 for col in range(INPUTS) for row in range(OUTPUTS)),
    )
    if fp32.itemsize != 4:
        raise ValueError("a 32-bit array type is required")
    if sys.byteorder != "little":
        fp32.byteswap()
    return fp32


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="destination for the row-major FP32 projection")
    args = parser.parse_args()
    values = projection()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("wb") as output:
        values.tofile(output)
    print(f"{KEY} from {MODEL}@{REVISION}: {INPUTS} × {OUTPUTS} FP32")
