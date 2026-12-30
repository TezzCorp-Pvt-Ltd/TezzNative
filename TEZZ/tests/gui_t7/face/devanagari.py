"""Extract shaped grapheme recipes and antialiased masks. Offline only."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack, pack_into, unpack_from
import unicodedata

import uharfbuzz as hb
from PIL import ImageFont
from generate import OUTPUT as PRIMARY, bake, packed

OUTPUT = PRIMARY.with_name("devanagari.tn")
FONTS = {
    "Regular": "79a470365ccb210fa3c7d8d8ff2e005ef9d983cfd067f735a0caf7e15070ca9f",
    "Bold": "77ad688cfe1dc55185bf4edb4db3c614202c65dd23a1463ad0e23fc52bcc9a5c",
}


def repertoire():
    # A fixed number of base-128 digits preserves exact scalar identity.
    # Include all two-consonant onsets and vowel combinations for common
    # conjuncts. A missing combination must delegate the whole input line.
    letters = [chr(n) for n in range(0x915, 0x93a)]
    forms = set(chr(n) for n in [*range(0x904, 0x93a), *range(0x950, 0x951),
                                 *range(0x958, 0x960), *range(0x964, 0x970)])
    forms.update(a+"्"+b for a in letters for b in letters)
    bases = letters + list("क़ख़ग़ज़ड़ढ़फ़य़")
    bases += "क्ष त्र ज्ञ श्र स्त प्र क्र ग्र स्व स्थ त्य क्ल प्ल स्क ट्ट ट्र ल्ल द्य द्व द्ध न्य प्य च्छ ध्य श्च श्व न्द न्त न्न क्त ब्र व्य फ्र र्क र्त र्म र्थ र्व र्ष र्द र्य र्ण".split()
    for a in bases:
        for v in ["", *"ािीुूृेैोौॅॉ"]:
            forms.add(a+v)
            if a in letters or v in ("", "ि", "ा", "े"):
                forms.add(a+v+"ं")
        forms.add(a+"्")
        forms.add(a+"ाँ")
    forms.update(a+m for a in "अआइईउऊएऐओऔ" for m in "ंँ")
    forms |= {unicodedata.normalize("NFD", s) for s in forms}
    return sorted(forms, key=key)


def key(s):
    assert 1 <= len(s) <= 6
    n = 1
    for c in s:
        assert 0x900 <= ord(c) < 0x980
        n = n*128 + ord(c)-0x900
    return n


def mask_font(data, ids):
    # Expose unencoded GSUB glyphs to the offline rasterizer privately.
    body = b"".join(pack(">III", 0xe000+i, 0xe000+i, gid) for i, gid in enumerate(ids))
    cmap = pack(">HHHHI", 0, 1, 3, 10, 12) + pack(">HHIII", 12, 0, 16+len(body), 0, len(ids)) + body
    copy = bytearray(data)
    for offset in range(12, 12 + 16*unpack_from(">H", data, 4)[0], 16):
        if data[offset:offset+4] == b"cmap":
            pack_into(">II", copy, offset+8, len(data), len(cmap))
            return BytesIO(bytes(copy)+cmap)
    raise ValueError("missing cmap")


def extract(root, style, forms, family, fonts, script, language, kerning):
    raw = (root / f"NotoSans{family}-{style}.ttf").read_bytes()
    if sha256(raw).hexdigest() != fonts[style]:
        raise ValueError("font hash mismatch")
    font = hb.Font(hb.Face(raw))
    font.scale = 2048, 2048
    glyphs = {}
    tuples = {}
    payload = []
    pointers = []
    starts = {}
    ends = {}

    def shape(text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.script, buf.direction, buf.language = script, "ltr", language
        hb.shape(font, buf)
        assert all(not p.y_advance for p in buf.glyph_positions)
        return [(i.codepoint, p.x_advance, p.x_offset, p.y_offset) for i, p in
                zip(buf.glyph_infos, buf.glyph_positions, strict=True)]

    for text in forms:
        sequence = shape(text)
        components = []
        for codepoint, advance, dx, dy in sequence:
            assert codepoint
            glyph = glyphs.setdefault(codepoint, len(glyphs))
            position = (glyph, advance, dx, dy)
            components.append(packed(tuples.setdefault(position, len(tuples)), 2))
        starts.setdefault(glyphs[sequence[0][0]], (text, sequence))
        ends.setdefault(glyphs[sequence[-1][0]], (text, sequence))
        pointers.append(packed(len(payload), 3))
        payload.extend(components)
    pointers.append(packed(len(payload), 3))
    metrics = "".join(packed(i, 2)+packed(a, 2)+packed(x+4096, 3)+packed(y+4096, 3)
                      for i, a, x, y in tuples)
    strike = bake(mask_font(raw, glyphs), 24, [0]*len(glyphs), range(0xe000, 0xe000+len(glyphs)), x_bias=16)
    data = {"strike": strike, "metrics": metrics, "pieces": "".join(payload),
            "records": "".join(pointers)}
    if kerning:
        # Store only pure advance changes. Context-dependent substitutions
        # still require a full shaping provider.
        pairs = []
        for a, (left, first) in sorted(ends.items()):
            if left.endswith("্"):
                continue
            for b, (right, second) in sorted(starts.items()):
                both = shape(left + right)
                i = len(first)-1
                if both[:i] != first[:i] or both[i+1:] != second:
                    continue
                if both[i][0] != first[i][0] or both[i][2:] != first[i][2:]:
                    continue
                delta = both[i][1] - first[i][1]
                if delta:
                    pairs.append(packed(a, 2)+packed(b, 2)+packed(delta+1500, 2))
        data["pairs"] = packed(len(pairs), 3)+"".join(pairs)
    return data


def generate(root):
    return build_atlas(root, repertoire(), key, "Devanagari", FONTS, "Deva", "hi", "devanagari")


def build_atlas(root, forms, key, family, fonts, script, language, module, kerning=False):
    assert len(set(map(key, forms))) == len(forms)
    keys = "".join(packed(key(s), 8) for s in forms)
    data = [extract(root, style, forms, family, fonts, script, language, kerning) for style in fonts]
    notice = Path(__file__).with_name(f"OFL-{family}.txt").read_text(encoding="ascii")
    source = [f"// Generated by TEZZ/tests/gui_t7/face/{module}.py",
              *["// "+s if s else "//" for s in notice.splitlines()]]
    source.append(f"""
unsafe fn read(data:str,offset:int,width:int) -> int:
  value:int = 0
  for i = width-1; i >= 0; i--:
    value = value*55+(data[offset+i] as int)-37
  ret value

fn index(key:int) -> int:
  let data = "{keys}"
  lo:int = 0
  hi:int = {len(forms)}
  unsafe:
    while lo < hi:
      let mid = (lo+hi)/2
      let test = read(data,8*mid,8)
      if key == test: ret mid
      if key < test: hi = mid
      else: lo = mid+1
  ret -1
""")
    for name in data[0]:
        source.append(f"""fn {name}(weight:int) -> str:
  if weight >= 600: ret "{data[1][name]}"
  ret "{data[0][name]}"
""")
    return "\n".join(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font_dir", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("assertions are required")
    text = generate(args.font_dir)
    if args.check:
        if OUTPUT.read_text(encoding="ascii") != text:
            raise SystemExit("Devanagari data differs")
    else:
        OUTPUT.write_text(text, encoding="ascii", newline="\n")
    print(len(repertoire()), "recipes per weight,", len(text), "bytes")
