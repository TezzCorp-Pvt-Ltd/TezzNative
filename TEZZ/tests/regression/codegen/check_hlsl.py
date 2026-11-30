"""Check HLSL code generation for scalar floating-point buffer operations."""
import argparse
import shutil
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True)
    parser.add_argument("--out", default="build/verification/hlsl")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    generated = out / "hlsl_float.hlsl"
    source = root / "tests/regression/codegen/support/hlsl_float.tn"
    command = [args.compiler, "buildir", str(source), str(generated), "--target", "hlsl", "--experimental-gpu"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    text = generated.read_text(encoding="utf-8")
    for expected in ("asfloat(g_mem.Load", "g_mem.Store((uint)", "asuint((float)", "double t7 = 1.5L;", "float y ="):
        if expected not in text:
            raise SystemExit("generated HLSL missing expected fragment: " + expected)
    dxc = shutil.which("dxc")
    if dxc:
        command = [dxc, "-T", "cs_6_0", "-E", "hlsl_float", str(generated), "-Fo", str(out / "hlsl_float.dxil")]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise SystemExit(result.stdout + result.stderr)
        print("HLSL source and DXIL compilation passed")
    else:
        print("HLSL source generation passed (dxc unavailable; DXIL compilation skipped)")


if __name__ == "__main__":
    main()
