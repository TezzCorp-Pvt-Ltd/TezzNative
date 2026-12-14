"""Build two independent shared libraries and exercise direct executable imports."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

HEADER = """
#ifdef _WIN32
#define API __declspec(dllexport)
int _fltused;
/* The freestanding DLL has no CRT. Clang may lower a Block copy to memcpy. */
void *memcpy(void *dst, const void *src, __SIZE_TYPE__ size) {
    volatile unsigned char *to = dst;
    const unsigned char *from = src;
    for (__SIZE_TYPE__ i = 0; i < size; ++i) to[i] = from[i];
    return dst;
}
#else
#define API __attribute__((visibility("default")))
#endif
"""
FIRST = """
API double c_base(void) { return 1.25; }
API float c_next(float value) { return value + 0.25f; }
API int c_store(int *out, long long n) { *out = (int)n; return -17; }
API signed char c_short(void) { return -107; }
API unsigned int c_unsigned(void) { return 4000000000u; }
typedef struct { unsigned char flag; } Flag;
typedef struct { short delta; } Offset;
typedef struct { int values[64]; } Block;
API Flag c_flag(Flag flag) { flag.flag ^= 0x81; return flag; }
API Offset c_shift(Offset delta) { delta.delta -= 7; return delta; }
API Block c_block(Block block, int n) {
    block.values[63] += n + block.values[0];
    block.values[0] = -11;
    return block;
}
typedef struct { int x, y; } Point;
typedef struct { Point start, end; } Segment;
typedef struct { Segment line; long long flags; int values[2]; } Packet;
typedef struct { int values[3]; } Triple;
API Point c_point(Point point) { point.y += point.x; return point; }
API Segment c_line(Segment line, int n) {
    line.start.x += n; line.end.y -= n; return line;
}
API Triple c_triple(Triple values) { values.values[2] *= 7; return values; }
API Packet c_packet(Packet packet, int n) {
    packet.flags += n; packet.values[1] = packet.line.start.y + packet.values[0];
    packet.line.end.x = -9; return packet;
}
API long long c_stack(int a,int b,int c,int d,int e,int f,int g,Segment line,int h) {
    return a+b+c+d+e+f+g+line.start.x+line.end.y+h;
}
typedef struct { int *value; double score; } RefScore;
typedef struct { double score; int *value; } ScoreRef;
typedef struct { float values[2]; } PairF;
typedef struct { PairF left, right; } QuadF;
typedef struct { double values[3]; } TripleD;
typedef struct { unsigned char tag; int *points[2]; int count; } PointList;
API ScoreRef c_swap(RefScore item, double delta) {
    ScoreRef out = {item.score + delta, item.value};
    if (item.value) *item.value += 3;
    return out;
}
API RefScore c_back(ScoreRef item) {
    RefScore out = {item.value, item.score - 2.0};
    return out;
}
API QuadF c_quad(QuadF q, PairF pair) {
    q.left.values[1] += pair.values[0];
    q.right.values[0] += pair.values[1];
    return q;
}
API TripleD c_large(TripleD t) { t.values[2] += t.values[1]; return t; }
API double c_fp_stack(double a,double b,double c,double d,double e,double f,double g,
                      QuadF q,double h) {
    return a+b+c+d+e+f+g+q.left.values[1]+q.right.values[0]+h;
}
API PointList c_list(PointList in) {
    if (in.points[0]) in.count += *in.points[0];
    in.points[0] = in.points[1];
    in.tag++;
    return in;
}
API int c_data = 123;
API double c_spill(long long a,double b,int c,float d,long long e,double f,
                   long long g,double h,long long i,double j,long long k,double l,
                   long long m,double n,long long o,double p,long long q,double r) {
    return a==1 && b==2 && c==3 && d==4 && e==5 && f==6 && g==7 && h==8 &&
           i==9 && j==10 && k==11 && l==12 && m==13 && n==14 && o==15 &&
           p==16 && q==17 && r==18.5 ? 123.75 : -1.0;
}
"""
SECOND = """
API long long c_reverse(long long n) { return -n; }
API void c_write(int* value) { *value = 42; }
"""
PROGRAM = """struct RefScore:
    value:*i32
    score:f64
struct ScoreRef:
    score:f64
    value:*i32
struct PairF:
    values:[f32;2]
struct QuadF:
    left:PairF
    right:PairF
struct TripleD:
    values:[f64;3]
struct PointList:
    tag:u8
    points:[*i32;2]
    count:i32
struct Flag:
    flag:u8
struct Offset:
    delta:i16
struct Block:
    values:[i32;64]
struct Point:
    x:i32
    y:i32
struct Segment:
    start:Point
    end:Point
struct Packet:
    line:Segment
    flags:int
    values:[i32;2]
struct Triple:
    values:[i32;3]
