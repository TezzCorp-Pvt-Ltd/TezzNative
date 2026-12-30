"""Extract pinned DejaVu Sans mark-to-base and mark-to-ligature anchors.

Only called after verifying the two known sfnt hashes. This is an offline
generator for those layouts, never a parser for arbitrary document fonts.
"""
from struct import pack, pack_into, unpack_from

LATIN = [0x301, 0x307, 0x308, 0x323, 0x327]
HEBREW = [*range(0x5b0, 0x5b9), 0x5bb, 0x5bc]
ARABIC = list(range(0x64b, 0x653))
MARKS = LATIN + HEBREW + ARABIC


def extract(sfnt, extra_forms=(), *, stack_font=False):
    def u(pos):
        return unpack_from(">H", sfnt, pos)[0]

    def records(pos, count_offset=0):
        head = pos + count_offset
        return [pos + u(head + 2 + 2*i) for i in range(u(head))]

    def coverage(pos):
        if u(pos) == 1:
            return [u(pos + 4 + 2*i) for i in range(u(pos+2))]
        assert u(pos) == 2
        out = []
        for i in range(u(pos+2)):
            start, end, index = unpack_from(">HHH", sfnt, pos+4+6*i)
            assert len(out) == index
            out.extend(range(start, end+1))
        return out

    def anchor(pos):
        assert u(pos) in (1, 2, 3)
        return unpack_from(">hh", sfnt, pos+2)

    tables = {}
    for i in range(u(4)):
        tag, _, offset, _ = unpack_from(">4sIII", sfnt, 12+16*i)
        tables[tag] = offset
        if tag == b"cmap":
            cmap_record = 12+16*i
    assert u(tables[b"head"]+18) == 2048
    cmap = tables[b"cmap"]
    for i in range(u(cmap+2)):
        pos = cmap + unpack_from(">I", sfnt, cmap+8+i*8)[0]
        if u(pos) == 12:
            break
    assert u(pos) == 12
    glyph = {}
    for i in range(unpack_from(">I", sfnt, pos+12)[0]):
        lo, hi, gid = unpack_from(">III", sfnt, pos+16+12*i)
        for c in range(lo, hi+1):
            glyph[c] = gid+c-lo

    # Each mark names its anchor class. Subtract the mark anchor from
    # the selected base anchor in font units. Skip absent class slots.
    g = tables[b"GPOS"]
    pairs = {}
    for lookup in records(g+u(g+8)):
        kind = u(lookup)
        if kind not in (4, 5):
            continue
        for pos in records(lookup, 4):
            assert u(pos) == 1
            marks = coverage(pos+u(pos+2))
            bases = coverage(pos+u(pos+4))
            columns, mo, bo = unpack_from(">HHH", sfnt, pos+6)
            mo += pos
            bo += pos
            assert u(mo) == len(marks) and u(bo) == len(bases)
            for m, mark in enumerate(marks):
                cls, off = unpack_from(">HH", sfnt, mo+2+4*m)
                mx, my = anchor(mo+off)
                for i, base in enumerate(bases):
                    start = bo
                    count = 1
                    if kind == 5:
                        start += u(bo+2+2*i)
                        count = u(start)
                    for component in range(count):
                        row = i if kind == 4 else component
                        offset = u(start+2+2*(row*columns+cls))
                        if offset:
                            x, y = anchor(start+offset)
                            pairs[base, mark, component] = x-mx, y-my
    if stack_font:
        # These six GSUB ligatures have no Unicode cmap entries. Bake their
        # actual outlines, and verify they can share the shadda anchors on
        # every base and both ligature components in this pinned strike.
        substitutions = {}
        sub = tables[b"GSUB"]
        for lookup in records(sub+u(sub+8)):
            if u(lookup) != 4:
                continue
            for pos in records(lookup, 4):
                assert u(pos) == 1
                bases = coverage(pos+u(pos+2))
                for base, group in zip(bases, records(pos, 4), strict=True):
                    for lig in records(group):
                        if u(lig+2) == 2:
                            substitutions[base, u(lig+4)] = u(lig)
        shadda = glyph[0x651]
        def placements(gid):
            return {(b, p): xy for (b, m, p), xy in pairs.items() if m == gid}
        assert placements(shadda)
        for i in range(6):
            vowel = glyph[0x64b+i]
            lig = substitutions[shadda, vowel]
            assert lig == substitutions[vowel, shadda]
            assert placements(lig) == placements(shadda)
            assert 0xe000+i not in glyph
            glyph[0xe000+i] = lig
        # Direct the offline rasterizer to a private, in-memory cmap. No
        # patched font is distributed or loaded by the application.
        records12 = b"".join(pack(">III", cp, cp, gid) for cp, gid in sorted(glyph.items()))
        body = pack(">HHIII", 12, 0, 16+len(records12), 0, len(glyph)) + records12
        cmap = pack(">HHHHI", 0, 1, 3, 10, 12) + body
        copy = bytearray(sfnt)
        pack_into(">II", copy, cmap_record+8, len(copy), len(cmap))
        return bytes(copy) + cmap
    result = {}
    for bases, marks in [(range(65, 91), LATIN), (range(97, 123), LATIN),
                         (range(0x5d0, 0x5eb), HEBREW), (range(0xfe80, 0xfefd), ARABIC),
                         (extra_forms, ARABIC)]:
        for base in bases:
            for mark in marks:
                for part in (0, 1):
                    key = glyph[base], glyph[mark], part
                    if key in pairs:
                        x, y = pairs[key]
                        assert -4096 <= x < 4096 and -4096 <= y < 4096
                        result[2*(base*2048+mark)+part] = (x+4096)*8192+(y+4096)
    return result
