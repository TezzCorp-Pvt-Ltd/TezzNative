"""Run two first-frame strategies, including task admission but excluding app launch."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import tempfile
import time


def run(kit, root, w, h, pairs, window=False):
    fixture = 'glass_window.tn' if window else 'glass_startup.tn'
    source = Path(__file__).with_name(fixture).read_text(encoding='utf-8')
    source = source.replace('106624', str(w*h)).replace('w = 392', f'w = {w}').replace('h = 272', f'h = {h}')
    env = dict(os.environ, TEZZ_SDK_ROOT=str(kit), TEZZ_SDK_DIR=str(kit), TEZZ_BUILD_CACHE='0')
    cases = {'sync': [], 'offload': []}
    work = root / str(w)
    work.mkdir()
    shutil.copyfile(kit/'bin/tnrt.dll', work/'tnrt.dll')
    for mode in cases:
        body = source.replace('let blocking = false', 'let blocking = true') if mode == 'sync' else source
        (work/f'{mode}.tn').write_text(body, encoding='utf-8')
        subprocess.run([kit/'bin/tezzc.exe', 'buildexe', f'{mode}.tn', f'{mode}.exe',
                        '--target', 'x86_64', '--verify', '--repro', '--ir-opt=all'],
                       check=True, env=env, cwd=work, timeout=120)
    for i in range(pairs):
        for mode in (reversed(cases) if i % 2 else cases):
            subprocess.run([work/f'{mode}.exe'], cwd=work, env=env, check=True, timeout=25)
            sample = work/'cold.ns'
            row = struct.unpack('<6q', sample.read_bytes())
            sample.unlink()
            if min(row) < 0 or row[0] <= 0 or row[2] < row[0] or row[5] != 1:
                raise ValueError(f'No verified warm hardware result for {mode}: {row}')
            if window and (row[3] != 1 or row[1] >= row[0]):
                raise ValueError(f'First window did not use hardware: {row}')
            cases[mode].append(row)
    summary = {mode: [median(r[i] for r in rows)/1e6 for i in (0, 2, 4)] for mode, rows in cases.items()}
    print(w, summary, flush=True)
    return dict(rows=cases, median_ms=summary)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--sdk', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--pairs', type=int, default=9)
    p.add_argument('--window', action='store_true',
                   help='include generation of the actual TezzKit aurora background')
    args = p.parse_args()
    if args.pairs < 1 or args.out.exists():
        p.error('provide a fresh report path and at least one pair')
    kit = args.sdk.resolve(strict=True)
    folder = tempfile.TemporaryDirectory(prefix='Tezz startup ')
    report = dict(runtime=sha256((kit/'bin/tnrt.dll').read_bytes()).hexdigest(),
                  compiler=sha256((kit/'bin/tezzc.exe').read_bytes()).hexdigest(),
                  columns=['first_ns','admission_ns','joined_ns','first_gpu','second_ns','second_gpu'])
    try:
        if args.window:
            report['columns'][:3] = ['content_through_first_gpu_ns','content_ready_ns','completed_ns']
        sizes = [(1366, 768), (1920, 1080)] if args.window else [(392, 272), (1366, 768)]
        for w, h in sizes:
            report[str(w)] = run(kit, Path(folder.name), w, h, args.pairs, args.window)
    finally:
        for attempt in range(10):
            try:
                folder.cleanup()
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.1)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2)


if __name__ == '__main__':
    main()
