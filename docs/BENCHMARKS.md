# TezzNative Benchmarks

TezzNative benchmarks are evidence, not advertising. A performance claim should
only be published with the source fixture, exact command, generated CSV, and
run metadata.

## Current Public Workloads

| Workload | Category | What It Measures | TezzNative Modes |
| --- | --- | --- | --- |
| `startup` | Startup time | Process launch plus minimal program startup | check, bytecode, native |
| `sum_loop` | Numeric loop | Integer loop lowering and arithmetic throughput | check, bytecode, native |
| `string_scan` | String processing | Byte scanning, nested loops, and integer accumulation | check, bytecode, native |
| `file_io` | File read/write | Binary file write, size check, readback, byte accumulation, cleanup | check, bytecode, native |
| `llm_core_matmul` | Matrix math / LLM core | CPU f32 API-shape matmul fixture plus tiny decoder sanity; records latency, memory, binary size, exit code, and output hash through the normal harness | check, bytecode, native |
| `llm_decoder` | Decoder | Seeded CPU f64 decoder with prompt prefill, cached attention, and greedy token generation at two prompt and output lengths | check, bytecode, native |
| `llm_device_decoder` | Decoder | Matched CPU and CUDA FP32 generation with resident weights, KV cache, and reusable scratch | check, bytecode, native, native CUDA |
| `dense_classifier` | Training | Seeded FP32 8 → 16 → 4 classifier, minibatch SGD, held-out validation, and optional weight export and reload | check, bytecode, native, native CUDA |
| `cnn_classifier` | Training | Seeded FP32 convolution, ReLU, max pooling, and linear classifier on noisy 8 × 8 images, with held-out validation and weight export | check, bytecode, native, native CUDA |

The same workload names are mirrored where practical under `benchmarks/python`,
`benchmarks/c`, `benchmarks/node`, `benchmarks/go`, and `benchmarks/rust`.
Those language toolchains are optional: missing tools are reported as skipped,
not as results.

## Not Claimed Yet

These categories stay out of performance claims until source-visible fixtures
and platform gates exist:

| Category | Status |
| --- | --- |
| JSON parsing | Waiting for a stable JSON module or first-party package fixture. |
| HTTP server throughput | Waiting for a dedicated local load-driver and stable server fixture. |
| Matrix math | CPU fallback fixture exists; no accelerated backend performance claim yet. |
| GPU/NPU/LLM | Experimental only; fallback results must never be labeled as hardware acceleration. |

## Result Files

PowerShell writes:

- `benchmarks/results/latest.csv`
- `benchmarks/results/latest.metadata.json`

The POSIX runner writes:

- `benchmarks/results/latest-linux.csv`
- `benchmarks/results/latest-linux.metadata.json`

CSV rows use schema `tezznative.benchmark-result.v1` and include:

- OS, architecture, processor count.
- benchmark name and category.
- language, mode, phase, and iteration.
- elapsed milliseconds.
- peak working set bytes where the host exposes it.
- binary size for compiled artifacts.
- exit code, timeout status, command, and output hash.

Metadata files use schema `tezznative.benchmark-run.v1` and record the compiler
path, iteration count, run mode, timeout, and host details.

## Commands

Check TezzNative benchmark fixtures only:

```powershell
powershell -ExecutionPolicy Bypass -File .\benchmarks\run.ps1 -CheckOnly
```

Run TezzNative bytecode/native measurements:

```powershell
powershell -ExecutionPolicy Bypass -File .\benchmarks\run.ps1
```

Include optional Python, C, Node.js, Go, and Rust comparisons:

```powershell
powershell -ExecutionPolicy Bypass -File .\benchmarks\run.ps1 -IncludeExternal
```

On Linux or WSL:

```bash
bash benchmarks/run.sh ./TEZZC/tezzc-linux-x64 --iterations 3 --include-external
```

For CI fixture validation:

```bash
bash benchmarks/run.sh ./TEZZC/tezzc-linux-x64 --check-only
```

### CPU decoder timing

Use the current compiler and SDK. The harness measures the complete process and
hashes the output. Pass `--timing` directly for model initialization, prompt
prefill, first-token latency, and individual decode times in nanoseconds. The
fixture reports the model slab size, which includes its weights and KV cache.

```powershell
$env:TEZZ_SDK_ROOT = (Resolve-Path TEZZ).Path
tezzc run benchmarks/tezz/llm_decoder.tn --bc -- --timing
tezzc buildexe benchmarks/tezz/llm_decoder.tn build/llm_decoder.exe --verify
./build/llm_decoder.exe --timing
```

