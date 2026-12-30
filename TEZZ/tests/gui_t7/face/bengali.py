"""Offline Bengali glyph placement and fallback masks for TezzKit."""
import argparse
from pathlib import Path
import unicodedata

from devanagari import OUTPUT as BASE, build_atlas

OUTPUT = BASE.with_name("bengali.tn")
FONTS = {
    "Regular": "9bb35b3547829ecc42041b6017e87fd4c5f1da1edcd00f59171777050f346018",
    "Bold": "22c9ff99baca4d31c531ce450a1369beed889467e1ad964f4b8a6f810aa46955",
}


def key(text):
    assert 1 <= len(text) <= 6
    value = 1
    for c in text:
        assert 0x980 <= ord(c) < 0xa00
        value = value * 128 + ord(c) - 0x980
    return value


def repertoire():
    letters = list("কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহড়ঢ়য়")
    vowels = list("অআইঈউঊঋএঐওঔ")
    forms = set("০১২৩৪৫৬৭৮৯ৎ৳")
    forms.update(v + m for v in vowels for m in ("", "ং", "ঁ", "ঃ"))
    forms.update(a + "্" + b for a in letters for b in letters)
    bases = letters + "ক্ষ জ্ঞ ত্র স্ত শ্য ক্র স্ক প্র স্ব শ্র ন্দ ন্ত ন্ধ ন্ন স্থ র্ক র্থ র্ম র্য র্ব র্ষ দ্য দ্ব ল্প ড় ব্র ট্র প্ল স্ট ণ্ট ঙ্গ ক্ল গ্র ল্ল ন্ট ন্য র্ত ব্য স্য ত্ত দ্ধ ষ্ট চ্ছ চ্চ ঞ্জ ঙ্ক ন্ম ফ্র হ্য ব্দ স্ত্র".split()
    for a in bases:
        for sign in ["", *"ািীুূৃেৈোৌ"]:
            forms.add(a + sign)
            if a in letters:
                forms.add(a + sign + "ং")
        if a in letters:
            forms.add(a + "্")
            forms.add(a + "াঁ")
    forms |= {unicodedata.normalize("NFD", s) for s in forms
              if len(unicodedata.normalize("NFD", s)) <= 6}
    return sorted(forms, key=key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font_dir", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("assertions are required")
    forms = repertoire()
    text = build_atlas(args.font_dir, forms, key, "Bengali", FONTS, "Beng", "bn", "bengali", kerning=True)
    if args.check:
        if OUTPUT.read_bytes() != text.encode("ascii"):
            raise SystemExit("Bengali data differs")
    else:
        OUTPUT.write_bytes(text.encode("ascii"))
    print(len(forms), "recipes per weight,", len(text), "bytes")
