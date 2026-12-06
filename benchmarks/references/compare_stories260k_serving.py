#!/usr/bin/env python3
"""Drive matched sustained token-streaming requests through native decoders."""

import argparse
import asyncio
import http.client
import hashlib
import json
import math
import os
import platform
import shutil
import socket
import statistics
import struct
import tempfile
import time
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.metadata import version
from pathlib import Path

import psutil

from compare_stories260k import p95


async def monitor_gpu(process, samples):
    driver = psutil.Process()
    while line := await process.stdout.readline():
        used, total = line.decode().split(",")
        rss = 0
        for worker in (driver, *driver.children(recursive=True)):
            if worker.pid != process.pid:
                try:
                    rss += worker.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
        samples.append((int(used) * 1024**2, int(total) * 1024**2, rss))


@asynccontextmanager
async def gpu_memory(samples):
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        raise RuntimeError("nvidia-smi is required for GPU memory sampling")
    process = await asyncio.create_subprocess_exec(
        nvidia_smi, "--id=0", "--query-gpu=memory.used,memory.total",
        "--format=csv,noheader,nounits", "--loop-ms=250",
        stdout=asyncio.subprocess.PIPE,
    )
    monitor = None
    try:
        line = await asyncio.wait_for(process.stdout.readline(), 10)
        used, total = line.decode().split(",")
        samples.append((int(used) * 1024**2, int(total) * 1024**2, 0))
        monitor = asyncio.create_task(monitor_gpu(process, samples))
        yield
    finally:
        if process.returncode is None:
            process.terminate()
        await process.wait()
        if monitor:
            await monitor


@asynccontextmanager
async def tezz_worker(executable, model):
    proc = await asyncio.create_subprocess_exec(
        executable, model, "--stdio", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )

    async def request(ids, count, _):
        packet = " ".join(map(str, [count, *ids])) + "\n"
        proc.stdin.write(packet.encode("ascii"))
        await proc.stdin.drain()
        for _ in range(count):
            kind, _, value = (await proc.stdout.readline()).partition(b" ")
            if kind != b"token":
                raise RuntimeError(f"TezzNative worker returned {kind!r}")
            yield int(value)

    try:
        if (await asyncio.wait_for(proc.stdout.readline(), 60)).strip() != b"ready":
            raise RuntimeError("TezzNative worker failed to load the CUDA model")
        yield request
    finally:
        if proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()


@asynccontextmanager
async def vllm_worker(model, concurrency, budget):
    os.environ.setdefault("VLLM_ATTENTION_BACKEND", "FLEX_ATTENTION")
    os.environ.setdefault("NVIDIA_TF32_OVERRIDE", "0")
    os.environ.setdefault("VLLM_NO_USAGE_STATS", "1")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    # Torch 2.8's compiled FlexAttention kernel requires at least 16 head channels.
    os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")
    from vllm import SamplingParams, TokensPrompt
    from vllm.engine.arg_utils import AsyncEngineArgs
    from vllm.sampling_params import RequestOutputKind
    from vllm.v1.engine.async_llm import AsyncLLM

    engine = AsyncLLM.from_engine_args(AsyncEngineArgs(
        model=model, skip_tokenizer_init=True, dtype="float32", max_model_len=128,
        max_num_seqs=concurrency, gpu_memory_utilization=budget, enforce_eager=True,
        kv_cache_memory_bytes=2 * 1024**2, swap_space=0,
        enable_prefix_caching=False, disable_log_stats=True,
    ))

    async def request(ids, count, index):
        params = SamplingParams(
            temperature=0.0, max_tokens=count, ignore_eos=True,
            detokenize=False, output_kind=RequestOutputKind.DELTA,
        )
        async for result in engine.generate(TokensPrompt(prompt_token_ids=ids), params, str(index)):
            for token in result.outputs[0].token_ids:
                yield token

    try:
        yield request
    finally:
        engine.shutdown()