@abi("c")
extern fn c_swap(item:RefScore, delta:f64) -> ScoreRef
@abi("c")
extern fn c_back(item:ScoreRef) -> RefScore
@abi("c")
extern fn c_quad(q:QuadF, pair:PairF) -> QuadF
@abi("c")
extern fn c_large(t:TripleD) -> TripleD
@abi("c")
extern fn c_fp_stack(a:f64,b:f64,c:f64,d:f64,e:f64,f:f64,g:f64,q:QuadF,h:f64) -> f64
@abi("c")
extern fn c_list(input:PointList) -> PointList
@abi("c")
extern fn c_flag(flag:Flag) -> Flag
@abi("c")
extern fn c_shift(delta:Offset) -> Offset
@abi("c")
extern fn c_block(block:Block, n:i32) -> Block
@abi("c")
extern fn c_point(point:Point) -> Point
@abi("c")
extern fn c_line(line:Segment, n:i32) -> Segment
@abi("c")
extern fn c_packet(packet:Packet, n:i32) -> Packet
@abi("c")
extern fn c_triple(t:Triple) -> Triple
@abi("c")
extern fn c_stack(a:i32,b:i32,c:i32,d:i32,e:i32,f:i32,g:i32,line:Segment,h:i32) -> int
@abi("c")
extern fn c_base() -> f64
@abi("c")
extern fn c_next(value:f32) -> f32
@abi("c")
extern fn c_store(out:*i32, n:int) -> i32
@abi("c")
extern fn c_short() -> i8
@abi("c")
extern fn c_unsigned() -> u32
@abi("c")
extern fn c_spill(a:int,b:f64,c:i32,d:f32,e:int,f:f64,g:int,h:f64,i:int,j:f64,k:int,l:f64,m:int,n:f64,o:int,p:f64,q:int,r:f64) -> f64
@abi("c")
extern fn c_reverse(n:int) -> int
@abi("c")
extern fn c_write(value:*i32) -> void

fn main() -> int:
    unsafe:
        if c_base() != 1.25: ret 1
        if c_next(2.0 as f32) != 2.25 as f32: ret 2
        let saved:i32 = 0
        if (c_store(&saved, 13) as int) != -17: ret 3
        if saved != 13: ret 4
        if (c_short() as int) != -107: ret 5
        if (c_unsigned() as int) != 4000000000: ret 6
        if c_reverse(4294967300) != -4294967300: ret 7
        c_write(&saved)
        if saved != 42: ret 8
        if c_spill(1,2.0,3 as i32,4.0 as f32,5,6.0,7,8.0,9,10.0,11,12.0,13,14.0,15,16.0,17,18.5) != 123.75: ret 9
        let point = Point{x:3, y:8}
        let sum = c_point(point)
        if sum.x != 3 || sum.y != 11 || point.y != 8: ret 10
        let line = Segment{start:point, end:sum}
        let moved = c_line(line, 4 as i32)
        if moved.start.x != 7 || moved.end.y != 7 || line.end.y != 11: ret 11
        let packet = Packet{line:line, flags:4294967300, values:[20, 2]}
        let changed = c_packet(packet, 5 as i32)
        if changed.flags != 4294967305 || changed.values[1] != 28: ret 12
        if changed.line.end.x != -9 || packet.line.end.x != 3 || packet.values[1] != 2: ret 13
        let triple = Triple{values:[1, 2, 3]}
        let out3 = c_triple(triple)
        if out3.values[2] != 21 || triple.values[2] != 3: ret 14
        if c_stack(1,2,3,4,5,6,7,line,8) != 50: ret 15
        let flag = Flag{flag:64}
        let toggled = c_flag(flag)
        if toggled.flag != 193 || flag.flag != 64: ret 16
        let offset = Offset{delta:4}
        let shifted = c_shift(offset)
        if shifted.delta != -3 || offset.delta != 4: ret 17
        block:Block
        block.values[0] = 44
        block.values[63] = 8
        let returned = c_block(block, 5 as i32)
        if returned.values[0] != -11 || returned.values[63] != 57: ret 18
        if block.values[0] != 44 || block.values[63] != 8: ret 19
        let item = RefScore{value:&saved, score:1.25}
        let swapped = c_swap(item, 0.5)
        if saved != 45 || swapped.value != &saved || swapped.score != 1.75: ret 20
        let back = c_back(swapped)
        if back.value != &saved || back.score != -0.25: ret 21
        let pair = PairF{values:[1.5 as f32, 2.5 as f32]}
        let quad = QuadF{left:pair, right:pair}
        let moved4 = c_quad(quad, pair)
        if moved4.left.values[1] != 4.0 as f32 || moved4.right.values[0] != 4.0 as f32: ret 22
        if c_fp_stack(1.0,2.0,3.0,4.0,5.0,6.0,7.0,quad,8.0) != 40.0: ret 23
        let td = TripleD{values:[1.0, 3.5, 4.5]}
        let result = c_large(td)
        if result.values[2] != 8.0 || td.values[2] != 4.5: ret 24
        let list = PointList{tag:7, points:[&saved, 0 as *i32], count:9}
        let next = c_list(list)
        if next.tag != 8 || next.count != 54 || next.points[0] != 0: ret 25
        if list.points[0] != &saved: ret 26
    ret 0
