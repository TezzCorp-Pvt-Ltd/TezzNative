"""Verify and time sparse-by-dense multiplication and both gradients."""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from time import perf_counter_ns

import torch


def torch_run(size, rounds, device):
    entries, width = 12, 64
    rows = torch.arange(size, device=device).repeat_interleave(entries)
    bands = torch.arange(entries, device=device).repeat(size)
    columns = (rows * 29 + bands * 67) % size
    indices = torch.stack((rows, columns))
    values = (((torch.arange(size * entries, device=device) * 7) % 127 - 63).float() / 32).requires_grad_()
    right = (((torch.arange(size * width, device=device) * 11) % 97 - 48).float() / 64).reshape(size, width).requires_grad_()
    seed = torch.ones_like(right)
    steps = []
    for trial in range(rounds + 3):
        values.grad = None
        right.grad = None
        start = perf_counter_ns()
        sparse = torch.sparse_coo_tensor(indices, values, (size, size))
        output = torch.sparse.mm(sparse, right)
        output.backward(seed)
        if device == 'cuda':
            torch.cuda.synchronize()
        elapsed = perf_counter_ns() - start
        if trial >= 3:
            steps.append(elapsed)
    expected = [value.detach().cpu().flatten() for value in (output, values.grad, right.grad)]
    return torch.cat(expected), steps


def compare(executable, size, rounds, device):
    with tempfile.TemporaryDirectory() as temp_dir:
        result = Path(temp_dir) / 'result.bin'
        output = subprocess.run([str(executable.resolve()), device, str(size), str(rounds), str(result)],
                                check=True, text=True, capture_output=True, timeout=240)
        tezz_steps = [int(line.split()[1]) for line in output.stdout.splitlines() if line.startswith('step_ns ')]
        if len(tezz_steps) != rounds:
            raise ValueError(f'Expected {rounds} measured TezzNative steps')
        actual = torch.frombuffer(bytearray(result.read_bytes()), dtype=torch.float32)
    expected, torch_steps = torch_run(size, rounds, device)
    torch.testing.assert_close(actual, expected, atol=0, rtol=0)
    return {'rows':size, 'nnz':size*12, 'width':64, 'matched_fp32_values':len(expected),
            'tezz_csr_median_ms':median(tezz_steps)/1e6, 'torch_coo_median_ms':median(torch_steps)/1e6,
            'tezz_ns':tezz_steps, 'torch_ns':torch_steps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tezz', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), required=True)
    parser.add_argument('--size', type=int, nargs='+', default=[2048, 4096])
    parser.add_argument('--rounds', type=int, default=7)
    args = parser.parse_args()
    if args.rounds < 1 or any(not 1024 <= size <= 16384 for size in args.size):
        parser.error('use at least one round and 1024 to 16384 rows')
    torch.set_num_threads(1)
    report = {'device':args.device, 'torch_version':str(torch.__version__), 'cpu_threads':1,
              'measurements':[compare(args.tezz,size,args.rounds,args.device) for size in args.size]}
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
