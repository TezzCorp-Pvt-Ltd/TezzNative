"""Shared training and weight verification for the PyTorch classifier fixtures."""
import argparse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from math import prod
from pathlib import Path
from time import perf_counter_ns

import torch
from torch.nn import functional as F


@dataclass(frozen=True)
class ClassifierFixture:
    name: str
    batch_size: int
    max_steps: int
    validation_fold: int
    target_loss: float
    rate: float
    parameter_shapes: dict[str, tuple[int, ...]]
    make_batch: Callable[[int], tuple[torch.Tensor, torch.Tensor]]
    forward: Callable[[dict[str, torch.Tensor], torch.Tensor], torch.Tensor]


def initial_weights(fixture, device):
    seed = 913
    parameters = {}
    for name, shape in fixture.parameter_shapes.items():
        if name.startswith("b"):
            value = torch.zeros(shape, dtype=torch.float32)
        else:
            values = []
            for _ in range(prod(shape)):
                seed = (seed * 25173 + 13849) & 65535
                values.append(((seed >> 8) - 128) / 512)
            value = torch.tensor(values, dtype=torch.float32).view(shape)
        parameters[name] = torch.nn.Parameter(value.to(device))
    return parameters


@torch.no_grad()
def evaluate(fixture, parameters, batch):
    inputs, labels = batch
    logits = fixture.forward(parameters, inputs)
    loss = F.cross_entropy(logits, labels).item()
    correct = (logits.argmax(dim=1) == labels.argmax(dim=1)).sum().item()
    return correct, loss


def reached_target(fixture, correct, loss):
    return correct == fixture.batch_size and 0 <= loss <= fixture.target_loss


def load_export(fixture, path, device):
    from safetensors.torch import load_file

    parameters = load_file(path, device=device)
    if parameters.keys() != fixture.parameter_shapes.keys():
        raise ValueError("classifier parameters do not match")
    for name, shape in fixture.parameter_shapes.items():
        parameter = parameters[name]
        if tuple(parameter.shape) != shape or parameter.dtype != torch.float32:
            raise ValueError(f"invalid shape or dtype for {name}")
    return parameters


def to_device(batch, device):
    inputs, labels = batch
    return inputs.to(device), labels.to(device)


def _backward(fixture, parameters, batch, fraction=1):
    inputs, labels = batch
    loss = F.cross_entropy(fixture.forward(parameters, inputs), labels)
    if fraction != 1:
        loss = loss * fraction
    loss.backward()


def _cpu_shard(fixture, parameters, batch, rows):
    for parameter in parameters.values():
        parameter.grad = None
    _backward(fixture, parameters, tuple(value[:rows] for value in batch), rows / fixture.batch_size)


def train(fixture, device, validation, cpu_samples):
    parameters = initial_weights(fixture, device)
    optimizer = torch.optim.SGD(parameters.values(), lr=fixture.rate, foreach=False, fused=False)
    _, initial = evaluate(fixture, parameters, validation)
    if not initial > fixture.target_loss:
        raise RuntimeError("initial model must start above the target loss")
    steps = []
    transfers = []
    reductions = []
    with ExitStack() as resources:
        if cpu_samples:
            worker = resources.enter_context(ThreadPoolExecutor(max_workers=1))
            replica = initial_weights(fixture, "cpu")
        target_start = perf_counter_ns()
        for step in range(fixture.max_steps):
            start = perf_counter_ns()
            batch = fixture.make_batch(step)
            optimizer.zero_grad(set_to_none=True)
            if cpu_samples:
                with torch.no_grad():
                    for name, parameter in replica.items():
                        parameter.copy_(parameters[name])
                pending = worker.submit(_cpu_shard, fixture, replica, batch, cpu_samples)
                batch = tuple(value[cpu_samples:] for value in batch)
            if device == "cuda":
                upload = perf_counter_ns()
                batch = to_device(batch, device)
                transfers.append(perf_counter_ns() - upload)
            _backward(fixture, parameters, batch, (fixture.batch_size - cpu_samples) / fixture.batch_size)
            if cpu_samples:
                reduce_start = perf_counter_ns()
                pending.result()
                for name, parameter in parameters.items():
                    parameter.grad.add_(replica[name].grad.to(device))
                torch.cuda.synchronize()
                reductions.append(perf_counter_ns() - reduce_start)
            optimizer.step()
            if device == "cuda":
                torch.cuda.synchronize()
            steps.append(perf_counter_ns() - start)
            correct, loss = evaluate(fixture, parameters, validation)
            if reached_target(fixture, correct, loss):
                break
        else:
            raise RuntimeError("classifier missed its validation target")
        target_ns = perf_counter_ns() - target_start

    print(f"{fixture.name} {len(steps)} {correct} {fixture.batch_size}")
    print(f"pytorch_version {torch.__version__}")
    print(f"placement_cuda {int(device == 'cuda')}")
    print(f"cpu_samples {cpu_samples if device == 'cuda' else fixture.batch_size}")
    print(f"cuda_samples {fixture.batch_size - cpu_samples if device == 'cuda' else 0}")
    print(f"initial_validation_loss {initial:.8f}")
    print(f"validation_loss {loss:.8f}")
    if device == "cuda":
        print(f"peak_framework_allocated_bytes {torch.cuda.max_memory_allocated()}")
        print(f"peak_framework_reserved_bytes {torch.cuda.max_memory_reserved()}")
    print(f"time_to_target_ns {target_ns}")
    for duration in steps:
        print(f"step_ns {duration}")
    for duration in transfers:
        print(f"batch_upload_ns {duration}")
    for duration in reductions:
        print(f"gradient_join_ns {duration}")
    for _ in range(8):
        start = perf_counter_ns()
        measured = evaluate(fixture, parameters, validation)
        elapsed = perf_counter_ns() - start
        if not reached_target(fixture, *measured):
            raise RuntimeError("classifier missed its validation target on repeated evaluation")
        print(f"validation_ns {elapsed}")
    return parameters


def run(fixture, description, devices=("cpu", "cuda")):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--device", choices=devices, default="cpu")
    parser.add_argument("--cpu-samples", type=int, default=0)
    compare_or_eval = parser.add_mutually_exclusive_group()
    compare_or_eval.add_argument("--compare-export", type=Path)
    compare_or_eval.add_argument("--eval", type=Path)
    options = parser.parse_args()
    device = options.device
    if not 0 <= options.cpu_samples < fixture.batch_size or (options.cpu_samples and (device != "cuda" or options.eval)):
        parser.error("--cpu-samples requires CUDA training and a nonempty CUDA shard")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    if device == "cuda":
        if not torch.cuda.is_available():
            parser.error("--device cuda requires a CUDA-enabled PyTorch build and an available GPU")
        torch.backends.cudnn.allow_tf32 = False
    validation = to_device(fixture.make_batch(fixture.validation_fold), device)
    if options.eval:
        parameters = load_export(fixture, options.eval, device)
        correct, loss = evaluate(fixture, parameters, validation)
        print(f"{fixture.name}_export {correct} {fixture.batch_size} {loss:.8f}")
        return int(not reached_target(fixture, correct, loss))
    parameters = train(fixture, device, validation, options.cpu_samples)
    if options.compare_export:
        exported = load_export(fixture, options.compare_export, device)
        max_error = max((parameters[name].detach() - value).abs().max().item()
                        for name, value in exported.items())
        print(f"max_export_weight_error {max_error:.9g}")
        if not max_error <= 2e-6 or not reached_target(fixture, *evaluate(fixture, exported, validation)):
            return 1
    return 0