"""


def build_library(folder, name, code, arch):
    source = folder / (name + ".c")
    source.write_text(HEADER + code, encoding="utf8")
    if os.name == "nt":
        target = {"x86": "i686", "x64": "x86_64", "arm64": "aarch64"}[arch]
        result = source.with_suffix(".dll")
        obj = source.with_suffix(".obj")
        subprocess.run(["clang", "--target=" + target + "-windows-msvc", "-O2", "-c",
                        source, "-o", obj], check=True)
        subprocess.run(["lld-link", "/dll", "/noentry", "/nodefaultlib", obj,
                        "/out:" + str(result)], check=True)
    else:
        result = source.with_suffix(".so")
        subprocess.run(["cc", "-O2", "-fPIC", "-shared", source, "-o", result], check=True)
    return result


def check(compiler, arch, folder, sdk):
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk))
    first = build_library(folder, "values", FIRST, arch)
    second = build_library(folder, "more", SECOND, arch)
    output = folder / "standalone"
    output.mkdir()
    exe = output / ("sample.exe" if os.name == "nt" else "sample")
    source = folder / "sample.tn"
    source.write_text(PROGRAM, encoding="utf8")
    options = ["--link", "c_next,c_store,c_base,c_short,c_unsigned,c_spill,c_point,c_line,c_packet,c_triple,c_stack,c_flag,c_shift,c_block,c_swap,c_back,c_quad,c_large,c_fp_stack,c_list=" + str(first),
               "--link", "c_reverse,c_write=" + str(second)]

    def call(args, error=None):
        p = subprocess.run(args, cwd=folder, env=env, text=True, capture_output=True, timeout=50)
        if (error is None and p.returncode) or (error and (p.returncode == 0 or error not in p.stderr)):
            raise AssertionError((args, error, p.returncode, p.stdout, p.stderr))

    build = [compiler, "buildexe", source, exe, "--verify"]
    call(build + options)
    call([exe])
    call(build + options)
    if os.name == "nt":
        # Simulate the read-only sharing policy of a still-mapped executable.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.restype = wintypes.HANDLE
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                           wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        runtime = output / "tnrt.dll"
        original = runtime.read_bytes()
        for expected in (None, "cannot copy native library"):
            if expected:
                runtime.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            handle = create(str(runtime), 0x80000000, 1, None, 3, 0, None)
            if handle == wintypes.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                call(build + options, expected)
            finally:
                kernel.CloseHandle(handle)
        call(build + options)
        if runtime.read_bytes() != original:
            raise AssertionError("rebuild did not repair the unlocked runtime")
    call([compiler, "run", "--native", *options, source])
    call([compiler, "run", "--link=" + options[1], *options[2:], source, "--", "--link", "ignored"])
    if list((folder / "build").glob("tezz-run-*")):
        raise AssertionError("native run left temporary libraries behind")
    for lib in first, second:
        if (output / lib.name).read_bytes() != lib.read_bytes():
            raise AssertionError("staged library differs from input")
    before = exe.read_bytes()
    other = folder / "other"
    other.mkdir()
    conflict = other / first.name
    conflict.write_bytes(second.read_bytes())
    for args, error in [
        (["--link", "c_next=" + str(second)], "does not export"),
        (["--link", "c_base=missing.dll"], "cannot link provider"),
        (["--link", "main=" + str(first)], "no reachable extern"),
        (["--link", "c_next=" + str(first), "--link", "c_write=" + str(conflict)], "conflicting provider"),
        (options + options, "duplicate or reserved"),
        (["--link", "bad,=" + str(first)], "expected --link"),
        (["--link", "tn_net_local_port=" + str(first)], "duplicate or reserved"),
        (["--link"], "expected --link"),
    ]:
        call(build + args, error)
    call([compiler, "run", "--bc", *options, source], "cannot run in bytecode mode")
    invalid = folder / ("invalid" + first.suffix)
    invalid.write_bytes(b"invalid library")
    call(build + ["--link", "c_point=" + str(invalid)], "cannot link provider")
    source.write_text("""struct Invalid:
    value:**i32
@abi("c")
extern fn c_point(value:Invalid) -> Invalid
fn main() -> int:
    unsafe:
        v:Invalid
        let r = c_point(v)
        if r.value == 0: ret 1
    ret 0
""", encoding="utf8")
    call(build + ["--link", "c_point=" + str(first)], "plain scalar record")
    source.write_text('@abi("c")\nextern fn c_data() -> int\nfn main() -> int:\n    unsafe:\n        ret c_data()\n', encoding="utf8")
    call(build + ["--link", "c_data=" + str(first)], "does not export")
    source.write_text(PROGRAM, encoding="utf8")
    (output / first.name).write_bytes(b"keep me")
    call(build + options, "different provider")
    if exe.read_bytes() != before or (output / first.name).read_bytes() != b"keep me":
        raise AssertionError("failed link replaced an existing output")
    print("PASS native C providers, two libraries, scalar, pointer and record ABI, spills, run, rebuild and rejection checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--arch", choices=("x86", "x64", "arm64"), required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tezz native link ") as tmp:
        check(args.compiler.resolve(), args.arch, Path(tmp), args.sdk.resolve())
