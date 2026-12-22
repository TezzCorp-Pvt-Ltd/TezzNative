"""Check TEZX symbol ranges against the machine instructions that can fault."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "TEZZ-OS/scratch"))
import test_tezx_n6_symbols as n6

MODES = ("none", "fold", "promote", "copy", "gvn", "dce", "licm", "inline", "all")
GLOBALS = """static let divisor:int = 0
static let result:int = 42 / divisor

fn main() -> int:
  ret result
"""
IDIV = bytes.fromhex("48 99 48 f7 f9")  # cqo followed by idiv rcx


def check(work, image, source, inline):
    debug = (work / "result.tezdbg").read_bytes()
    data = json.loads(debug)
    info = n6.inspect_image(image)
    assert data["image_sha256"] == sha256(image).hexdigest()
    assert data["build_id"] == info["build_id"]
    offset, size, rva, *_ = info["segments"][0]
    text = image[offset:offset + size]
    rows = data["ranges"]
    end = info["entry_rva"]
    for row in rows:
        assert end <= row["start_rva"] < row["end_rva"] <= rva + size
        end = row["end_rva"]
        assert row["file"] in {source, "lib/math/calc.tn"}
        assert 0 < row["line"] <= len((work / row["file"]).read_text().splitlines())

    def resolve(pc):
        found = [(r["file"], r["function"], r["line"]) for r in rows
                 if r["start_rva"] <= pc < r["end_rva"]]
        assert len(found) <= 1
        return found[0] if found else None

    faults = [resolve(rva + site.start() + 2) for site in re.finditer(IDIV, text)]
    if source == "main.tn":
        assert faults == [("lib/math/calc.tn", "quotient", 3)] * (1 + inline), faults
        traps = [resolve(rva + site.start()) for site in re.finditer(b"\x0f\x0b", text)]
        assert traps == [None, ("lib/math/calc.tn", "pick", 7)], traps
        # A removed constant need not have a range. The live branch still does.
        assert any(r["function"] == "main" and r["line"] == 6 for r in rows)
    else:
        assert len(faults) == 1 and faults[0][0] == source and faults[0][2] == 2
        assert faults[0][1].startswith("__tn_globals_init_")
    return image, debug


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", required=True, type=Path)
    compiler = parser.parse_args().tezzc.resolve(strict=True)
    if not __debug__:
        parser.error("Run with assertions enabled")
    with TemporaryDirectory() as tmp:
        for mode in MODES:
            for backend in ("none", "all"):
                for source in ("main.tn", "globals.tn"):
                    flags = [f"--ir-opt={mode}", f"--tezx-opt={backend}"]
                    reference = None
                    for folder in ("one", "second path"):
                        work = Path(tmp) / folder
                        (work / "lib/math").mkdir(parents=True, exist_ok=True)
                        (work / "main.tn").write_text(n6.MAIN)
                        (work / "lib/math/calc.tn").write_text(n6.LIB)
                        (work / "globals.tn").write_text(GLOBALS)
                        image = n6.build(compiler, work, source, *flags, "--tezdbg=result.tezdbg")
                        assert n6.build(compiler, work, source, *flags) == image
                        # The backend leaf matcher requires parameter slots. Shared
                        # promotion removes those slots before the backend runs.
                        inline = mode in ("inline", "all") or (backend == "all" and mode != "promote")
                        result = check(work, image, source, inline)
                        assert reference is None or reference == result, (mode, backend, source)
                        reference = result
            print("PASS", mode, "division, bounds, initializer and reproducible ranges")


if __name__ == "__main__":
    main()
