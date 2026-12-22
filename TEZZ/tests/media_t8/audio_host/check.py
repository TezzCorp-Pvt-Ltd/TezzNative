"""Compare the existing OS codec providers and native T8 playback to PCM oracles."""
import argparse
import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import wave

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OS = ROOT / "TEZZ-OS"
RATE = 44100


def run(*args, cwd, env=None):
    proc = subprocess.run(args, cwd=cwd, env=env, check=False, capture_output=True, timeout=90)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout + proc.stderr)
        proc.check_returncode()
    return proc.stdout.decode("utf-8")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def fixture(work):
    # Six seconds plus a partial codec block, different levels in each channel.
    pcm = array.array("h")
    for i in range(RATE * 6 + 103):
        a = 2 * math.pi * 440 * i / RATE
        pcm.append(round(18200 * math.sin(a)))
        pcm.append(round(11900 * math.cos(a)))
    data = pcm.tobytes()
    (work / "tone.raw").write_bytes(data)
    with wave.open(str(work / "tone.wav"), "wb") as f:
        f.setparams((2, 2, RATE, 0, "NONE", ""))
        f.writeframes(data)
    run("flac", "-s", "-8", "tone.wav", cwd=work)
    run("lame", "--silent", "-V3", "tone.wav", "tone.mp3", cwd=work)
    return data


def read(work, path, rate=RATE):
    with wave.open(str(work / path), "rb") as f:
        assert (f.getsampwidth(), f.getnchannels(), f.getframerate()) == (2, 2, rate)
        data = f.readframes(f.getnframes())
        assert len(data) == f.getnframes() * 4
        return data


def interpolate(data):
    src = array.array("h", data)
    out = array.array("h")
    last = len(src) // 2 - 1
    # Direct timestamp lookup, independent of the stream's phase and packetization.
    for pos in range(0, (last + 1) * 48000, RATE):
        j, frac = divmod(pos, 48000)
        for ch in (0, 1):
            first = src[2 * j + ch]
            second = src[2 * min(j + 1, last) + ch]
            out.append(int((first * (48000 - frac) + second * frac) / 48000))
    return out.tobytes()


def audit(work, env, cc):
    # Ask the compiler for local IR including the module bodies. Only these
    # direct calls and scalar, bounded-stack and bounds-check ops may be reached.
    source = (work / "lib/media/audio.tn").read_text(encoding="utf-8")
    (work / "audit.tn").write_text(source + "\nfn main() -> int:\n  ret 42\n", encoding="utf-8")
    ir = run(cc, "ir", "audit.tn", "--repro", cwd=work, env=env)
    (work / "audit.ir").write_text(ir, encoding="utf-8")
    functions = {}
    for line in ir.splitlines():
        if line.startswith("func "):
            name = line.split()[1]
            functions[name] = []
        elif line.startswith("  "):
            functions[name].append(line.strip())
    allowed = set("add alloca array_bounds_fail call div eq gep gt gte iconst jmp jz load lt "
                  "lte mod mov mul neq ret shl shr store sub".split())
    todo = ["refill"]
    seen = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        assert functions[name], name
        for line in functions[name]:
            op = line.split()[0]
            assert op in allowed, line
            if op == "call":
                callee = re.fullmatch(r"call\s+r\d+ = (\w+)\(.*\)", line)
                assert callee, line
                todo.append(callee[1])
    assert seen == {"refill", "_filter", "_resample", "_sample", "_pcm"}, seen
    return sorted(seen)


def main():
    if not __debug__ or sys.byteorder != "little":
        raise SystemExit("Use a little-endian host with Python assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    work = args.out.resolve()
    cc = args.tezzc.resolve(strict=True)
    providers = ("scratch/test_audio_stream.c", "scratch/test_mp3_decode.c",
                 "drivers/mp3_decode.c", "drivers/audio_stream.h", "drivers/audio_route.h",
                 "drivers/audio_wave.h", "drivers/audio_flac_encode.h", "desktop/audio_service.h")
    missing = [name for name in providers if not (OS / name).is_file()]
    if missing:
        raise SystemExit("T8 audio requires the TEZZ-OS streaming worktree. Missing " + ", ".join(missing))
    work.mkdir(parents=True)
    sdk = work / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_PACKAGE_CACHE=str(work / "cache"))
    report = dict(passed=False, formats={}, compiler=digest(cc.read_bytes()), runtime=digest(dll.read_bytes()),
                  providers={name: digest((OS / name).read_bytes()) for name in providers},
                  modules={name: digest((sdk / "lib/media" / name).read_bytes())
                           for name in ("audio.tn", "audio_wave.tn")})
    try:
        report["refill_ir"] = audit(sdk, env, cc)
        for name in ("test_audio_stream", "test_mp3_decode"):
            run("clang", "-std=c11", "-O2", "-Wall", "-Wextra", OS / "scratch" / (name + ".c"),
                OS / "drivers/mp3_decode.c", "-o", name + ".exe", cwd=work)
        pcm = fixture(work)
        mp3 = run(work / "test_mp3_decode.exe", "tone.mp3", cwd=work)
        report["mp3"] = next(row for row in mp3.splitlines() if "dom=" in row)
        for mode, flags in (("default", []), ("all", ["--ir-opt=all"])):
            shutil.copyfile(HERE / "render.tn", work / "render.tn")
            run(cc, "buildexe", "render.tn", mode + ".exe", "--target", "x86_64",
                "--repro", "--verify", *flags, cwd=work, env=env)
            assert digest((work / dll.name).read_bytes()) == report["runtime"]
        for codec in ("wav", "flac", "mp3"):
            row = report["formats"][codec] = {}
            reference = "-" if codec == "mp3" else "tone.raw"
            start = time.perf_counter_ns()
            run(work / "test_audio_stream.exe", "tone." + codec, reference, "decoded.wav",
                "export.flac", cwd=work)
            row["provider_test_ns"] = time.perf_counter_ns() - start
            data = read(work, "decoded.wav")
            if codec != "mp3":
                assert data == pcm, codec
            run("flac", "-s", "-d", "-f", "-o", "export.wav", "export.flac", cwd=work)
            assert data == read(work, "export.wav")
            row["pcm_sha256"] = digest(data)
            remap = interpolate(data)
            for mode in ("default", "all"):
                output = run(work / (mode + ".exe"), cwd=work, env=env)
                turns = [list(map(int, x.split())) for x in output.splitlines()]
                assert len(turns) == 3
                row[mode] = {}
                for name, stats in zip(("flat", "remap", "bass"), turns):
                    frames, calls, elapsed, peak, storage = stats
                    assert 0 < peak <= elapsed and calls > 0 and storage <= 9216
                    assert frames * 4 == (len(remap) if name == "remap" else len(data))
                    row[mode][name] = dict(frames=frames, calls=calls, total_ns=elapsed,
                                            max_ns=peak, state_bytes=storage)
                assert read(work, "dry.wav") == data == read(work, "flat.wav")
                assert read(work, "remap.wav", 48000) == remap
                bass = read(work, "bass.wav")
                assert len(bass) == len(data) and bass != data
                assert row.setdefault("bass_sha256", digest(bass)) == digest(bass)
            print("PASS", codec, len(data) // 4, "frames in playback, dry export and 48 kHz remap")
        report["passed"] = True
    finally:
        (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
