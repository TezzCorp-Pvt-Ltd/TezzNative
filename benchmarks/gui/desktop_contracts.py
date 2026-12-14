"""Repeat the same GUI contracts against a packaged desktop SDK in an isolated folder."""
import argparse
from contextlib import contextmanager
import shutil
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def isolated_folder():
    folder = Path(tempfile.mkdtemp(prefix='tezz desktop '))
    try:
        yield folder
    finally:
        # Windows may keep the last preview runtime mapped briefly.
        for retry in range(9):
            try:
                shutil.rmtree(folder)
                break
            except PermissionError:
                if os.name != 'nt' or retry == 8:
                    raise
                time.sleep(0.01 * (2 ** retry))


def exercise(sdk, repeats):
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_LIB=str(sdk / 'lib'))
    suffix = '.exe' if os.name == 'nt' else ''
    compiler = sdk / 'bin' / ('tezzc' + suffix)
    results = {}
    with isolated_folder() as folder:
        cases = {
            'automatic_viewport': [],
            'retained_input': [],
            'retained_edit': [],
            'gpu_widgets': [],
            'live_tools': ['--inspector'],
            'printing': ['range.pdf', 'single.pdf', 'cancel.pdf'],
            'preview_lifecycle': [compiler, folder / 'component.tn'],
        }
        for name, args in cases.items():
            exe = folder / (name + suffix)
            source = ROOT / 'TEZZ/tests/gui' / (name + '.tn')
            subprocess.run([compiler, 'buildexe', source, exe, '--verify'], cwd=folder,
                           env=env, check=True, timeout=120)
            elapsed = []
            for _ in range(repeats):
                start = time.monotonic()
                subprocess.run([exe, *args], cwd=folder, env=env, check=True, timeout=90)
                elapsed.append(round((time.monotonic() - start) * 1000, 2))
                if name == 'printing':
                    for path in args[:2]:
                        data = (folder / path).read_bytes()
                        if not data.startswith(b'%PDF-') or not data.rstrip().endswith(b'%%EOF'):
                            raise RuntimeError('invalid PDF ' + path)
                    if (folder / args[2]).read_bytes() != b'Keep the existing output':
                        raise RuntimeError('cancelled print changed the destination')
            results[name] = elapsed
            print('PASS', name, len(elapsed), flush=True)
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdk', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--repeats', type=int, default=3)
    options = parser.parse_args()
    if options.repeats < 1:
        parser.error('Use at least one repetition')
    output = {'platform': os.environ.get('TEZZ_GUI_PLATFORM', os.name),
              'process_elapsed_ms': exercise(options.sdk.resolve(), options.repeats)}
    options.report.write_text(json.dumps(output, indent=2) + '\n', encoding='utf8')
