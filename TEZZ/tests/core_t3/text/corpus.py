"""Embed the checked-in Unicode break cases for targets without file I/O."""
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[2] / "regression/modularization"
          / "support/unicode-17/GraphemeBreakTest.txt")


def grapheme_program():
    corpus = bytearray()
    count = 0
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        data, bounds = bytearray(), []
        for item in fields:
            if item == "÷":
                bounds.append(len(data))
            elif item != "×":
                data.extend(chr(int(item, 16)).encode("utf-8"))
        assert 0 < len(data) <= 255
        assert bounds[0] == 0 and bounds[-1] == len(data)
        corpus.extend((len(data), len(bounds) - 1))
        corpus.extend(data)
        corpus.extend(bounds[1:])
        count += 1
    assert count == 766
    # Hex survives source parsing for control bytes and embedded NUL.
    return '''import "core.text"

fn digit(c:int) -> int:
  if c <= 57: ret c - 48
  ret c - 87

fn byte_at(data:str, pos:int) -> int:
  unsafe:
    ret digit(data[pos * 2] as int) * 16 + digit(data[pos * 2 + 1] as int)

fn main() -> int:
  data:str = "''' + corpus.hex() + '''"
  raw:[u8;255]
  pos:int = 0
  row:int = 0
  while row < 766:
    size:int = byte_at(data, pos)
    count:int = byte_at(data, pos + 1)
    pos += 2
    i:int = 0
    while i < size:
      raw[i] = byte_at(data, pos + i) as u8
      i += 1
    pos += size
    unsafe:
      text:CoreText = core.text.view((&raw[0]) as str, size)
      if core.text.clusters(text) != count: ret 1
      i = 0
      start:int = 0
      while i < count:
        end:int = byte_at(data, pos + i)
        span:CoreText = core.text.slice(text, i, i + 1)
        if span.data != (&raw[start]) as str || span.bytes != end - start: ret 2
        start = end
        i += 1
    pos += count
    row += 1
  ret 42
'''
