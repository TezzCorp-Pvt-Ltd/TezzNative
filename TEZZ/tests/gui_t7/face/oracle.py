"""Check the portable ink sums and every packed glyph against Pillow/FreeType."""
from pathlib import Path
import argparse
import re

from PIL import ImageFont

from generate import CODES, OUTPUT, SIZES, SOURCES


def compare(data, source, size):
    font = ImageFont.truetype(str(source), size, layout_engine=ImageFont.Layout.BASIC)
    baseline = (size-font.getbbox("H", anchor="ls")[1]+1)//2

    def number(i, n=1):
        return sum((ord(data[i+k])-37)*55**k for k in range(n))

    assert (number(0), number(1)) == (size, baseline)
    canvas = 96
    origin = 16
    for i, code in enumerate(CODES):
        # Construct the reference image directly from the untrimmed mask.
        mask, (x, y) = font.getmask2(chr(code), mode="L", anchor="ls")
        ref = bytearray(canvas**2)
        for row in range(mask.size[1]):
            p = (row+y+baseline+origin)*canvas+x+origin
            for col in range(mask.size[0]):
                ref[p+col] = round(mask[row*mask.size[0]+col]*54/255)
        # Reconstruct the trimmed coverage stored in facedata.tn.
        item = 2+12*i
        ptr = number(item, 3)
        w, h = number(item+3, 2), number(item+5, 2)
        left, top = number(item+7)-10+origin, number(item+8, 2)-10+origin
        assert w*h <= 4096 and 0 <= left <= canvas-w and 0 <= top <= canvas-h
        pixels = bytearray()
        while len(pixels) < w*h:
            c = ord(data[ptr])
            ptr += 1
            if 37 <= c <= 91:
                pixels.append(c-37)
            else:
                assert 93 <= c <= 126
                pixels.extend([54 if c >= 110 else 0] * ((c-93)%17+2))
        assert len(pixels) == w*h
        result = bytearray(canvas**2)
        for row in range(h):
            p = (row+top)*canvas+left
            result[p:p+w] = pixels[row*w:(row+1)*w]
        assert result == ref, (source, size, code)


def check_sums(directory):
    fixture = Path(__file__).with_name("coverage.tn").read_text(encoding="utf-8")
    cases = re.findall(r'!check_glyph\(&dst,"(.)",(\d+),(\d+),(\d+),(\d+),(\d+)\)', fixture)
    assert len(cases) == 5
    for char, size, weight, anti, total, weighted in cases:
        source = directory / list(SOURCES)[int(weight) >= 600]
        font = ImageFont.truetype(str(source), int(size), layout_engine=ImageFont.Layout.BASIC)
        baseline = (int(size)-font.getbbox("H", anchor="ls")[1]+1)//2
        mask, (x, y) = font.getmask2(char, mode="L", anchor="ls")
        values = [(round(mask[i]*54/255)*255+27)//54 for i in range(len(mask))]
        assert int(anti) == sum(0 < v < 255 for v in values)
        assert int(total) == sum(values)
        assert int(weighted) == sum(
            value*(1+baseline+y+i//mask.size[0]+128*(x+i%mask.size[0]))
            for i, value in enumerate(values))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions to run the oracle")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font_dir", type=Path)
    args = parser.parse_args()
    check_sums(args.font_dir)
    data = re.findall(r' ret "([^"]+)"', OUTPUT.read_text(encoding="ascii"))
    assert len(data) == len(SIZES)*len(SOURCES)+2
    for j, path in enumerate(SOURCES):
        for k, size in enumerate(SIZES):
            compare(data[j*len(SIZES)+k], args.font_dir/path, size)
    print(f"Matched five portable coverage sums and {len(SIZES)*len(SOURCES)*len(CODES)} masks")
