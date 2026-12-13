"""Check native import diagnostics before bytecode or executable generation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import subprocess

REJECTIONS = (
    ("tn_net_local_port(sock:int) -> f64", "return type requires int or u64"),
    ("tn_net_local_port(sock:f64) -> int", "parameter 1 requires int or u64"),
    ("tn_net_local_port(sock:i32) -> int", "parameter 1 requires int or u64"),
    ("tn_net_local_port() -> int", "expected 1 parameters, got 0"),
    ("tn_net_recv_ready(sock:int,buf:int,n:int,timeout:int) -> int", "parameter 2 requires pointer"),
    ("tn_async_spawn2(cb:fn(int)->int,x:int,y:int) -> *char", "requires fn(int,int)->int"),
    ("tn_async_spawn1(cb:fn(int)->float,x:int) -> *char", "requires fn(int)->int"),
    ("tz_cpu_scale_f32(a:int,c:int,n:int,s:f32) -> int", "parameter 4 requires f64"),
    ("tz_gpu_scale_f32(a:int,c:int,n:int,s:f32) -> int", "parameter 4 requires f64"),
    ("tz_gguf_quantize_q4_0(src:int,dst:int,k:int) -> int", "return type requires i32"),
    ("tezz_ai_dot_f32(a:*float,b:*float,n:int,dst:*float) -> int", "parameter 1 requires *f32"),
    ("io_mmap_open(path:str,size:*int) -> *char", "expected 3 parameters, got 2"),
)


def check(compiler):
    compiler = compiler.resolve(strict=True)
    env = os.environ.copy()
    checkout = Path(__file__).resolve().parents[2] / "TEZZ"
    if (checkout / "lib/std.tn").is_file():
        env.setdefault("TEZZ_SDK_ROOT", str(checkout))
    with TemporaryDirectory(prefix="runtime abi ") as folder:
        work = Path(folder)
        source = work / "case.tn"
        target = work / "saved.exe"
        sentinel = b"previous output\n"
        cases = [("extern fn " + fn, diagnostic) for fn, diagnostic in REJECTIONS]
        cases.extend((
            ('@abi("stdcall")\nextern fn other() -> int', "unsupported calling convention"),
            ('@abi("c")\n@abi("C")\nextern fn other() -> int', "duplicate @abi"),
        ))
        for declaration, expected in cases:
            source.write_text(declaration + "\nfn main() -> int:\n    ret 0\n", encoding="utf8")
            target.write_bytes(sentinel)
            for command in (["check", source], ["buildexe", source, target, "--verify"]):
                result = subprocess.run([compiler, *command], cwd=work, env=env, text=True,
                                        capture_output=True, timeout=30)
                output = result.stdout + result.stderr
                if result.returncode != 1 or expected not in output:
                    raise RuntimeError((declaration, expected, result.returncode, output))
                if target.read_bytes() != sentinel:
                    raise RuntimeError(f"changed previous output for {declaration}")
        for spelling in ("c", "C"):
            source.write_text(f'@abi("{spelling}")\nextern fn other(x:f64) -> int\n'
                              'fn main() -> int:\n    ret 0\n', encoding="utf8")
            subprocess.run([compiler, "check", source], cwd=work, env=env, check=True, timeout=30)
        print(f"PASS {len(cases)} rejected signatures in check and buildexe, output preserved, c/C accepted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    check(parser.parse_args().compiler)