This fixture uses synthetic weights and fixed token IDs. It measures CPU
execution and provides reproducible token hashes for bytecode and native builds.

### Matched FP32 decoder

The same seeded GPT-style decoder and greedy token sequence run on CPU and
CUDA. The default model has width 24, four attention heads, two layers, and
a 32-token context. The wider model has width 128, the same heads and layers,
and a 128-token context. Its 32 input tokens and 96 generated tokens fill the
context. The benchmark measures prefill, time to first token, and each
subsequent token. Model initialization is timed separately. On CUDA, each
sampled step returns one 32-bit token ID to the host.

```powershell
$env:TEZZ_SDK_ROOT = (Resolve-Path TEZZ).Path
tezzc buildexe benchmarks/tezz/llm_device_decoder.tn build/llm_device_decoder.exe --verify
./build/llm_device_decoder.exe --timing
./build/llm_device_decoder.exe --cuda --timing
./build/llm_device_decoder.exe --wide --timing
./build/llm_device_decoder.exe --cuda --wide --timing
./build/llm_device_decoder.exe --cuda --wide --timing --chunked
./build/llm_device_decoder.exe --cuda --wide --timing --chunked --serial-prefill
python benchmarks/references/llm_device_decoder.py --wide
```

Use matched SDK and native kernel libraries. The executable needs the CPU
kernel library. Enable CUDA by building and staging the CUDA library and its
dependencies as described below. The reference uses PyTorch SDPA and the
same initialization, prompts, and output lengths on one CPU thread.
[PyTorch attention reference](https://docs.pytorch.org/docs/stable/generated/torch.nn.functional.scaled_dot_product_attention.html)

This synthetic model checks backend parity and measures runtime overhead.
A same-model comparison of trained Llama weights and tokenizers requires
the separate llama.cpp benchmark from the plan.

For a decoder optimization A/B test, build each revision with its matching
SDK and kernel libraries, then alternate the executables with
`--wide --timing` on the same device. Use `--cuda` on both runs for the GPU
comparison. Check that all runs produce hash `1904041415` for the wider
request. For sustained tokens per second, divide the 95 measured decode
steps by their total time in seconds. The separate first-token timing
includes prefill and starts after model initialization.
[Bottlenecks and measured results](TENSOR_NN_IMPLEMENTATION_PLAN.md#why-decoder-throughput-was-low)

Pass `--chunked` to measure bulk greedy generation. It prints total
`chunked_decode_ns` for the 95 steps after the first token. Per-token
latency percentiles are available in the default streaming mode.

Compare the two `--chunked` CUDA commands to measure prefill on the same
build. Remove `--cuda` from both commands to compare the CPU modes.
Prompt batching is enabled by default for eligible prompts.
`--serial-prefill` uses one decoder step per prompt token. The `prefill_ns`
interval includes completion of prefill and the first workspace allocation
when applicable. The output reports that workspace in
`prefill_workspace_bytes` separately from the model slab.
[CUDA prefill results](TENSOR_NN_IMPLEMENTATION_PLAN.md#batched-prompt-prefill) · [CPU prefill results](TENSOR_NN_IMPLEMENTATION_PLAN.md#cpu-projection-tiling-and-batched-prefill)

### CUDA prefill profiling and VRAM targets

Build `TEZZ/examples/generate.tn` with the matching compiler and CUDA
runtime. Use a tokenizer-bearing `.tnmodel` and a fixed prompt. On PowerShell,
enable the fast attention kernel and select the contiguous prefill path.

```powershell
tezzc buildexe TEZZ/examples/generate.tn build/generate.exe --verify
$env:TEZZ_CUDA_FAST_ATTENTION = '1'
./build/generate.exe MODEL.tnmodel cuda 32 "Your prompt" --cuda-prefill-attention 1 --prefill-rows 128 --cuda-vram-percent 95 --ids 1 --stats 1 --profile-prefill 1
```

The stage profile synchronizes CUDA at the timing boundaries. Use a separate
run without `--profile-prefill` for first-token and decode comparisons. The
contiguous fast path uses the paged kernel for supported FP32 and FP16 caches
that fit in one page of up to 2,048 tokens. Unsupported caches use the existing
attention path. `compare_offline_decoders.py` accepts `--tezz-fast-prefill` and
`--tezz-vram-percent 95` for the candidate and requires matching token IDs.

The dense generator still defaults to 256 rows on CUDA without an explicit
byte limit. The generation API accepts up to 1,024 prompt rows per chunk.
Use smaller chunks to limit peak workspace. A paged KV cache still stops
each chunk at the page boundary.

### Q8 integer prefill on CUDA

Build the GPU runtime for SM 80 or later. For aligned output-row Q8 weights,
at least 64 prompt rows and both matrix dimensions at least 128, the optional
path quantizes 32 activations at a time. It accumulates signed integer dot
products on Tensor Cores and rescales each block into FP32. A panel with
unrepresentable activations falls back to FP32. Unsupported shapes retain
the previous dispatch. Run each profile in a new process.

| Environment variable | Mixed | Integer | Compact |
| --- | --- | --- | --- |
| `TEZZ_CUDA_FAST_ATTENTION` | 1 | 1 | 1 |
| `TEZZ_CUDA_Q8_FP16` | 1 | 1 | 1 |
| `TEZZ_CUDA_Q8_MIXED` | 1 | 1 | 1 |
| `TEZZ_CUDA_Q8_INT8` | 0 | 1 | 1 |
| `TEZZ_CUDA_Q8_MMA` | 0 | 1 | fp16-scale |
| `NVIDIA_TF32_OVERRIDE` | 0 | 0 | 0 |

For a reproducible sweep, select one preset for all prompts. Use `mixed`,
`integer` or `compact` for the Qwen2.5 comparison and `mixed-mma` for Qwen3.
The benchmark sets the environment and cache format in its own process.

```powershell
$long = (' blue' * 761) + ' The capital of France is'
python benchmarks/references/compare_moe.py --generate ./generate.exe --llama-server ./llama-server.exe --model ./qwen.gguf --archive ./qwen.tnmodel --device cuda --threads 6 --context 1024 --tokens 32 --runs 4 --stream --reference-flash-attention --require-cuda-graph --cuda-q8-profile compact --prompt $long
```

The compact profile rounds representable activation scales to FP16 and uses
`--kv-fp16 1` in `generate`. For `compare_moe.py`, use `--kv-fp16` without
a value. The llama.cpp comparison keeps its historical FP32 KV cache.
Use `--prefill-rows 1024` for the Qwen sweep. The Qwen3 trial uses mixed
decoding with integer prefill (`TEZZ_CUDA_Q8_MMA=1`). Compare generated
IDs before comparing speed. See the [decoder trials](LOCAL_AI_VERIFICATION.md#extended-q8-verification).

For kernel-level timing, use `--trace-prefill 1` in place of `--profile-prefill 1`.
The CUDA capture range covers initial KV allocation through selection of the
first generated token. It excludes model loading and subsequent decoding.
[NVIDIA Nsight Systems capture and statistics](https://docs.nvidia.com/nsight-systems/UserGuide/index.html)

```powershell
nsys profile --trace=cuda --sample=none --capture-range=cudaProfilerApi --capture-range-end=stop -o build/prefill ./build/generate.exe MODEL.tnmodel cuda 32 "Your prompt" --cuda-prefill-attention 1 --prefill-rows 128 --cuda-vram-percent 95 --trace-prefill 1
nsys stats --report cuda_gpu_kern_sum --format csv --output - build/prefill.nsys-rep
```

`--cuda-vram-percent 95` computes the additional tracked CUDA tensor budget
from the selected device's free and total bytes after model load. An explicit
`--cuda-bytes` limit can lower it. The serving harness enables the same target
with `--cuda-vram-percent 95 --cuda-tensor-budget -1`. Allocations are demand
driven. Driver allocations and changes in memory use by other processes can
change device-wide usage after the snapshot. The serving report records both
the scoped tensor peak and sampled device-wide peak.

### Trained FP32 decoder

The trained comparison uses the published stories260K model, two fixed
prompts, greedy sampling, and FP32 weights and KV cache. It compares 32 new
tokens and the maximum output within a 128-token prompt-plus-generation
budget. The driver verifies the model digest and exact token IDs before
writing timing samples. llama.cpp tokenizes the prompt once for each test case
and supplies those same token IDs to TezzNative.
[Pinned GGUF](https://huggingface.co/ggml-org/tiny-llamas/blob/def3e2dd70df35ecbf6403ea347de4c5977220c1/stories260K.gguf)
· [Pinned llama.cpp](https://github.com/ggml-org/llama.cpp/tree/4c0ad42e6886b748ca8f5892f59312b65076de2e)

On Linux, build the pinned llama.cpp library and the TezzNative benchmark,
then give both executables the same model file. The SDK CPU library must be
available to the TezzNative executable.

```bash
cmake -S llama.cpp -B llama.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_OPENMP=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_SERVER=OFF -DLLAMA_BUILD_COMMON=OFF
cmake --build llama.cpp/build --target llama --parallel
g++ -O2 -std=c++17 -Illama.cpp/include -Illama.cpp/ggml/include benchmarks/references/llama_stories260k.cpp -Lllama.cpp/build/bin -Wl,-rpath,"$PWD/llama.cpp/build/bin" -lllama -lggml -o build/llama-reference
tezzc buildexe benchmarks/references/llama_stories260k.tn build/llama-stories260k --verify
python3 benchmarks/references/compare_stories260k.py --model stories260K.gguf --tezz build/llama-stories260k --reference build/llama-reference --out build/decoder-reference --iterations 31
```

For the RTX 3060 lane, build both runtimes with CUDA targeting SM 8.6.
Build `benchmarks/references/llama_stories260k_cuda.tn` with TEZZC and pass
its executable using `--tezz-cuda`. Use a CUDA-enabled build of the same
llama.cpp reference. The driver alternates the execution order and records
per-token timings, cold process duration, and host memory for each run.
Tokenization is performed outside the inference timings. Peak live device
allocations and launch gaps come from Nsight Systems traces.

For offline decoder changes, pass `--tezz-baseline` to
`benchmarks/references/compare_offline_decoders.py`. It rotates the previous
build, candidate build, and llama.cpp through the same prompt, weights, and
device. The report separates first-token latency from generation throughput
and only includes timings for prompts whose token IDs agree across all runs.

Run the sustained benchmark with the same prompt IDs and expected outputs
from `decoder-trained-raw.json`. TezzNative retains one model and cache per
worker. vLLM uses one engine and four concurrent streams. Export the pinned
GGUF to a local Safetensors fixture for vLLM using `export_stories260k_hf.py`
with `gguf`, PyTorch, and `safetensors` installed. The export permutes the
Q and K projection rows to preserve the model's RoPE convention.
The verified vLLM lane uses vLLM 0.10.2, Torch 2.8.0+cu128,
Transformers 4.55.4, and eager FlexAttention. Eager execution handles the
fixture's eight-channel heads. The benchmark gives vLLM a 2 MiB KV cache
and verifies both engines within the same measured GPU memory budget.

```text
python benchmarks/references/compare_stories260k_serving.py --engine tezz --tezz build/llama-stories260k-cuda --model stories260K.gguf --tokens build/decoder-reference/decoder-trained-raw.json --out build/serving-tezz.json
python benchmarks/references/export_stories260k_hf.py stories260K.gguf build/stories260k-hf
python benchmarks/references/compare_stories260k_serving.py --engine vllm --model build/stories260k-hf --tokens build/decoder-reference/decoder-trained-raw.json --out build/serving-vllm.json
```

Both serving commands use `psutil` and default to 120 requests, four concurrent streams, and
12 requests per second. They validate every streamed token, include queueing
in first-token latency, and check sampled GPU memory against the configured
fraction of device capacity. Peak host memory is the sampled sum of resident
sets across the benchmark process tree. Record the OS and runtime for each lane.
For the higher-load comparison, pass `--requests 480 --arrival-rate 80`
to both commands and choose separate result files.

### Dense classifier training

Run the dense and CNN fixtures together with the same host and device
settings. Build the two TezzNative executables into one directory and the
LibTorch references into another. Use a CUDA-enabled PyTorch and LibTorch
build with the same framework version for a CUDA comparison. The report keeps
cold process time, peak host memory, validation latency, time to target,
transfer time, and trained-weight comparison results. The Windows PyTorch
lane uses `psutil` to include the Python worker started by the virtual
environment launcher in its sampled peak host memory.

```text
python benchmarks/references/compare_classifiers.py --tezz-dir build/tezz-runs --libtorch-dir build/libtorch-runs --out build/training-reference --iterations 15
```

Add `--cuda` to measure both CPU and CUDA and cross-check CUDA exports in a
fresh TezzNative CPU process. PyTorch checks trained parameters to a maximum
absolute difference of `2e-6`. The LibTorch and PyTorch CUDA allocator
counters describe framework-owned allocations and reserved pools.

The harness runs the CPU fixture by default. The native executable also
accepts `--cuda` for CUDA device 0. All runs use the same 32-sample batch size,
generated inputs, FP32 initialization, SGD learning rate of 0.5, and held-out
target of 32 correct predictions and cross-entropy at or below 0.20.

```powershell
$env:TEZZ_SDK_ROOT = (Resolve-Path TEZZ).Path
tezzc buildexe benchmarks/tezz/dense_classifier.tn build/dense_classifier.exe --verify
./build/dense_classifier.exe --timing --export build/classifier-cpu.safetensors
./build/dense_classifier.exe --cuda --timing --export build/classifier-cuda.safetensors
./build/dense_classifier.exe --eval build/classifier-cuda.safetensors
```

The CUDA run requires the SDK's CUDA DLL or shared library beside the executable
or on the runtime's library search path. The CPU runner can evaluate either
export using its compiled classifier graph and the four named weight tensors.
The fixture reads the schema it wrote and requires a little-endian host.
[Safetensors format](https://github.com/safetensors/safetensors#format)

`--timing` records per-step time including host batch generation and GPU
completion, host-to-device batch upload time on CUDA, validation latency, and
time to the target including validation after each update. Export and runtime
initialization are outside the time-to-target interval. Run the same executable
at least three times per placement and keep the raw samples.

Run the matching Python reference from an environment with PyTorch. Comparing
exports also requires the `safetensors` Python package. The reference checks all
212 trained parameters and evaluates the loaded weights.

```powershell
python benchmarks/references/dense_classifier.py --device cpu --compare-export build/classifier-cpu.safetensors
python benchmarks/references/dense_classifier.py --eval build/classifier-cuda.safetensors
```

Build the LibTorch CPU reference from a Release distribution or the libraries
included with a compatible Python PyTorch install.

```powershell
$torchPrefix = python -c 'import torch; print(torch.utils.cmake_prefix_path)'
cmake -S benchmarks/references -B build/bench-libtorch "-DCMAKE_PREFIX_PATH=$torchPrefix" -DCMAKE_BUILD_TYPE=Release
cmake --build build/bench-libtorch --config Release
```

Run `dense_classifier_libtorch` or `cnn_classifier_libtorch` from the resulting
build directory, or its `Release` subdirectory with a multi-configuration generator.
[LibTorch build instructions](https://docs.pytorch.org/cppdocs/installing.html)

### CNN classifier training

The CNN takes a batch of 16 single-channel 8 × 8 images. Four padded 3 × 3
filters feed ReLU and 2 × 2 max pooling. A linear layer uses the 64 pooled
features to classify the stroke as left, right, top, or bottom. Training
generates each batch on the host and uses FP32 SGD at a rate of 0.25. The
validation gate requires all 16 held-out images to be classified correctly and
cross-entropy at or below 0.05.

```powershell
$env:TEZZ_SDK_ROOT = (Resolve-Path TEZZ).Path
tezzc buildexe benchmarks/tezz/cnn_classifier.tn build/cnn_classifier.exe --verify
./build/cnn_classifier.exe --timing --export build/cnn-cpu.safetensors
./build/cnn_classifier.exe --cuda --timing --export build/cnn-cuda.safetensors
./build/cnn_classifier.exe --eval build/cnn-cuda.safetensors
python benchmarks/references/cnn_classifier.py --compare-export build/cnn-cuda.safetensors
```

The CNN uses the same timing intervals, CUDA runtime setup, and fixed-schema
Safetensors export as the dense classifier. Its four tensors contain 300
parameters. The PyTorch reference evaluates the export on CPU and checks each
parameter against its independently trained result. Use the LibTorch target
above for the C++ CPU baseline.

### CUDA training profiles

Capture a separate full-process trace with Nsight Systems, beginning before
the executable starts. The summary reports peak live device and array
allocations, allocations outstanding at exit, CUDA API calls, kernel time,
and transfer bytes. Context and driver memory are outside the traced device
allocation metric. Use an unprofiled run for time-to-target measurements.
[Nsight Systems allocation tracing](https://docs.nvidia.com/nsight-systems/UserGuide/index.html#cuda-gpu-memory-allocation-graph)

```powershell
nsys profile --trace=cuda --sample=none --cuda-memory-usage=true --export=sqlite -o build/cnn-cuda-train ./build/cnn_classifier.exe --cuda
python benchmarks/cuda/summarize_cuda_profile.py build/cnn-cuda-train.sqlite
compute-sanitizer --tool memcheck --leak-check full --error-exitcode 51 ./build/cnn_classifier.exe --cuda
```

Use `llm_device_decoder.exe --cuda --wide` to capture the 128-token inference
trace with the same collection flags.

### RTX 3060 typed matrix benchmark

Configure the CUDA build with `-DTN_BUILD_CUDA_NATIVE=ON`. Enable
`-DTN_CUDA_CUBLASLT=ON` and `-DTN_CUDA_CUBLAS=ON` independently.
Keep the CUDA runtime and any enabled libraries available to the loader.
Disable both library options for the native CUDA baseline. The CPU-only
build uses `-DTN_BUILD_CUDA_NATIVE=OFF`.

For eligible operations, cuBLASLt tries zero-workspace candidates in
heuristic order. Forward cuBLASLt dispatch needs matching FP16 or BF16
inputs, FP32 output, a unit column stride, aligned row pitches and
addresses, and no fused bias. All dimensions must be multiples of 16 and
at least 512. Backward has minimum dimensions of 128 rows, 64 inner
elements, and 128 columns. Some mixed backward cases use a conversion
buffer capped at 4 MiB.

cuBLAS handles eligible same-type FP32, FP16, and BF16 products with
FP32 output, including padded row pitches and partial tiles. Its
minimum work is 4,194,304 multiply-add pairs, with at least 64 along
each dimension. Native kernels handle smaller or unsupported products,
column-stepped views, and fused bias. This preserves the wider layouts
without a copy solely for BLAS dispatch.

`benchmarks/cuda/gemm_dispatch.py` runs the same workloads against the
three Windows CUDA builds. Its CSV reports median wall time per launch
from synchronized batches of 40 launches across nine rotating trials.
The benchmark checks three output positions against a
scalar reference before timing each build.

`benchmarks/cuda/blaslt_candidates.cu` benchmarks the runtime's
zero-workspace heuristic candidates directly with CUDA events. Build it
in the CUDA developer shell with `-arch=sm_86 -std=c++17 -I TEZZC/lib
-DTN_CUDA_CUBLASLT=1 -DTN_NATIVE_X64_ABI=1` and link cuBLASLt. On
Windows use `-Xcompiler=/Zc:preprocessor`. Its CSV includes the heuristic
rank, cuBLASLt algorithm ID, correctness status, and median GPU time.

From an x64 developer shell with the CUDA toolkit, compile the Windows
benchmark and run it once against each build's CUDA DLL. Pass the absolute
DLL paths.

```powershell
nvcc -O2 -arch=sm_86 -I TEZZC/include benchmarks/cuda/typed_gemm.cu -lcublas -o typed_gemm.exe
./typed_gemm.exe C:/path/to/native/tzgpu.dll
./typed_gemm.exe C:/path/to/cublaslt/tzgpu.dll
./typed_gemm.exe --backward C:/path/to/native/tzgpu.dll C:/path/to/cublaslt/tzgpu.dll
```

The benchmark compares resident FP16 inputs and FP32 results across three
square sizes. It includes sampled scalar references and rectangular BF16
checks for contiguous and padded inputs. The measurements cover the matrix
operation and report wall and CUDA-event latency per call.

The backward mode compares two CUDA DLLs and a cuBLAS FP32 reference in
one process. It checks both transpose directions with a seeded output and
nonzero `alpha` and `beta`. It reports per-trial and median timings for
aligned and partial shapes, including a nontransposed control.

The backward layout benchmark covers padded FP32, matching FP16 and BF16,
and mixed FP32/reduced-precision gradients. It also measures interleaved
inputs as a native-kernel control. Use an x64 Python interpreter with the
CUDA toolkit and pass absolute DLL paths.

```powershell
python benchmarks/cuda/backward_layouts.py --cuda-root "C:/path/to/CUDA" --baseline "C:/path/to/baseline/tzgpu.dll" --optimized "C:/path/to/optimized/tzgpu.dll"
```

The CSV reports wall and CUDA-event timing per call. Both libraries use
resident input buffers and accumulate into a seeded FP32 output.

## Publishing Rule

Before publishing benchmark numbers:

1. Run at least three iterations.
2. Include the generated CSV and metadata.
3. State OS, CPU, compiler path, and toolchain versions when available.
4. Keep bytecode and native TezzNative results separate.
5. Include losing or incomplete results instead of filtering them out.
6. Label skipped optional tools as skipped, not slower or faster.