def open_llama_stream(port, ids, count, cache):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        body = json.dumps({"prompt": ids, "n_predict": count, "temperature": 0,
                           "ignore_eos": True, "stream": True, "return_tokens": True,
                           "cache_prompt": cache, "repeat_penalty": 1.0})
        connection.request("POST", "/completion", body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"llama.cpp HTTP {response.status}: {response.read(1024)!r}")
        return connection, response
    except BaseException:
        connection.close()
        raise


def server_ready(port):
    with socket.create_connection(("127.0.0.1", port), timeout=2) as transport:
        transport.sendall(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
        with transport.makefile("rb") as response:
            return response.readline().split()[1:2] == [b"200"]


@asynccontextmanager
async def llama_worker(args):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    extra = ["server"] if args.server_subcommand else []
    if args.llama_flash == "off":
        extra += ["--flash-attn", "off"]
    with tempfile.TemporaryFile() as log:
        proc = await asyncio.create_subprocess_exec(
            args.llama_server, *extra, "--model", args.model, "--host", "127.0.0.1", "--port", str(port),
            "--n-gpu-layers", "999", "--parallel", str(args.concurrency),
            "--ctx-size", str(args.context * args.concurrency), "--cont-batching",
            "--batch-size", "512", "--ubatch-size", "128", "--cache-type-k", "f32", "--cache-type-v", "f32",
            "--threads", "4", "--threads-batch", "4", stdout=log, stderr=log,
        )

        async def request(ids, count, _):
            connection, response = await asyncio.to_thread(open_llama_stream, port, ids, count, args.llama_prefix)
            try:
                while line := await asyncio.to_thread(response.readline):
                    if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                        continue
                    event = json.loads(line[6:])
                    if event.get("truncated") or event.get("error"):
                        raise RuntimeError(f"llama.cpp could not finish the workload: {event}")
                    for token in event.get("tokens", ()):
                        yield token
                    if event.get("stop"):
                        break
            finally:
                connection.close()

        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline and proc.returncode is None:
                try:
                    if await asyncio.to_thread(server_ready, port):
                        break
                except OSError:
                    pass
                await asyncio.sleep(0.1)
            else:
                log.seek(max(0, log.seek(0, os.SEEK_END) - 8000))
                raise RuntimeError(f"llama.cpp did not start: {log.read().decode(errors='replace')}")
            yield request
        finally:
            if proc.returncode is None:
                proc.terminate()
            await proc.wait()


def summarize(args, results, duration, peak):
    return {
        "engine": args.engine, "system": platform.platform(),
        "engine_version": version("vllm") if args.engine == "vllm" else None,
        "requests": args.requests, "concurrency": args.concurrency, "arrival_rate": args.arrival_rate,
        "peak_active_requests": peak, "model": args.model,
        "context": args.context, "fixture_sha256": args.fixture_sha256,
        "duration_s": duration, "gpu_memory_fraction": args.gpu_memory_fraction,
        "aggregate_tokens_s": sum(len(row["tokens"]) for row in results) / duration,
        "first_token_ms_median": statistics.median(row["first_token_ms"] for row in results),
        "first_token_ms_p95": p95([row["first_token_ms"] for row in results]),
        "inter_token_ms_p95": p95([gap for row in results for gap in row["inter_token_ms"]]),
        "per_request_decode_tokens_s_median": statistics.median(row["decode_tokens_s"] for row in results),
        "samples": results,
    }


def request_metrics(index, row, tokens, arrivals, admitted, due):
    if tokens != row["tokens"]:
        raise RuntimeError(f"request {index} differs from the llama.cpp token sequence")
    return {
        "request": index, "prompt": row["prompt"], "prompt_count": len(row["prompt_ids"]), "tokens": tokens,
        "queue_ms": (admitted - due) * 1000, "first_token_ms": (arrivals[0] - due) * 1000,
        "inter_token_ms": [(b - a) * 1000 for a, b in zip(arrivals, arrivals[1:])],
        "decode_tokens_s": (len(tokens) - 1) / (arrivals[-1] - arrivals[0]),
        "finish": arrivals[-1],
    }


def write_trace(path, rows, schedule, context):
    with path.open("wb") as dst:
        if context == 128:
            dst.write(struct.pack("<4si", b"TRR1", len(rows)))
        else:
            dst.write(struct.pack("<4sii", b"TRR2", len(rows), context))
        for due, row in zip(schedule, rows, strict=True):
            ids = row["prompt_ids"]
            dst.write(struct.pack(f"<qii{len(ids)}i", due, len(ids), len(row["tokens"]), *ids))


async def run_batched(args, fixtures):
    rows = [fixtures[index % len(fixtures)] for index in range(args.requests)]
    schedule = [round(index * 1e9 / args.arrival_rate) for index in range(args.requests)]
    with tempfile.TemporaryDirectory() as scratch:
        trace = Path(scratch) / "schedule.bin"
        write_trace(trace, rows, schedule, args.context)
        tuning = []
        profile = (args.prefix_bytes, args.prefill_rows, args.cuda_tensor_budget, args.prefill_chunks, args.page_rows)
        if args.cuda_vram_percent or args.prefill_wave_ms:
            page_rows = 0 if args.cuda_graph else args.page_rows
            tuning = list(map(str, (*profile[:4], page_rows, int(args.cuda_graph),
                                    args.cuda_vram_percent, args.prefill_wave_ms)))
        elif args.cuda_graph:
            tuning = ["0", str(args.prefill_rows), str(args.cuda_tensor_budget), str(args.prefill_chunks), "0", "1"]
        elif profile != (0, 0, 2 * 1024**2, 0, 16):
            tuning = list(map(str, profile[:4]))
            if args.page_rows != 16:
                tuning.append(str(args.page_rows))
        proc = await asyncio.create_subprocess_exec(
            args.tezz, args.model, str(trace), str(args.concurrency), *tuning,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), args.requests / args.arrival_rate + 300)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    if proc.returncode:
        tail = stdout.decode(errors="replace").splitlines()[-6:]
        raise RuntimeError(f"TezzNative scheduler exited {proc.returncode}: {stderr.decode(errors='replace')} {tail}")
    admitted, finished, active = {}, {}, set()
    outputs, times = [[] for _ in rows], [[] for _ in rows]
    peak = 0
    summary = None
    cache = None
    interleaved = None
    graph = None
    workspace = None
    phases = None
    for line in stdout.decode("ascii").splitlines():
        kind, *fields = line.split()
        index, *values = map(int, fields)
        if kind == "summary" and summary is None:
            summary = [index, *values]
        elif kind == "prefix" and cache is None and len(values) == 3:
            cache = [index, *values]
        elif kind == "interleaved_prefill_chunks" and interleaved is None and not values:
            interleaved = index
        elif kind == "graph" and graph is None and len(values) == 1:
            graph = [index, values[0]]
        elif kind == "workspace" and workspace is None and not values and index >= 0:
            workspace = index
        elif kind == "phases" and phases is None and len(values) == 2:
            phases = [index, *values]
        elif kind == "admit" and 0 <= index < len(rows) and index not in admitted:
            admitted[index] = values[0]
            active.add(index)
            peak = max(peak, len(active))
        elif kind == "token" and index in active:
            token, timestamp = values
            outputs[index].append(token)
            times[index].append(timestamp)
        elif kind == "done" and index in active and outputs[index] and values == [0, len(outputs[index])]:
            finished[index] = times[index][-1]
            active.remove(index)
        else:
            raise RuntimeError(f"Invalid scheduler output {line!r}")
    if (summary is None or len(summary) != 5 or active or len(finished) != len(rows)
            or summary[:2] != [len(rows), sum(map(len, outputs))] or peak > args.concurrency):
        raise RuntimeError("TezzNative scheduler returned an incomplete workload")
    if args.cuda_graph and (graph is None or graph[0] != summary[1] - len(rows)):
        raise RuntimeError("TezzNative skipped requested CUDA Graph decode steps")
    results = [
        request_metrics(i, row, outputs[i], [tick / 1e9 for tick in times[i]],
                        admitted[i] / 1e9, schedule[i] / 1e9)
        for i, row in enumerate(rows)
    ]
    return {
        **summarize(args, results, max(finished.values()) / 1e9, peak),
        "tezz_options": {
            "prefill_rows": args.prefill_rows, "prefill_chunks": args.prefill_chunks,
            "page_rows": 0 if args.cuda_graph else args.page_rows, "cuda_graph": args.cuda_graph,
            "prefix_bytes": args.prefix_bytes, "cuda_tensor_budget": args.cuda_tensor_budget,
            "cuda_vram_percent": args.cuda_vram_percent, "prefill_wave_ms": args.prefill_wave_ms,
        },
        "widest_decode_batch": summary[2], "scoped_host_peak_bytes": summary[3],
        "scoped_cuda_peak_bytes": summary[4],
        "prefix_hits": cache[0] if cache else 0, "prefix_rows": cache[1] if cache else 0,
        "interleaved_prefill_chunks": interleaved,
        "workspace_hits": workspace,
        "prefill_ns": phases[0] if phases else None, "decode_ns": phases[1] if phases else None,
        "effective_cuda_tensor_budget": phases[2] if phases else None,
        "graph_steps": graph[0] if graph else 0, "graph_setup_ns": graph[1] if graph else 0,
    }


async def run_requests(args, fixtures):
    workers = asyncio.Queue()
    active = 0
    peak_concurrency = 0
    async with AsyncExitStack() as resources:
        if args.engine == "vllm":
            backend = await resources.enter_async_context(vllm_worker(args.model, args.concurrency, args.gpu_memory_fraction))
        elif args.engine == "llama.cpp":
            backend = await resources.enter_async_context(llama_worker(args))
        for i in range(args.concurrency):
            if args.engine == "tezz":
                backend = await resources.enter_async_context(tezz_worker(args.tezz, args.model))
            # The llama.cpp server already warms its CUDA backend at startup.
            # Prefix-cache trials begin measurement with empty prompt slots.
            if not (args.engine == "llama.cpp" and args.llama_prefix):
                first = fixtures[i % len(fixtures)]
                warmup = [token async for token in backend(first["prompt_ids"], len(first["tokens"]), -1 - i)]
                if warmup != first["tokens"]:
                    raise RuntimeError(f"{args.engine} warmup produced different tokens for {first['prompt']!r}")
            workers.put_nowait(backend)

        async def request(index, arrival):
            nonlocal active, peak_concurrency
            await asyncio.sleep(max(0, arrival - time.monotonic()))
            row = fixtures[index % len(fixtures)]
            backend = await workers.get()
            start = time.monotonic()
            active += 1
            peak_concurrency = max(peak_concurrency, active)
            tokens, arrivals = [], []
            try:
                async for token in backend(row["prompt_ids"], len(row["tokens"]), index):
                    tokens.append(token)
                    arrivals.append(time.monotonic())
            finally:
                active -= 1
                workers.put_nowait(backend)
            return request_metrics(index, row, tokens, arrivals, start, arrival)

        start = time.monotonic()
        results = await asyncio.wait_for(asyncio.gather(
            *(request(i, start + i / args.arrival_rate) for i in range(args.requests))
        ), timeout=args.requests / args.arrival_rate + 300)
        duration = max(row["finish"] for row in results) - start
        for row in results:
            row["finish"] -= start
        return summarize(args, results, duration, peak_concurrency)


async def run(args, fixtures):
    samples = []
    async with gpu_memory(samples):
        result = await (run_batched(args, fixtures) if args.engine == "tezz-batched" else run_requests(args, fixtures))
    baseline, capacity, _ = samples[0]
    peak = max(used for used, _, _ in samples)
    if peak - baseline > capacity * args.gpu_memory_fraction:
        raise RuntimeError(f"{args.engine} exceeded the declared GPU memory budget")
    return {
        **result, "gpu_memory_baseline_bytes": baseline, "gpu_memory_peak_bytes": peak,
        "gpu_memory_total_bytes": capacity, "peak_host_tree_rss_bytes": max(rss for _, _, rss in samples),
        "memory_samples": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=("tezz", "tezz-batched", "vllm", "llama.cpp"), required=True)
    parser.add_argument("--tezz")
    parser.add_argument("--llama-server")
    parser.add_argument("--server-subcommand", action="store_true")
    parser.add_argument("--llama-flash", choices=("auto", "off"), default="auto")
    parser.add_argument("--llama-prefix", action="store_true")
    parser.add_argument("--model", required=True)
    parser.add_argument("--tokens", type=Path, required=True, help="decoder-trained-raw.json from the llama.cpp comparison")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--requests", type=int, default=120)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--arrival-rate", type=float, default=12)
    parser.add_argument("--gpu-memory-fraction", type=float, default=0.15)
    parser.add_argument("--context", type=int, default=128)
    parser.add_argument("--prefill-rows", type=int, default=0)
    parser.add_argument("--prefill-chunks", type=int, default=0)
    parser.add_argument("--page-rows", type=int, default=16)
    parser.add_argument("--cuda-graph", action="store_true")
    parser.add_argument("--prefix-bytes", type=int, default=0)
    parser.add_argument("--cuda-tensor-budget", type=int, default=2 * 1024**2)
    parser.add_argument("--cuda-vram-percent", type=int, default=0)
    parser.add_argument("--prefill-wave-ms", type=int, default=0)
    args = parser.parse_args()
    if args.engine in ("tezz", "tezz-batched") and not args.tezz:
        parser.error("--tezz is required for TezzNative")
    if args.engine == "llama.cpp" and not args.llama_server:
        parser.error("--llama-server is required for llama.cpp")
    if args.cuda_graph and (args.engine != "tezz-batched" or args.prefix_bytes != 0 or args.page_rows != 16):
        parser.error("CUDA Graph serving requires tezz-batched with contiguous caches and prefix reuse disabled")
    if (min(args.requests, args.concurrency, args.arrival_rate) <= 0
            or not math.isfinite(args.arrival_rate) or not 0 < args.gpu_memory_fraction < 1):
        parser.error("request counts, arrival rate, concurrency, and memory fraction must be valid")
    if not 4 <= args.context <= 32768 or (args.engine in ("tezz", "vllm") and args.context != 128):
        parser.error("invalid context for the selected engine")
    if (not 0 <= args.prefill_rows <= 256 or not 0 <= args.prefill_chunks <= 32
            or not 1 <= args.page_rows <= 256 or args.prefix_bytes < 0
            or not 0 <= args.cuda_vram_percent <= 95 or not 0 <= args.prefill_wave_ms <= 1000
            or (args.cuda_tensor_budget < 1 and not (args.cuda_tensor_budget == -1 and args.cuda_vram_percent))
            or (args.prefill_wave_ms and not args.prefill_chunks)):
        parser.error("invalid TezzNative prefill or memory setting")
    if (args.cuda_vram_percent or args.prefill_wave_ms) and args.engine != "tezz-batched":
        parser.error("VRAM target and prefill wave settings require tezz-batched")
    fixture = args.tokens.read_bytes()
    args.fixture_sha256 = hashlib.sha256(fixture).hexdigest()
    record = json.loads(fixture)
    fixtures = [row for row in record["samples"] if row["engine"] == "llama.cpp"
                and row["iteration"] == 1 and row["output_count"] == 32]
    if not fixtures:
        parser.error("no reference token sequences in the comparison file")
    if any(not row["prompt_ids"] or len(row["prompt_ids"]) + len(row["tokens"]) > args.context
           or len(row["tokens"]) != 32 for row in fixtures):
        parser.error("reference rows exceed the configured context or lack 32 output tokens")
    if args.engine == "tezz-batched" and (args.requests > 4096 or args.concurrency > 32
            or (args.requests - 1) / args.arrival_rate > 3600):
        parser.error("TezzNative trace supports up to 4096 requests, 32 active requests, and one hour of arrivals")
    if args.engine == "tezz-batched" and sum(len(fixtures[i % len(fixtures)]["prompt_ids"])
                                             for i in range(args.requests)) > 16777216:
        parser.error("TezzNative trace supports up to 16,777,216 input tokens in one file")
    result = asyncio.run(run(args, fixtures))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
