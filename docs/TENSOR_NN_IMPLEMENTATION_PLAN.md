# TezzNative Tensor and NN implementation plan

## Goal

Build and train useful neural networks within a declared hardware budget, then run the exported model offline on supported CPUs and GPUs. Train on the CPU, on a supported GPU, or on both concurrently when sharing the work speeds up training. TezzNative should use its compiler-visible tensor shapes to catch model wiring errors, plan memory use, and compile the same model for different devices. CPU-only execution keeps models accessible, and GPU acceleration increases token throughput and supports longer generations when the model and memory budget allow it.

The first competitive targets are small-batch inference and training on ordinary hardware and sustained token generation on a compatible GPU. Use PyTorch and LibTorch as training baselines, llama.cpp for single-user local generation, and vLLM for concurrent serving. Publish wins by workload and metric. Measure output tokens per second and the longest verified output within the same memory budget as separate results.

This roadmap expands the Tensor and ML work in the core language plan. TEZZC remains C-based. Tensor semantics, lowering, memory ownership, and device dispatch belong in the compiler and runtime. The NN SDK builds on those typed tensors and existing kernels. [Core language phases](CORE_LANGUAGE_REMAINING_PHASES.md#tensor-and-machine-learning-work-before-phase-7) · [Typed tensor contract](TEZZC_TENSOR_CORE.md)

## Starting point

| Area | Available today | Work to close |
| --- | --- | --- |
| Tensor types | Fixed arrays and `Tensor<dtype, rank>` with optional fixed axes, shared strided CPU/CUDA views, and four floating-point dtypes. | Add integer and boolean tensors for indices and masks, generalize shape and indexing coverage, and account for memory and layout costs. |
| NN building blocks | Typed linear, Conv2D, pooling, activations, normalization, attention and RoPE. SDK MLP, embedding lookup, dropout, BatchNorm, Conv1D, and transformer helpers have different coverage. | Provide one composable model API, connect layer state and gradients, and expand operator coverage behind that API. |
| Training | CPU/CUDA autograd for supported operations, SGD, momentum SGD and AdamW, plus SDK data and checkpoint helpers. | Add concurrent CPU–GPU training, memory-aware scheduling, reusable parameter groups, unified checkpoints and resume, and complete model-level training tests. |
| Deployment | Tensor, dense-model, and TezzMind checkpoint formats, with verified native execution for specific models. | Export a portable inference artifact and verify the same model on clean CPU-only systems and compatible GPU systems. |
| Performance | RTX 3060 FP16 GEMM with FP32 accumulation was roughly level with cuBLAS at 256 × 256, took about 1.24× as long at 512 × 512, and 3.28× as long at 1024 × 1024. | Add matched training, local generation, and serving baselines. Use their profiles to prioritize tensor kernels, graph optimizations, and memory layouts. |

The available verification records show 454 ARM64 bytecode regression passes, 68 CUDA checks, an RTX 3060 two-layer MLP gradient/update/loss pass, and a native TezzMind training-and-reload fixture. The cuBLAS numbers measure a single operation with resident buffers. Whole-model throughput, peak memory, and time to target quality need their own measurements. [GPU benchmark record](../build/verification/intel-release/tensor-readiness-summary.log) · [GPU benchmark repeats](../build/verification/intel-release/tensor-readiness-repeat.log) · [MLP verification](../build/verification/intel-release/nn-comparison-training.log) · [TezzMind fixture](../TEZZ/tests/conformance/native/tezzmind_trained_checkpoint_eval.tn)

## Developer workflow

1. Define a model once with typed inputs and outputs. The compiler verifies known dimensions, and the model API owns and exposes parameters and persistent buffers.
2. Choose automatic, CPU, GPU, or combined CPU–GPU training and set an execution budget. The profile specifies host memory, device memory when applicable, CPU threads, and permitted precision changes. In automatic mode, check supported operations and memory budgets, then use representative training steps to select the fastest eligible placement. Report the selected devices, memory estimate, and batch split before the full run. An explicit placement request reports any hardware, model, or budget incompatibility.
3. Train with the largest microbatch that fits the budget while preserving the requested effective batch size where the model permits it. Use accumulation, activation recomputation, or a smaller trainable parameter set where they meet the model’s quality and training semantics.
4. Save resumable training state. Export a separately versioned inference artifact with trained weights, input/output contracts, preprocessing, required operators, and any calibration metadata.
5. Deploy that artifact with the architecture-specific native runner. In automatic mode, select a compatible GPU when it supports the model and fits the request within the device budget. Select the CPU profile when no GPU qualifies and the request fits the host budget. Report the selected device and supported limits before starting. Both profiles run offline.
6. For text generation, set the maximum new-token count separately from the model’s context limit. Budget memory for the prompt and generated tokens together, stream tokens as they are produced, and release generation state on completion or cancellation.

## Phase 0 — Establish comparable baselines

**Status · Complete.** The exit checks passed. The verification matrix
covered Windows ARM64, ARM64 WSL, Intel Windows x64, Intel WSL x64, and
the RTX 3060. The evidence includes
180 matched training runs, 60 CPU export reloads, 584 trained decoder runs,
1,200 serving requests, and 77 CUDA device checks.
[Verification record](../build/verification/tensor-nn-phase0/closure/phase0-verified.json)

- Extend the existing benchmark harness with a dense classifier, a small CNN, and a small decoder or text model. Include at least one complete training fixture with a fixed validation target and an export-and-run fixture for each reference model.
- Record training reference implementations in PyTorch and LibTorch. Match inputs, initial weights, datasets, operators, effective batch size, precision, tolerances, thread limits, target quality, and checkpoint semantics. Report different algorithm or precision choices as separate configurations.
- Measure model and runtime size, cold startup, warm inference latency, throughput, peak process memory and GPU memory where relevant, and training time to the target validation metric. Report warm median and p95, and retain raw samples, commands, build versions, and device details.
- Establish matched CPU-only and GPU-only training baselines on the same Intel and RTX 3060 system. Include normal CPU data loading and preprocessing in the GPU baseline. Record end-to-end step time, host–device transfer time, and peak RAM and VRAM so the combined mode can be compared against the faster single-device run.
- Establish one end-to-end decoder benchmark early. Start with one request at a time on CPU and RTX 3060, using llama.cpp as the local generation baseline. Add a sustained request-load baseline against vLLM for serving, with matched arrival rates and concurrency. Match hardware, model weights, tokenizer, prompt and output token counts, decoding settings, and quality thresholds. Match quantization and precision where possible, and label distinct configurations in the results. Report prompt processing time, time to first token, sustained output tokens per second per stream and in aggregate, p95 inter-token latency, and peak host and device memory. Measure maximum verified output separately with the same prompt, context limit, and memory budget. [llama.cpp](https://github.com/ggml-org/llama.cpp) · [vLLM benchmark guide](https://docs.vllm.ai/en/latest/benchmarking/cli/)
- Profile full training steps and decoder runs with Nsight Systems to locate launch gaps, transfers, synchronization, and device idle time. Use Nsight Compute on the CUDA kernels that dominate runtime. Save profiler and hardware configuration with each result. [Nsight Systems](https://docs.nvidia.com/nsight-systems/UserGuide/) · [Nsight Compute](https://docs.nvidia.com/nsight-compute/NsightCompute/index.html)
- Set initial CPU lanes on Intel Windows x64 and WSL x64, and Snapdragon Windows ARM64. Use the RTX 3060 for CUDA checks. Record cross-build, emulated, and physical-device results distinctly. Use the existing platform matrix for supported x86 and Linux ARM64 verification modes.

**Exit check.** Reproduce correctness, latency, and memory baselines for the CPU classifier and CNN. Reproduce matched CPU and RTX 3060 training and decoder baselines, including comparable prompt and output lengths for generation. [Benchmark reporting](BENCHMARKS.md) · [Platform support](PLATFORM_SUPPORT.md) · [PyTorch NN reference](https://docs.pytorch.org/docs/stable/nn.html) · [LibTorch frontend](https://docs.pytorch.org/cppdocs/frontend.html)

## Phase 1 — Optimize the typed tensor core

**Status · Complete.** Phase 1 adds compiler-visible
`i32`, `i64`, and `bool` tensors, scalar and empty shapes, gather,
scatter, mask selection, transpose views, and stride-preserving
reshape views. The CPU and CUDA tapes record selection gradients and
save the index and mask values used by forward. Scatter uses the last
update at repeated indices. CPU Conv2D and max-pooling read strided
operands directly where appropriate. The runtime uses bounded packing
to keep SIMD effective for larger gradients. Native CUDA, cuBLAS, and
cuBLASLt cover different GEMM shapes. Eligible legacy device-resident
arithmetic, matrix products, activations, and attention use the typed
CUDA kernels. [Typed tensor contract](TEZZC_TENSOR_CORE.md)

CPU scratch storage is scoped to the operation. Reduced-precision
pooling reuses one FP32 plane across channels, and mixed-precision
conversion can share an aligned arena capped at 8 MiB. The Conv2D
packing policy caps temporary copies at 512 KiB for this dispatch
decision. Snapshot storage retained by autograd counts as live tensor
memory. Scratch arenas and library staging count as workspace,
independently of whole-process memory. Model-wide lifetime planning is
part of inference export in Phase 4.

The ARM64 allocation probe measured a large FP16 input gradient with a
column-stepped seed. The previous path allocated 526,431 temporary
bytes. The current path allocated only its result and descriptor during
the measured call. [Allocation measurement](../build/verification/tensor-nn-phase1/arm64-vision-workspace.csv)

On ARM64, NEON reached 4.77× the portable path for mixed 3×3 strided
Conv2D, 5.23× for mixed pointwise Conv2D, and 4.99× for strided FP32
Conv2D. Mixed stride-two and strided FP64 forward were within 4% of
the portable path on this run. The hybrid ARM64 gradient dispatch held
the measured FP16 input-gradient cases near their previous timings.
Strided bias gradients improved 1.92–3.27×. The FP64 weight-gradient
sample ran at 0.78× its previous rate. [NEON comparison](../build/verification/tensor-nn-phase1/arm64-neon-vs-portable.csv) · [Gradient timings](../build/verification/tensor-nn-phase1/arm64-vision-gradient-final.csv)

On the Intel Core i5-12400F, AVX2 reached 6.62× the portable path for
mixed 3×3 strided Conv2D, 9.69× for mixed pointwise Conv2D, and 6.79×
for strided FP32 Conv2D. The mixed stride-two and strided FP64 cases
were within 2% of the portable path. [AVX2 comparison](../build/verification/tensor-nn-phase1/intel-avx2-vs-portable.csv)

The CUDA fixture gates use string content comparison. The resulting
device runs exercised FP64 gradient seeding from native and bytecode
execution, including the corrected bytecode runtime binding.

On the RTX 3060, ten cuBLASLt candidate configurations passed the
zero-workspace check across FP16 and BF16 forward and FP16 input
and weight gradients. The two dense BF16 candidates measured
62.85 and 53.70 µs per launch. The runtime keeps heuristic order and
tries another supported candidate if a launch is rejected. [cuBLASLt candidate timings](../build/verification/tensor-nn-phase1/rtx3060-lt-candidates.csv)

| Verification | Checks passed |
| --- | ---: |
| Windows ARM64 CPU-only native and bytecode tensor suite | 210 |
| WSL ARM64 CPU-only native and bytecode tensor suite | 210 |
| WSL ARM64 portable C native and bytecode tensor-core suite | 130 |
| WSL ARM64 ASan and UBSan bytecode tensor-core suite | 77 |
| Windows Intel native and bytecode tensor-core suite | 130 |
| RTX 3060 with CUDA required | 15 fixtures in each execution mode |
| RTX 3060 independent CUDA device checks | 78, with every CUDA export exercised |
| RTX 3060 Compute Sanitizer for indexing, empty autograd, and vision views | 3, with zero reported errors and zero leaked device bytes |

The CPU-only builds verified that the tensor suite runs without a CUDA
backend. The vision tests include a finite-difference check on a
strided input and compare reduced-precision, pooling, and tape gradients
against known results. [ARM64 results](../build/verification/tensor-nn-phase1/arm64-release-checks/results.json) · [Intel results](../build/verification/tensor-nn-phase1/intel-core-results.json) · [CUDA results](../build/verification/tensor-nn-phase1/rtx3060-device-results.json)

The final RTX 3060 dispatch benchmark used identical inputs and the
same native entry point in the three CUDA builds. Times are median
wall-clock microseconds per launch. A library-enabled build uses the
native path when the operation falls outside its dispatch criteria.
[GEMM dispatch measurements](../build/verification/tensor-nn-phase1/rtx3060-gemm-dispatch.csv)

| Workload | Native CUDA | cuBLAS build | cuBLASLt build |
| --- | ---: | ---: | ---: |
| Small FP32 | 9.863 | 9.865 | 9.535 |
| Dense FP32 | 272.470 | 65.653 | 272.818 |
| Dense FP16 | 334.823 | 50.453 | 49.920 |
| Dense BF16 | 335.875 | 58.665 | 58.593 |
| Partial tile FP16 | 86.475 | 31.140 | 86.538 |
| Row-padded FP16 | 84.058 | 22.745 | 22.638 |
| Column-stepped FP16 | 44.388 | 44.645 | 44.580 |
| FP32 input gradient | 333.390 | 49.998 | 49.573 |
| Row-padded FP16 weight gradient | 247.193 | 23.410 | 23.200 |

- Improve CPU GEMM, convolution, attention, and reductions using tiled kernels and runtime SIMD dispatch to AVX2 on supported x64 CPUs and NEON on ARM64. Keep a portable C path. Profile contiguous and strided layouts, choose packing and tiling from measured break-even points, and bound workspace.
- Add cuBLASLt and cuBLAS through the optional CUDA backend while keeping TEZZC C-based and the CPU build independent of CUDA. Start with large dense GEMM on the RTX 3060, using Tensor Cores with FP16 or BF16 inputs and FP32 accumulation on verified paths. Compare cuBLASLt algorithms within the configured workspace limit. Keep native kernels for small, strided, or fused workloads where they measure faster and for valid configurations the library cannot cover. Compare dense, strided, partial-tile, and backward workloads before setting dispatch thresholds. [cuBLAS documentation](https://docs.nvidia.com/cuda/cublas/)
- Add scoped scratch buffers and reuse storage for tensors whose lifetimes can be proven to end. Preserve aliasing, view lifetimes, and autograd mutation semantics. Distinguish live tensor bytes, reserved allocator bytes, device workspace, and whole-process memory.
- Extend the type and shape contracts for integer indices, boolean masks, rank-zero and empty cases, gather/scatter, and more view operations. Specify promotion, overflow, broadcasting, indexing, and non-differentiable types before adding kernels. Expand legacy CUDA dispatch through the typed core where the contract matches.

**Exit check.** Reference and finite-difference tests cover shape errors, shared views, reduced precision, and gradients. Profile the SIMD and portable C paths on the target CPU architectures. The RTX 3060 report compares the selected library and native paths for large GEMM, small matrices, strided layouts, and backward workloads. Verify CPU-only execution from a build without the CUDA backend.

## Phase 2 — Build a unified NN model API

**Status · Complete.** The dense classifier and CNN train, evaluate, and export weights through the unified model API. The Phase 2 exit checks passed on Windows ARM64, the Intel i5-12400F, and the RTX 3060. The SDK suite also passed under WSL on ARM64.

**Implemented.** `nn.model` provides named parameters, persistent buffers, nested modules, sequential composition, tied weights, train/eval propagation, and staged device and precision conversion. `nn.training` provides cross-entropy and mean squared error, SGD with optional momentum, AdamW, per-group step decay, and global gradient clipping. Each step updates a tied parameter once. A failed supervised step restores dropout RNG and persistent forward state. `nn.checkpoint` stores typed model tensors, optimizer moments and groups, training mode, RNG, and caller-supplied dataset and loss-scaler progress. Loads validate the layout, names, tied aliases, tensor shapes, payload lengths, and checksum before replacing state.

**Verification.** The dense classifier reached 32/32 validation accuracy in 12 steps and the CNN reached 16/16 in 8 steps on both the Intel CPU and the RTX 3060. CUDA Safetensors export and reload reproduced the validation scores. Both unified NN regressions passed in native and bytecode mode on the Intel CPU and RTX 3060. They cover failed-step rollback, grouped and dilated convolution, repeated embedding indices, masked attention, BatchNorm statistics, and FP32, BF16, and FP16 training steps. Checkpoint resume reproduced the next predictions exactly on the same backend. The RTX 3060 checkpoint also resumed on the Intel CPU within `1e-5` for the tested predictions. The Windows ARM64 and WSL SDK runs each passed all 48 checks.

**Extensions complete.** Elman RNN, GRU, LSTM, bidirectional composition, Conv3D, and 1D, 2D, and 3D transposed convolution passed on the Intel CPU and RTX 3060 in native and bytecode mode. The recurrent tests check state carry and compare gradients with finite differences. The spatial tests check overlap, grouping, padding, stride, dilation, rank-five device transfers, and checkpoint integration. The Windows ARM64 run passed 52 SDK and 130 tensor-core checks. All eight NN checks passed in the final WSL run. Budgeted training, automatic loss scaling, and CPU–GPU work sharing belong to Phase 3.

- Add a composable module contract with named parameters, persistent buffers, submodules, parameter sharing, and sequential composition. Propagate train/eval mode and device/precision changes through the model. Preserve stable names and validate shared parameters on save and load.
- Build layers over typed kernels and migrate existing reference models through the same API. Start with linear, activations, Conv1D/2D, pooling, normalization, embedding, dropout, and attention blocks. Fill gaps in grouping, dilation, masks, embedding backward, and running statistics. Add recurrent layers and 3D or transposed convolutions as workload coverage expands.
- Provide well-defined losses, gradient clipping, optimizer parameter groups, and schedulers through common state. Cover CPU and CUDA backward for supported training layers. Publish an operator matrix for dtype, layout, placement, and gradient support.
- Add a common checkpoint contract for model state, optimizer moments, scheduler, gradient scaler when used, random state, and dataset progress. Verify resume within documented reproducibility rules. Validate archive lengths, shapes and versions before applying state.

**Exit check.** The same model API trains and evaluates the classifier and CNN on CPU. Tests cover nested model state, tied parameters, train/eval behavior, device transfer, and checkpoint resume. CUDA passes the corresponding supported model paths. [PyTorch module contract](https://docs.pytorch.org/docs/stable/generated/torch.nn.Module.html) · [LibTorch module example](https://docs.pytorch.org/cppdocs/frontend.html)

### Unified NN operator coverage

Floating inputs and outputs use owned FP32 SDK descriptors. The compiler bridge accepts ranks 1 through 8, and each layer defines its supported layouts. Set the model's compute precision and placement with `nn.model.place` on the root. Tied parameters move together with all their registered aliases.

| Module or loss | Layout | Compute and storage | Placement | Backward support |
| --- | --- | --- | --- | --- |
| Linear | Last dimension is input width. Weights are `[input, output]` and bias is `[output]` | FP32, BF16, FP16 | CPU, CUDA | Input, weight, bias |
| ReLU, GELU, sigmoid, softmax | Elementwise activations. Softmax uses the last axis | FP32, BF16, FP16 | CPU, CUDA | Input |
| Conv1D, Conv2D | NCL and NCHW. Grouped filters store input channels per group. Configurable padding, stride, groups, and dilation | FP32, BF16, FP16. Dilated paths accumulate in FP32 through tensor operations | CPU, CUDA | Input, weight, bias |
| Conv3D | NCDHW input. Weights are `[out_channels, in_channels/groups, kD, kH, kW]` | FP32, BF16, FP16 with FP32 accumulation | CPU, CUDA | Input, weight, bias |
| Transposed Conv1D, Conv2D, Conv3D | NCL, NCHW, and NCDHW. Weights start with `[in_channels, out_channels/groups]` followed by the spatial kernel axes | FP32, BF16, FP16 with FP32 accumulation | CPU, CUDA | Input, weight, bias |
| MaxPool2D, batch flatten | NCHW pooling. Flatten keeps the leading batch dimension | FP32, BF16, FP16 | CPU, CUDA | Input |
| LayerNorm, RMSNorm | Normalize the last axis | FP32, BF16, FP16 | CPU, CUDA | Input and affine parameters |
| BatchNorm | Channel axis 1 in NC, NCL, or NCHW | FP32, BF16, FP16. Running statistics and normalization math use FP32 | CPU, CUDA | Input and affine parameters in training mode |
| Embedding | Rank-one i32 token indices and a row-major table | FP32, BF16, FP16 table | CPU, CUDA | Table with accumulation for repeated indices |
| Dropout | Same shape as the input. Eval is identity | FP32, BF16, FP16. Seeded host mask shared by both backends | CPU, CUDA | Input |
| Projected attention | Rank 2–4 for native SDPA. Explicit byte masks apply to rank-two self-attention and can combine with a causal mask | FP32, BF16, FP16. Explicit masks use FP32 score math | CPU, CUDA | Input and projection parameters |
| Elman RNN, GRU, LSTM | `[batch, time, features]` input. Output is a full sequence or the final hidden state. Bidirectional composition concatenates the two outputs along the last axis | FP32, BF16, FP16 model precision with FP32 cell math and carried states | CPU, CUDA | Input, recurrent and input weights, biases, and supplied initial states |
| Cross-entropy, mean squared error | Rank-two scores and matching targets for cross-entropy. Matching prediction and target shapes for MSE | FP32 loss math at the model boundary | CPU, CUDA | Predictions |

Use `nn.model.rnn`, `gru`, or `lstm` with input and recurrent weights shaped `[features, gates*hidden]` and `[hidden, gates*hidden]`. The two biases each have length `gates*hidden`. GRU packs reset, update, and candidate gates and applies the reset after the hidden projection. LSTM packs input, forget, candidate, and output gates. `forward_recurrent` accepts optional hidden and cell states shaped `[batch, hidden]` and returns the output and final state. Pass the returned state into the next chunk or free it with `free_recurrent_output`. Reverse sequence outputs preserve input time order.

Create a spatial configuration with `nn.model.spatial_options` and set individual `padding`, `stride`, `dilation`, and `output_padding` entries for anisotropic filters. Axes follow the input's spatial order. The transposed output extent is `(input - 1) * stride - 2 * padding + dilation * (kernel - 1) + output_padding + 1`. The Conv3D and transposed layers compose typed matrix multiplication with spatial slices and scatter. Intermediate memory depends on the output size and active kernel taps.

Checkpoint resume requires an equivalent module tree and matching compute dtype. Choose the target device before loading. The archive's optimizer, dropout, and progress state can resume a completed step. Changing devices can change the order of floating-point operations.

## Phase 3 — Train on CPU and GPU within a hardware budget

**Status · Streamed TinyLlama fine-tuning, file-backed AdamW, and cross-host synchronized BatchNorm verified.** CPU, CUDA, and combined training cover synchronized BatchNorm, masked attention, and shared-layer activation recomputation across uneven microbatches. The six-block stories15M decoder passed QLoRA training, checkpoint resume, and standalone inference graph export. The earlier stories260K reference demonstrated a combined throughput win under a common CUDA tensor budget. The Phase 5 live tests verified synchronized BatchNorm at ranks two through five and ranked dropout across the RTX 3060 and GTX 1650 hosts.

**Implemented.**

- `nn.budget.train_cross_entropy` and `train_mean_squared_error` accumulate sample-weighted FP32 gradients across uneven microbatches, apply global clipping after unscaling, and commit one optimizer update per effective batch. Cross-entropy reduces over the leading dimensions and uses the last dimension for classes, including token logits shaped `[batch, sequence, vocabulary]`. A storage cap can trigger a smaller microbatch and a retry from the original weights, optimizer state, and dropout RNG. Ordinary independent microbatching rejects layers that require shared batch or sequence context.
- `nn.budget.estimate` separates parameter and buffer bytes, gradients, optimizer capacity and staging, activations, and workspace. The training report records measured peaks separately from these estimates. The memory limits cover additional tensor payloads allocated within the training step. Existing model and dataset buffers, process overhead, driver allocations, and backend library workspaces fall outside those limits.
- `nn.budget.with_cpu_threads` caps eligible internal CPU matrix worker teams at 1–32 threads, including the calling compute thread. The default is one thread, and the report records the peak used by those kernels. `nn.model.set_compute_precision` overrides the compute dtype of one supported layer while preserving the module's activation dtype and the parameter and optimizer state. Supported layers include affine, Conv2D, max pooling, LayerNorm, RMSNorm, ReLU, GELU, sigmoid, and softmax. Replicas preserve the policy and checkpoints validate it.
- Dynamic loss scaling rolls back non-finite losses, gradients, or staged updates. Overflow reduces the scale and leaves the optimizer step and sample cursor unchanged. The scale and growth counter can be persisted with `nn.checkpoint`.
- `nn.dataset` reads matching fixed-shape, row-major FP32 input and target files a microbatch at a time. Streamed training accepts an effective batch size, uses a shorter last batch at end of file, and advances `Progress.sample` only after a committed update. To resume, reopen the same data with the same example shapes. On CUDA, profiled training can keep the data on the host and upload individual microbatches.
- `nn.model.lora_linear` trains two low-rank matrices over a frozen affine layer. `nn.model.merge_lora` produces a standalone FP32 affine layer for inference. Tests check frozen weights, loss reduction, checkpoint resume, and agreement between adapted and merged predictions.
- `nn.hybrid` runs independent CPU and CUDA ranges concurrently on separate tapes. Uncapped runs coalesce peer gradients into transfers with a 1 MiB packing target. Capped runs use per-parameter staging. Input and target tensors can start on the host or on the selected CUDA device. Dropout consumes the same seeded mask stream as the single-device run.
- For shared layers, `nn.hybrid` differentiates transfers between the CPU and selected CUDA device. Multiple microbatches on each device contribute to the effective BatchNorm means and centered variances. Running statistics and the optimizer update commit once per effective batch. Rank-two attention distributes queries across devices, shares keys and values, and uses the global query offset for causal masking. Batched attention keeps complete sequences together.
- `nn.budget.with_attention_mask` accepts a caller-owned byte mask for an in-memory batch. Use `[query, key]` for one sequence that can span devices, `[batch, query, key]` for distinct sequences, or `[batch, heads, query, key]` for per-head masking in batched attention and decoder blocks. For grouped-query attention, the mask uses the query head count. The mask combines with causal masking. Fully masked query rows contribute zero attention output and gradient. Regressions compare CPU and CUDA as the authoritative device, test uneven microbatches against a single-device reference, and verify that invalid masks leave the optimizer state unchanged.
- Automatic placement calibrates on shadow models. It keeps the median of three whole-step measurements after warmup for close candidates and measurements affected by retries. A successful probe more than three times slower and at least 50 ms behind the fastest eligible probe can skip the repeats. If a candidate shrinks its batch under budget pressure, calibration probes larger microbatches and retains the working size for training. It tests an explicit split and one inferred from measured CPU and CUDA timings. The dense and CNN references selected CPU, the uncapped full decoder selected CUDA, and the capped QLoRA decoder selected combined placement.
- `nn.budget.with_recomputation` replays sequential prefixes and records one segment at a time. It restores the original dropout RNG for each replay and retains the RNG state from the real forward pass. On a 24-layer test it reduced peak additional tensor bytes from 74,836 to 13,384 on Intel CPU and from 77,908 to 16,456 on RTX 3060, with matching parameter updates. It performs extra forward work and uses more memory on some small graphs.
- Shared-layer recomputation records one stage at a time and restores BatchNorm buffers and dropout RNG after replay so their updates match a retained forward pass. On the 25-stage regression with BatchNorm, dropout, and five uneven microbatches, the peak additional tensor allocation fell from 85,572 to 29,576 bytes on Intel CPU and from 85,892 to 29,000 bytes on RTX 3060. The regression verifies matching updates and commits under a cap that rejects the retained forward pass. Replay performs extra forward work and still retains the active shared layer's microbatches and attention context.
- `nn.budget.with_prefetch` overlaps one next disk microbatch with current training. Both allocations share the same host budget. If prefetch exceeds the cap and retry is enabled, training retries synchronously before reducing the microbatch size.
- `nn.training.set_host_moments` configures CPU-resident FP32 optimizer moments before the first update or checkpoint load. The CUDA optimizer stages moments for one parameter at a time and offloads the replacement after validation. Parameter updates and state replacements still commit together. The checkpoint format preserves moment values, and the receiving optimizer selects their placement.
- `nn.training.set_moment_page` stages a bounded page from each CPU-resident moment tensor on CUDA. This supports Momentum SGD and AdamW. Staged host state and parameter updates commit only after every page succeeds. Select the page size on the receiving optimizer before loading a checkpoint. Automatic placement trials copy that setting.
- `nn.model.qlora_linear` stores the frozen base in packed NF4 blocks with 8-bit scale groups. CPU and CUDA affine kernels decode bounded weight tiles for forward and input-gradient computation. CUDA stages the packed bytes per call. Backward retains the packed base throughout, and the fused input gradients match the merged FP32 reference in regression tests. A 65×3 test stored its base in 108 bytes versus 780 bytes in FP32, trained BF16 adapters, and resumed from a packed checkpoint. `nn.checkpoint.export_merged_lora` and `load_frozen_linear` round-trip the merged prediction layer across devices. [QLoRA paper](https://arxiv.org/abs/2305.14314) · [NF4 codebook](https://github.com/bitsandbytes-foundation/bitsandbytes/blob/main/csrc/kernels.cu)

**Reference runs with microbatch size 5.**

| Model | Intel CPU validation | RTX 3060 validation | Peak additional host tensor bytes on CPU | Peak additional CUDA tensor bytes on RTX 3060 |
| --- | --- | --- | ---: | ---: |
| Dense classifier | 32/32 in 12 steps | 32/32 in 12 steps | 3,408 | 3,408 |
| CNN | 16/16 in 8 steps | 16/16 in 8 steps | 27,060 | 28,340 |

Both reference commands accept `--microbatch N`, `--cpu-threads N`, `--host-tensor-limit BYTES`, and `--cuda-tensor-limit BYTES`. Select CUDA with `--cuda`. Use `--cuda --cpu-samples N` for an explicit mixed batch, `--auto-placement` to calibrate and pick a mode, or `--recompute` to replay the sequential activations.

**Pretrained projection benchmark.** `benchmarks/tezz/prepare_qlora_projection.py` fetches one 576×1,536 weight matrix from the pinned SmolLM2-135M checkpoint. `benchmarks/tezz/qlora_projection.tn` fits a deterministic rank-two change to that layer and checks separately seeded activations against the same held-out MSE target of 0.0025. Each row is one native run on Windows x64 with a batch of 64, a microbatch cap of 32, and a CPU worker cap of four. Combined mode puts 16 samples on the CPU and 48 on CUDA, with the batch and optimizer initially on CUDA. Timing includes training and held-out validation and excludes initialization and export. [SmolLM2-135M checkpoint](https://huggingface.co/HuggingFaceTB/SmolLM2-135M/tree/93efa2f097d58c2a74874c7e644dbc9b0cee75a2)

| Placement | Training | Steps | Held-out MSE | Time to target | Additional peak host tensor bytes | Additional peak CUDA tensor bytes | Windows peak working set |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Intel CPU | Full | 71 | 0.002437 | 3.97 s | 28,317,696 | 0 | 50,704,384 B |
| Intel CPU | QLoRA | 16 | 0.002160 | 0.474 s | 1,716,248 | 0 | 26,656,768 B |
| RTX 3060 | Full | 71 | 0.002437 | 0.662 s | 3,538,944 | 28,317,696 | 417,882,112 B |
| RTX 3060 | QLoRA | 16 | 0.002160 | 0.065 s | 49,152 | 1,716,248 | 425,791,488 B |
| CPU and RTX 3060 | Full | 71 | 0.002437 | 1.49 s | 10,629,120 | 28,317,696 | 427,618,304 B |
| CPU and RTX 3060 | QLoRA | 16 | 0.002160 | 0.104 s | 965,656 | 1,716,248 | 428,916,736 B |

The parameter and buffer payload was 530,136 bytes for QLoRA and 3,545,088 bytes for full fine-tuning. All three QLoRA exports reloaded and met the same CPU validation target. These measurements cover a single pretrained projection and a synthetic adaptation task. The Windows peak working set includes setup, driver overhead, and the optional CPU export check. The runtime CUDA tensor peak covers scoped payload allocations only.

**End-to-end pretrained decoder.** `nn.model.transformer_decoder` implements a pre-normalized causal block with grouped-query attention, RoPE, residual connections, and a gated feed-forward layer. `benchmarks/references/train_stories260k.tn` loads all five blocks and the embedding and output weights from the pinned GGUF. The full configuration updates 48 pretrained tensors. QLoRA with adapter rank 4 updates 70 adapter tensors across the 35 block projections. The fixture uses six training and four held-out short stories with 24 target tokens each. Initial full-model cross-entropy matched an independent reference at 2.096586. [Pinned stories260K GGUF](https://huggingface.co/ggml-org/tiny-llamas/blob/def3e2dd70df35ecbf6403ea347de4c5977220c1/stories260K.gguf)

| Placement | First 8 full steps | First 8 QLoRA steps | QLoRA Windows peak working set | QLoRA sampled device VRAM baseline → peak |
| --- | ---: | ---: | ---: | ---: |
| Intel CPU | 0.732 s | 0.832 s | 32.0 MiB | CPU only |
| RTX 3060 | 0.372 s | 0.617 s | 394.5 MiB | 1,112 → 1,238 MiB |
| CPU and RTX 3060 | 0.442 s | 0.589 s | 303.7 MiB | 1,112 → 1,224 MiB |

Timing includes optimizer updates and per-step validation. Windows peak working set includes setup, checkpoint output, and CUDA runtime allocations in the training process. VRAM observations are device-wide samples at 25 ms intervals and include the display baseline. Full fine-tuning reached 1.596 held-out cross-entropy at step 8 and rose to 1.917 at step 16. QLoRA reached 1.797 at step 8 and 1.556 at step 16 across all three placements. CPU QLoRA resumed from step 8 to a bit-identical step-16 checkpoint. The CUDA QLoRA checkpoint reloaded on CPU at the same validation loss and continued training.

**Combined throughput at a common CUDA tensor limit.** The QLoRA decoder ran eight steps with a 16,100,000-byte additional CUDA tensor budget. Each configuration had two warmups and seven measured runs in rotating order from the pinned starting weights. All configurations reached 1.797 held-out cross-entropy. The fastest tested CUDA-only microbatch processed four sequences, then two. The winning combined split processed two sequences on CPU and four on CUDA concurrently.

| Placement | Median wall time | Median time to 1.9 cross-entropy | Peak additional CUDA tensor bytes |
| --- | ---: | ---: | ---: |
| Intel CPU | 849.1 ms | 633.2 ms | 0 |
| RTX 3060, microbatch 4 | 686.4 ms | 509.2 ms | 15,237,136 |
| CPU and RTX 3060, split 2/4 | 593.3 ms | 441.6 ms | 15,433,744 |

The combined split won all seven measured rounds and delivered 15.7% higher median throughput than the fastest eligible single-device configuration in this capped test. Its additional host tensor peak was 8,230,404 bytes. The earlier uncapped affine sweep still favors CUDA alone. To reproduce the decoder runs, use `benchmarks/references/prepare_stories260k_training.py` with the pinned GGUF and the existing llama.cpp reference executable, then build `benchmarks/references/train_stories260k.tn` as a native executable. Use `--cuda-tensor-limit 16100000`, `--microbatch 4` for the CUDA baseline, and `--cpu-samples 2` for combined mode.

**Larger decoder verification.** The training fixture loads the six-block stories15M GGUF with a 32,000-token vocabulary and trains rank-4 QLoRA adapters in all 42 block projections. Indexed input embeddings avoid a vocabulary-wide one-hot input. The test uses the same six training and four held-out stories, tokenized separately with this checkpoint. [Pinned stories15M GGUF](https://huggingface.co/ggml-org/tiny-llamas/blob/6e091d8/stories15M.gguf)

| Placement | Four steps with validation | Held-out cross-entropy | Peak additional host tensor bytes | Peak additional CUDA tensor bytes |
| --- | ---: | ---: | ---: | ---: |
| Intel CPU | 7.70 s | 2.19876 | 169,463,996 | 0 |
| RTX 3060 | 0.558 s | 2.19875 | 12,288 | 169,578,100 |
| CPU and RTX 3060 | 2.08 s | 2.19875 | 137,450,236 | 125,553,268 |

All placements started at 3.00438 held-out cross-entropy. With a 128 MiB additional CUDA tensor budget, the RTX 3060 used microbatches of four and two sequences, peaked at 113,265,268 scoped CUDA tensor bytes, and reached 2.19874 after four steps. CUDA resumed at step four and reached 2.32867 at step eight, with a best observed loss of 2.18176 during those additional steps. The step-eight training checkpoint resumed on CPU.

`nn.checkpoint.export_inference` merged and froze the decoder in a 97,837,607-byte weight archive. Loading that archive with the fixture's decoder layout reproduced the step-eight CPU loss of 2.328669. The evaluation command retains support for this format. New exports include their own graph and load through `nn.inference` in Phase 4.

**Optimizer offload measurement.** On the RTX 3060, four full stories15M training steps used the same microbatch split, 4/2, and reached the same held-out cross-entropy of 3.04933. Host offload moved 195,261,696 bytes of persistent optimizer moments from CUDA to CPU. Peak additional CUDA tensor bytes fell from 537,979,396 to 416,445,700. Across two paired runs, wall time including validation rose from 1.25–1.26 s to 1.58–1.61 s. Run with `--host-moments 1` to enable offload. Each parameter's moments still stage as whole tensors.

With 65,536 elements per page, the stories15M AdamW run reserved at most 524,288 CUDA bytes for the two moment pages at a time. Compared with whole-tensor host offload, peak additional CUDA tensor allocation fell from 416,445,700 to 342,717,700 bytes. Peak additional host tensor allocation rose from 195,261,696 to 342,717,696 bytes while transactional staged copies accumulated. Four steps took 2.47 s and again reached 3.04933 held-out cross-entropy. Use `--moment-page 65536` on the reference trainer.

**File-backed optimizer moments.** Select `nn.training.set_file_moment_page(optimizer, elements)` before the first update or checkpoint load. The reference trainer exposes it as `--moment-file-page 65536`. Committed and staged moments use temporary file mappings. CPU operates on the mappings directly, while CUDA uses the same bounded page transfers as host-heap paging. Checkpoint files can move between storage policies. A failed update or checkpoint restore releases its staged mappings and preserves the last committed state.

On the RTX 3060, four full stories15M training steps produced byte-identical checkpoints with either storage policy. Both reached 3.04933 held-out cross-entropy and peaked at 342,717,700 additional CUDA tensor bytes. File mapping reduced the scoped host tensor-heap peak from 342,717,696 to 147,456,000 bytes. Elapsed training and validation rose from 2.31 s to 2.81 s. With `--host-tensor-limit 167772160`, the file-backed run produced the same checkpoint. The steady-state file payload was 195,261,696 bytes. Allow up to twice that file space for transactional updates or restore. The scoped host heap measurement excludes mapped pages, operating system page cache, and process memory outside the tensor allocator.

**Production-scale training smoke test.** The reference trainer's `--llama 1` option reads the decoder dimensions and tokenizer vocabulary from Llama GGUF. Its token fixture begins with four little-endian int32 fields containing the bytes `TNL1`, the training row count, the validation row count, and the sequence length. Each row contains sequence length plus one int32 token IDs from the model's tokenizer. Training rows come first. Enabling `qlora` trains rank-4 adapters on the decoder projections.

Use `--evaluate-export` or `--evaluate-int8` with `--llama-gguf MODEL.gguf` to score a Llama-format archive against the validation split of a `TNL1` fixture. `--eval-batch ROWS` controls how many rows are evaluated together. The evaluator loads the model once, streams the validation split, and reports row-weighted cross-entropy, perplexity, and the evaluated row and token counts.

With TinyLlama 1.1B, two training rows and two validation rows of eight tokens exercised 308 trainable adapter tensors. On the RTX 3060, the first step with file-backed moments took 1.66 s including validation and excluding model load, NF4 packing, and checkpoint write. It peaked at 180,324,220 additional CUDA tensor bytes and persisted 25,231,360 bytes of optimizer moments. The checkpoint was 1,064,095,483 bytes. A new process restored it with heap-backed paging and committed step two under the same 512 MiB scoped CUDA limit. Validation cross-entropy went from 6.22917 to 5.16170, and the resumed process started at 5.16170 and reached 5.28670. This fixture checks the training and resume paths with a small input. [Pinned TinyLlama Q8_0 GGUF](https://huggingface.co/TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF/blob/52e7645ba7c309695bec7ac98f4f005b139cf465/tinyllama-1.1b-chat-v1.0.Q8_0.gguf)

**Longer TinyStories validation.** The reference fixture generator accepts `--tinystories` with a `.tnmodel` bundle and the built `generate` runner. It reads separate training and validation splits from a pinned revision and uses the first eight sufficiently long stories in each split. The default is 64 tokens per row. Use `--sequence` to select another length. The Llama evaluator accepts lengths up to the model context when the input and target tensors fit the compiler's storage limit. [Pinned TinyStories dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64)

The RTX 3060 ran eight QLoRA steps, then resumed for four more in a new process. Each step used eight microbatches of one 64-token sequence, with file-backed AdamW and 65,536-element pages. Both segments peaked at 1,312,628,092 additional CUDA tensor bytes under a 1.5 GiB cap. The initial, best, step-eight, and step-twelve held-out losses were 2.29592, 1.91834, 3.07838, and 3.80157. The resumed process started at 3.07838. Training and validation took 80.13 s and 40.09 s for the two segments, excluding model load, NF4 packing, and checkpoint write. Held-out loss rebounded as training continued on the same small set of examples.

The unchanged Q8 archive scored 2.33240 cross-entropy and 10.3026 perplexity on the 64-token validation split on Intel CPU and RTX 3060. The INT8 dot-product profile scored 2.33685 and 10.3486 on Intel CPU, and 2.33661 and 10.3461 on the RTX 3060. The native evaluator also completed a separate 129-token TinyStories validation split on the RTX 3060 with packed Q8 weights, scoring 2.02634 and 7.58631. The fixture generator selects stories long enough for each requested sequence length.

**Larger held-out splits.** `prepare_stories260k_training.py --tinystories` accepts `--validation-rows` and `--sequence` and tokenizes the corpus through a single `generate --tokenize-file` invocation per split. Batched tokenization reproduced the original eight-row fixture byte for byte. The evaluator scored the expanded TinyLlama splits on the RTX 3060 with `--eval-batch 17`, including each final partial batch. Both profiles used the same archive and held-out tokens at each sequence length. [Pinned TinyStories dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64)

| Tokens per row | Held-out rows | Scored tokens | Packed Q8 cross-entropy / perplexity | INT8 dot-product cross-entropy / perplexity |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 256 | 16,384 | 2.49831 / 12.1620 | 2.50228 / 12.2102 |
| 129 | 128 | 16,512 | 2.09881 / 8.15646 | 2.10193 / 8.18199 |

**Streamed fine-tuning.** The native decoder trainer takes `--batch-rows` and reads that many distinct consecutive rows from the training split per optimizer update. A batch ends at the epoch boundary even when fewer rows remain. The checkpoint records the number of consumed rows, so resume uses the next row of the same fixture. Batches default to the full split for up to 128 rows. Use `--validate-every` to control validation cadence and `--eval-batch` to bound the number of validation rows processed at once. Use `--learning-rate` to specify the AdamW rate, including an optional override on resume. `--target-loss` reports when an evaluation first reaches the target. An ARM64 CPU stories15M test used four rows per batch on a six-row split and crossed the epoch boundary. Three uninterrupted steps and a one-step checkpoint followed by two steps produced identical checkpoints.

The RTX 3060 ran TinyLlama QLoRA on 128 distinct training rows and 64 held-out rows of 64 tokens each. It used a batch of four, one row per microbatch, a learning rate of 0.0001, and 65,536-element file-backed AdamW pages. Held-out loss reached the 2.35 target at the step-eight evaluation, 50.94 seconds after the first training update loop started. Each process peaked at 1,312,628,092 additional CUDA tensor bytes under a 1.5 GiB scoped limit and used 25,231,360 bytes of file-backed moments.

| Steps | Rows consumed | Held-out loss | Training and validation | Process wall time | Peak Windows working set | Process reads / writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1–16 | 64 | 2.36633 → 1.90327 | 101.74 s | 272.12 s | 1,855,508,480 B | 1,175,736,065 B / 1,064,096,071 B |
| 17–32 after resume | 128 | 1.90327 → 1.78236 | 102.25 s | 284.22 s | 1,842,634,752 B | 2,239,831,164 B / 1,064,096,062 B |

Device-wide VRAM reached 3,125 MiB in 334 samples during the resumed process, including the display and resident tensors. Windows process transfers include model loading, checkpoint I/O, and operating system caching. They measure logical transfers from the process and do not isolate physical disk throughput. The final checkpoint was 1,064,095,483 bytes. [Pinned TinyStories dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64)

The stories260K RTX run calibrated automatic placement separately for a four-row batch and a two-row tail. It chose one CPU row and three CUDA rows for the full batch, then CUDA for both tail rows. At the 16,100,000-byte CUDA budget, calibration on six rows chose two CPU rows and four CUDA rows. The measured medians for CPU, CUDA, and combined were 108.34 ms, 74.87 ms, and 61.98 ms for that capped batch.

**Open extensions.** Measure fine-tuning across larger and more varied training sets and context lengths. Profile peak memory of the largest shared layer and physical disk throughput under sustained file-backed optimizer load.

A native placement sweep used one affine layer and 8,192 samples per step, with four CPU matrix threads available. After two warmups, 11 paired trials alternated CUDA-only and combined order from the same model and optimizer version. The median CUDA-only and combined step times were 3.17 ms and 3.69 ms at width 128 with 128 CPU samples, 10.93 ms and 21.32 ms at width 512 with 256 CPU samples, and 23.97 ms and 85.12 ms at width 1,024 with 256 CPU samples.

- Add an optional training profile with memory, CPU thread, device, and precision limits. Estimate parameter, gradient, optimizer, activation, and workspace costs for known shapes. Check runtime extents before claiming a plan fits. Report effective batch size, estimated peak, and measured allocation separately.
- Add microbatch accumulation, activation recomputation, and bounded input prefetch. Preserve effective-batch loss scaling and optimizer step counts. Define handling for stateful layers such as BatchNorm, random masks, and mixed-size batches where microbatching changes semantics.
- Implement combined training on one host, starting with the Intel CPU and RTX 3060. Assign disjoint microbatches from the same effective batch to the CPU and GPU. Run forward and backward passes concurrently against the same parameter version. Merge gradients using the loss's effective-batch reduction, then apply one optimizer step and synchronize parameters for the next batch. Verify shared parameters, uneven splits, and mixed-precision overflow across devices. Enable stateful or batch-dependent layers once the combined path preserves their training semantics.
- Choose the work split from measured end-to-end step times. Include transfers, gradient reduction, synchronization, CPU preprocessing, and dispatch overhead in the estimate. Account for replicas and staging buffers in RAM and VRAM and reserve CPU capacity for feeding the GPU. Use both devices automatically when the measured combined split improves throughput within the budgets. Keep explicit CPU, GPU, and combined modes available for reproducible runs.
- Add operation-level precision policies with higher-precision accumulators and state where needed. Implement FP16 loss scaling and overflow handling. Keep realistic CPU precision choices based on detected instruction support and validated accuracy.
- Keep full training for the small reference models. Add LoRA adapters and QLoRA fine-tuning on a frozen quantized base model for larger pretrained models. Verify adapter gradients, checkpoint resume, and inference export. Compare time to target quality and peak RAM and VRAM with an equivalent full fine-tuning baseline where it fits. Evaluate optional compressed optimizer state and spilling on workloads where they demonstrate memory savings and comparable validation quality. [QLoRA paper](https://arxiv.org/abs/2305.14314)
- Keep dataset loading bounded by supporting a streaming or chunked path for data larger than RAM. Save sampler and loader position so a budgeted run can resume without replaying or skipping samples.
- Save one portable checkpoint at completed optimizer steps. Verify resume across CPU-only, GPU-only, and combined modes, preserving optimizer state, sample progress, and validation quality within documented numerical tolerances.

**Exit check.** CPU-only, CUDA, and concurrent CPU–GPU runs reach the same validation target within their respective budgets and pass checkpoint resume tests across modes. Match the reference parameter update within tolerance for an uneven device split. On at least one reference workload, demonstrate that combined training beats the faster single-device run on end-to-end throughput. Report wall time to target quality and peak RAM and VRAM for all three modes. Verify automatic placement on workloads where each of the three modes is fastest among eligible choices. Fine-tune, resume, and export the LoRA and QLoRA reference configurations within their declared quality and memory limits. [PyTorch activation checkpointing](https://docs.pytorch.org/docs/stable/checkpoint.html) · [PyTorch mixed precision](https://docs.pytorch.org/docs/stable/amp.html)

## Phase 4 — Export for offline CPU and GPU inference

**Status · Device-side sampling and offline CUDA training verified.** A single `.tnmodel` contains the frozen graph, weights, tokenizer, and context length. The runner supports CPU and CUDA, with greedy and seeded sampling in CUDA Graph replay. Clean ARM64 packages passed CPU training and a clean x64 package passed CUDA training, checkpoint resume, export, and inference.

**Implemented.**

- `nn.inference` stores the layer graph, operator settings, shared parameter references, and compute precision. Export freezes the model and merges LoRA or QLoRA adapters. Loading checks dimensions, references, and the archive checksum before placement. Earlier graph and weight-only exports remain readable through the reference evaluator.
- `nn.sentencepiece` imports the Llama tokenizer from GGUF during packaging. It stores the pieces, scores, byte fallback, special token IDs, and context length in the archive. Tokenization matched the pinned llama.cpp reference across five prompts covering ASCII, punctuation, repeated spaces, Unicode, and tabs and newlines.
- `nn.generation.generate` performs causal chunked prefill and single-token decode with a resident KV cache. It applies the output projection only to the last row and returns only selected IDs from CUDA. The runner streams text, stops at end of sequence, accepts caller cancellation, and enforces context and scoped tensor-allocation limits. Explicit CPU and CUDA modes are available. Automatic mode selects CUDA when available and retries CPU if CUDA placement fails.
- Set `GenerationOptions.prefill_rows` or pass `--prefill-rows N` to choose a prompt chunk limit from 1 to 1,024 rows. Zero selects the default of 16. Speculation and serving honor the same limit, and paged caches also stop each chunk at the next page boundary. `prefill_chunks` counts completed chunks, including draft prefill when used. Larger chunks can reduce first-token latency at the cost of higher peak workspace.
- `GenerationOptions.sampling` adds seeded temperature, top-k, and top-p selection to ordinary CPU and CUDA decoding and continuous serving. The CLI exposes `--temperature`, `--top-k`, `--top-p`, and `--seed`. A zero temperature selects greedy decoding. Top-p keeps the smallest prefix by probability after top-k filtering. Serving requests can set a `sampling_stream` to derive independent draws from the configured seed. Shared prefixes reuse KV pages and sample their next token per request. CUDA keeps logits on the GPU, returns the selected IDs, and counts sampling scratch against the CUDA tensor budget. Temperature-only sampling uses token order and filtered sampling sorts the eligible candidates.
- On CUDA, `generate --cuda-graph 1` captures the full single-token decode step when the first token is accepted and another token is needed. Embedding, attention and KV updates, feed-forward blocks, and token selection execute in the graph. Token and position state remain on the device between launches. Replay supports FP32, FP16, and INT8 KV caches. The optional stats report replayed steps, setup time, scratch bytes, and extra resident weight bytes. If capture fails after the first callback, the error report includes that delivered token.
- Existing Q8 archives now run supported FP32 affine layers and indexed token embeddings directly from resident signed-byte blocks. The kernels decode weights during the computation with FP32 activations. Other consumers of an aliased Q8 tensor materialize the canonical parameter when needed. On stories15M, Q8 model tensor payload fell from 97,830,272 to 26,143,616 bytes compared with expanding the same weights to FP32.
- `nn.inference.load_int8` and `load_bundle_int8` repack eligible Q8 affine matrices at load time and dynamically quantize each activation block. The CPU kernels use signed integer dot products with AVX2 or NEON where available. CUDA uses `DP4A` on supported GPUs. Each dot product accumulates in INT32, then applies the weight and activation scales. Shared parameters retain their canonical representation.
- CUDA Graph decode uses coalesced weight loads and split accumulation for wide FP32 projections. Packed INT8 projections reuse one activation quantization across query, key, and value and across the two feed-forward inputs when they share the same source. The packed Q8 CUDA prefill kernel shares each weight tile across 32 prompt rows for eligible shapes.
- `nn.inference.export_optimized` removes frozen dropout nodes, eliminates redundant adjacent ReLUs, folds eligible FP32 Conv2D and BatchNorm pairs, and fuses FP32 affine bias and ReLU into one kernel. The affine transformation preserves tied parameters. The optimized CNN and affine fixtures passed numerical comparison on ARM64 CPU and RTX 3060.
- `nn.model.compile_inference(model, example, workspace_bytes)` builds a frozen plan for the example's full input shape and device. It flattens nested sequential containers into a schedule, applies eligible graph optimizations, and checks the schedule with the example. Use `nn.model.forward_plan` for repeated execution and `nn.model.free_inference_plan` to release it. Composite layers use their existing kernels and execution paths.
- The plan reuses equal-sized output storage after its last reference is released. The workspace cap limits retained idle buffers. Returned tensors remain valid across calls and reuse is bypassed inside an active tensor budget. `nn.model.inference_plan_reuses` reports successful buffer reuses. Each plan handles one forward at a time. Release it after its last forward returns.
- `nn.graph.graph_new(input_count)` starts a DAG with input IDs beginning at zero. Layer and operator calls append nodes that reference earlier IDs. `nn.graph.compile` takes the example tensors and selected output ID, removes unreachable nodes, freezes the referenced layers, records their output shapes, and releases values at their last consumer. `nn.graph.compile_module` also accepts a nested sequential model. Both compile paths produce a plan that owns its frozen layers.
- `nn.graph.constant` adds a borrowed FP32 tensor. Compilation takes an independent snapshot and evaluates subgraphs whose operands are all constant, including frozen layers. Unused intermediate constants and layer replicas are released after folding. `nn.graph.folded_nodes` reports the number of computed nodes replaced by constants. With zero inputs, compilation runs on CPU. A constant result returned from a plan has independent storage.
- `nn.graph.enable_cuda_replay` captures eligible fixed-shape graphs on CUDA with stable input and scratch buffers. It supports dense FP32 and packed Q8 affine layers, rank-two matrix multiplication, equal-shape add, subtract, and multiply, and FP32 ReLU, GELU, sigmoid, and softmax. The scratch planner reuses equal-sized slots once their last consumer completes. Each call copies the replay result to a caller-owned tensor. The replay cap covers persistent tensor scratch. Model weights, returned tensors, and the driver's CUDA Graph metadata have separate lifetimes. Graphs with other operations can run through the ordinary executor. Release a plan after its last forward returns.
- Replay reads folded constants directly from their plan-owned CUDA storage. A single-consumer FP32 affine node immediately followed by ReLU uses one affine kernel with activation and skips the intermediate scratch slot. A packed Q8 projection from shape `[2, 4]` to `[2, 8]` passed the RTX 3060 replay test with 96 bytes of scratch.
- The archive supports up to 4,096 nodes, 64 levels of nesting, and 1 GiB per parameter tensor. CUDA loading stages weights on CPU. Generation budgets cover scoped cache and tensor workspace. They exclude resident model weights, allocator and driver overhead, and allocations outside the shared tensor budget.

**CUDA Graph measurement.** On the RTX 3060, a 128-node synthetic branching graph with 16 × 64 inputs ran in a median 1.039 ms via ordinary execution and 0.148 ms via replay. Six paired trials alternated order and measured 64 calls each after warmup. Replay setup took 0.973 ms and reserved 16,384 bytes of tensor scratch. A separate graph used the first TinyLlama block's archived Q8 key and value projections with 2,048 inputs and a 256-element merge. Replay matched the ordinary path within the test's mean squared error tolerance of 10⁻¹² and reserved 11,264 bytes of tensor scratch.

**Stateful decoder replay.** On the RTX 3060, TinyLlama matched 40 greedy tokens against ordinary CUDA execution in each of six tests combining packed Q8 or INT8 dot-product weights with FP32, FP16, or INT8 KV caches. Replay matched the 48-token continuation of a 676-token prompt and stopped after five emitted tokens and four graph launches when cancelled. The dense one-hot decoder passed native and bytecode regressions. The NF4 stories15M archive matched all 24 test tokens after uploading 7,835,132 bytes of packed weights once during setup. That run used 141,736 bytes of graph scratch.

On the RTX 3060, Qwen2.5-0.5B decode reached 86.76 tokens/s with expanded FP32 weights, up from 43.79 tokens/s in the preceding build. The packed Q8 and INT8 dot-product profiles reached 107.34 and 152.81 tokens/s. Each profile preserved all 24 token IDs across three runs per build. Decode rates exclude prefill and graph setup. A 420-token packed Q8 prompt reached the same first token in 986 ms with 96-row chunks versus 1,477 ms with 16-row chunks on the same build. Peak scoped CUDA tensor allocation rose from 11.78 MiB to 21.47 MiB, excluding resident model weights. Cancellation after the first token used zero graph setup time and scratch. [Baseline](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-generation-baseline.log) · [Updated runs](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-generation-final.log)

With a 24 MiB scoped CUDA cap and the same 420-token prompt, 96-row prefill matched the complete 24-token continuation from 16-row prefill for each of FP32, FP16, and INT8 KV storage. Each run performed 23 graph replays. Peak scoped allocation with 96-row prefill was 22.01 MiB with FP32 KV, 16.82 MiB with FP16 KV, and 14.38 MiB with INT8 KV. [Capped CUDA runs](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-generation-budget.log)

On the GTX 1650, the stories15M FP32 fixture went from 351.87 to 659.00 decode tokens/s and the INT8 dot-product profile went from 720.82 to 747.35 tokens/s. The packed Q8 short-prompt profile measured 689.18 before and 676.94 tokens/s after. All three profiles matched their baseline's 24 token IDs. With a 106-token packed Q8 prompt, 96-row chunks reached the same first token in 42 ms versus 93 ms with 16-row chunks on the same build. Both NVIDIA hosts skipped graph capture when stopped after their first token. [Baseline](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-generation-baseline.log) · [Updated runs](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-generation-final.log)

With packed Q8 weights and an INT8 cache, three paired 96-token TinyLlama runs on the RTX 3060 reached median decode rates of 40.94 tokens/s with ordinary CUDA execution and 58.42 tokens/s with replay. The timings exclude the first token and model loading. Replay used 235,016 bytes of scratch. At the context boundary, a 2,025-token prompt produced 23 more tokens using 22 replay launches. Peak additional CUDA tensor allocation was 29,053,248 bytes under a 64 MiB cap. A request for one more token was rejected.

**stories15M export and quality.** These profiles use the same six-block decoder after four RTX 3060 QLoRA steps. CPU and CUDA agreed on the 20 generated token IDs within each profile. This held-out quality fixture contains four short stories.

| Profile | Archive bytes | Intel CPU cross-entropy | RTX 3060 cross-entropy | Weight handling |
| --- | ---: | ---: | ---: | --- |
| FP32 | 98,828,688 | 2.19875 | 2.19875 | FP32 storage and inference |
| Q8 | 27,142,032 | 2.19621 | 2.19621 | Resident packed INT8 weights for supported layers |
| NF4 | 45,911,604 | 2.80672 | 2.80672 | Packed unshared affine matrices, decoded in bounded tiles on CPU and CUDA |

The packed Q8 run matched all 100 tokens from the FP32-expanded version of those same Q8 weights on each device. On the RTX 3060 with an FP32 KV cache, packed weights decoded at 209–210 tokens/s and the expanded version at 237–246 tokens/s across two paired runs. NF4 increased validation loss and was slower in the 20-token test. FP32 remains the default, and both compressed options require an explicit packaging command.

**Native integer dot products.** The following medians use three paired stories15M trials after warmup, with 100 output tokens, an FP32 cache, and the same Q8 archive. Timings exclude repacking and model load. Both modes retain the same on-disk Q8 format.

| Device | Packed Q8 decode tokens/s | INT8 dot-product decode tokens/s | INT8 held-out cross-entropy | Matching prefix vs. Q8 |
| --- | ---: | ---: | ---: | ---: |
| Intel i5-12400F | 92 | 203 | 2.20423 | 76 of 100 |
| RTX 3060 | 215 | 207 | 2.20369 | 100 of 100 |

Packed Q8 held-out cross-entropy was 2.19621 on both devices. The repacked model uses 27,092,864 model tensor bytes. Keep the integer profile opt-in with `--weight-int8 1`.

**Bounded generation.** The native runner generated the same 100 tokens with FP32 and FP16 KV storage in each of the Intel CPU and RTX 3060 runs. The RTX test used a 1,800,000-byte scoped tensor limit. Timings include cache allocation and prompt prefill, with the model and tokenizer already loaded. Decode tokens per second exclude the first token.

| Device | KV dtype | KV bytes | Peak scoped tensor bytes on compute device | First token | Decode tokens/s |
| --- | --- | ---: | ---: | ---: | ---: |
| Intel CPU | FP32 | 1,437,696 | 1,680,768 | 13.73 ms | 93 |
| Intel CPU | FP16 | 718,848 | 853,760 | 15.99 ms | 91 |
| RTX 3060 | FP32 | 1,437,696 | 1,680,768 | 9.46 ms | 246 |
| RTX 3060 | FP16 | 718,848 | 1,080,576 | 8.61 ms | 225 |

**INT8 KV cache.** Each cached key or value row has one FP32 scale and signed INT8 values. CPU and CUDA compute causal attention over the packed cache. With FP32 model weights and the same 100-token prompt, both Intel and RTX runs matched all tokens from the FP32 cache. INT8 reduced the cache payload to 389,376 bytes and the peak scoped compute-device tensor allocation to 524,288 bytes. On RTX 3060, decode rose from 246–251 tokens/s to 269–300 tokens/s across two paired runs. With packed Q8 weights plus INT8 caching, the first 76 tokens matched the Q8 run using an FP32 cache. The combined profile remains opt-in.

**Run offline.** The reference trainer's `--export` now includes the tokenizer from its GGUF input. Existing decoder graphs can be repackaged with their matching GGUF. The generation process only needs the native executable, its runtime libraries, and the archive.

```powershell
tezzc buildexe TEZZ/examples/generate.tn generate.exe --verify
.\generate.exe --pack ORIGINAL.gguf GRAPH.tnmodel TEXT.tnmodel
.\generate.exe TEXT.tnmodel auto 100 "Once upon a time" --stats 1
.\generate.exe TEXT.tnmodel cuda 100 "Once upon a time" --kv-fp16 1 --cuda-bytes 1800000
.\generate.exe TEXT.tnmodel cuda 100 "Once upon a time" --kv-int8 1 --cuda-bytes 700000
.\generate.exe Q8.tnmodel cpu 100 "Once upon a time" --weight-int8 1 --stats 1
```

Use `--pack-q8` for Q8 storage or `--pack-nf4` for packed NF4 weights. Linux builds use the native executable name without `.exe`. Use `train_stories260k --evaluate-export MODEL.tnmodel TOKENS.bin cpu` for the held-out benchmark or select `cuda`.

The SDK packaging flow includes the native runner and CUDA plugin when supplied in the input binary directory. The Windows ARM64 MSI and Linux ARM64 SDK archive were extracted into clean directories. Each packaged executable generated 100 tokens from the existing Q8 archive with an INT8 cache and a 700,000-byte host tensor cap. The Windows x64 MSI was administratively extracted on the Intel host, its files matched the SDK manifest, and the packaged runner generated text on CPU and RTX 3060. The CUDA plugin uses the host's compatible NVIDIA CUDA libraries.

Fresh ARM64 MSI and Linux SDK archives verified 304 manifest files each and completed the stories260K CPU QLoRA workflow from temporary directories. The packaged CLI checked the model source and the packaged compiler built the trainer. Two steps plus checkpoint resume for two further steps produced the same checkpoint and inference archive hashes as four uninterrupted steps. Held-out cross-entropy fell from 2.203458 to 1.991418. Both exported archives emitted the same 12 tokens through each packaged offline runner. [Windows lifecycle](../build/verification/tensor-nn-phase5/generation-clean-win/lifecycle.log) · [Linux lifecycle](../build/verification/tensor-nn-phase5/generation-clean-linux/lifecycle.log)

A single fresh x64 MSI verified 307 manifest files and completed the same lifecycle on the RTX 3060 and GTX 1650 with CUDA training and device-resident optimizer moments. Its CUDA plugin includes kernels for both GPU architectures. On each host, resumed and uninterrupted checkpoints and exports matched byte for byte. Each export emitted the same 12 tokens with seeded temperature, top-k, and top-p sampling through the packaged native runner. [RTX 3060 lifecycle](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-clean-gpu-package.log) · [GTX 1650 lifecycle](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-clean-gpu-package.log)

Fresh Windows x64, Windows ARM64, and Linux ARM64 payloads passed affine and CNN archive tests after clean extraction. Both ARM64 runners matched 20 paged INT8-cache tokens with the contiguous results on stories15M and stories42M. The Windows x64 runner matched 20 stories15M tokens on the Intel CPU and 24 TinyLlama tokens with CUDA replay on the RTX 3060.

**Larger decoder and longer context.** The native reference importer reads Llama GGUF weights in FP32, FP16, Q4_0, and Q8_0 and packages them with their tokenizer and context. Use `train_stories260k --import-llama MODEL.gguf EXPORT.tnmodel` for FP32 output weights or `--import-llama-q8` for Q8. The eight-block stories42M reference uses a 1,024-token context. Its FP32 export matched 12 greedy tokens from llama.cpp with identical weights. The Q8 archive is 63,031,280 bytes. [Pinned stories42M source](https://huggingface.co/klosax/tinyllamas-stories-gguf/blob/0d3726e5a1402ea8d8663acaef0878106d716d5e/tinyllamas-stories-42m-f32.gguf)

On a 676-token prompt, all CPU and CUDA runs generated 36 tokens with an INT8 KV cache. INT8 dot products reduced Intel time to the first token from 6.22 s to 3.19 s. On RTX 3060, first-token time was 0.40 s with Q8 and 0.47 s with INT8 dot products. The extracted x64 runner accepted a 1,001-token prompt and generated the remaining 23 tokens on CUDA. It rejected a request for 24. Peak scoped CUDA tensor allocation at the boundary was 9,672,192 bytes.

**TinyLlama 1.1B.** The 22-block Q8_0 model with a 2,048-token context exported to a 1,171,824,412-byte archive. With the INT8 cache, the Intel i5-12400F and RTX 3060 generated the same 24 greedy token IDs from a five-token prompt. Model tensor payload was 1,170,777,088 bytes, and peak additional tensor allocation on the compute device was 1,236,224 bytes in both runs. Timings exclude archive load. [Pinned TinyLlama Q8_0 GGUF](https://huggingface.co/TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF/blob/52e7645ba7c309695bec7ac98f4f005b139cf465/tinyllama-1.1b-chat-v1.0.Q8_0.gguf)

| Device | First token | Decode tokens/s after the first token |
| --- | ---: | ---: |
| Intel i5-12400F | 1.62 s | 1.34 |
| RTX 3060 | 84.9 ms | 40.2 |

The packed Q8 profile matched the first 15 greedy tokens from a llama.cpp run on the original GGUF with an FP32 cache. Switching TezzNative's cache between FP32 and INT8 yielded the same matching prefix. On Intel, opting into INT8 dot products with the INT8 cache matched all 24 reference tokens on this prompt and reached 8.86 decode tokens/s after the first token, using 1,235,428,352 resident model tensor bytes.

With a 676-token prompt, the RTX 3060 generated 48 more tokens in 5.69 s. The first token took 4.32 s and peak additional CUDA tensor allocation was 11,536,448 bytes under a 64 MiB scoped cap. At the 2,048-token boundary, it accepted a 2,025-token prompt and generated the remaining 23 tokens. Peak additional CUDA tensor allocation was 29,053,248 bytes and first-token latency was 19.07 s. It rejected a request for 24 tokens before allocating the cache.

**Open.**

- Add more tokenizer families and architectures beyond Llama SentencePiece and Qwen2 byte BPE. Extend model import to cover additional quantization formats and position encodings.
- Expand graph fusion to more operator patterns and derive static allocations from TEZZC's typed intermediate shapes.
- Evaluate calibrated activation ranges and faster CUDA integer kernels. Compare packed weight quality and throughput across production models.
- Evaluate replay and cache quality across additional decoder architectures, long continuations, and concurrent generation sessions. [FlashAttention](https://github.com/Dao-AILab/flash-attention) · [CUDA Graph performance guidance](https://docs.nvidia.com/dl-cuda-graph/latest/troubleshooting/performance-issues.html)
- Verify exported classifiers, CNNs, and production decoders across all supported offline packages and additional production architectures.

**Exit check.** An exported classifier, CNN, and bounded-context decoder run offline on CPU-only targets within each profile’s numerical tolerance. The same decoder artifact runs on the RTX 3060, streams a sustained long output within the VRAM budget, and passes tests for automatic CPU selection, explicit placement, and cancellation. Report first-token latency, sustained tokens per second, peak host and device memory, and quality for each verified profile. [ONNX Runtime quantization reference](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html)

## Phase 5 — Broaden coverage and publish competitive results

**Status · CUDA prefill profiling, fast contiguous attention, and CUDA-first training verified.** The RTX 3060 long-prompt fixture and GTX 1650 fine-tuning fixture improved. Native decode and cold-serving throughput against llama.cpp remain open, alongside larger-model ranked training.

### Routed experts for selective GPU residency

**Status · Trained Llama MoE GGUF inference verified on CPU and RTX 3060.**
Each decoder block uses its trained router to select and weight the top
experts per token. The shared decoder runs on the requested device, expert
weights stay in host memory, and CUDA uploads a selected expert's gate, up,
and down matrices when the shared least-recently-used cache has room. A
zero-byte cache runs the selected experts on CPU. During prompt processing,
chunks of 4 to 256 rows batch the rows assigned to each expert before running
its projections. [Expert routing and cache](../TEZZ/lib/nn/moe.tn) · [GGUF loader](../TEZZ/lib/nn/moe_gguf.tn)

Build `TEZZ/examples/generate.tn` as a native executable and pass
`MODEL.gguf cpu|cuda|auto NEW_TOKENS PROMPT`. On CUDA,
`--expert-cache-bytes N` caps cached expert matrices, and
`--cuda-vram-percent 95` limits additional generation tensor allocations
using the available device memory after shared model placement. Add
`--stats 1` for residency, uploads, evictions, fallback counts, and timing.
CPU and CUDA use the same FP32 inference path. The importer currently accepts
Llama GGUF with separate SwiGLU expert matrices, full-head RoPE, and a softmax
top-k router. [Generation entry point](../TEZZ/examples/generate.tn)

TinyMoE2M selects two of four experts per layer. On Snapdragon ARM64 WSL and
the RTX 3060, all 96 greedy output token IDs matched llama.cpp across three
prompts of 7, 22, and 29 input tokens. For the RTX 3060 run with a cache large
enough for every expert, medians across three trials were 600–695 decode
tokens/s in TezzNative and 3,015–3,250 in llama.cpp. On the 29-token prompt,
batching reduced TezzNative's first-token latency from 19.6 to 10.7 ms.
The one-expert cache stayed at 540,672 bytes and uploaded 107,053,056 bytes
across prefill and decode. The full cache used 6,488,064 bytes and uploaded
each expert once. This checkpoint tests routing and memory policy with a
small working set. Larger quantized checkpoints are needed to measure
throughput and VRAM residency under pressure. [Trained checkpoint](https://huggingface.co/shibatch/tinymoe2m/tree/5ffb36a) · [Matched comparison](../benchmarks/references/compare_moe.py)

**Open.** Device-side routing and mixing, fused expert projections for
single-token decode, additional quantized expert formats, comparisons under
device-wide VRAM pressure, and routed training.

**100M checkpoint follow-up.** Resident source Q8 storage accelerated CPU
decode while reducing peak process RAM by about 71% against FP32-expanded
weights. Reuse-aware cache admission reduced transfers under a small cap on
the RTX 3060. The verification record includes llama.cpp timings, paired
token IDs, a general-purpose Qwen checkpoint smoke test, and held-out LoRA
and QLoRA measurements. [Local AI verification](LOCAL_AI_VERIFICATION.md)

**Dense CPU decode follow-up.** Reusing the tensor worker team and using
AVX-VNNI for INT8 block dots raised six-thread Qwen2.5-0.5B decode to
38–39 tokens/s on the i5-12400F, from 27. Every TezzNative output ID
matched the control. llama.cpp reached 55–56 tokens/s in the same trials.
[Paired Qwen results](LOCAL_AI_VERIFICATION.md#qwen-cpu-decoder-optimization)

**Compact INT8 decode follow-up.** Interleaving output lanes and retaining exact
FP16 weight scales raised six-thread Qwen2.5-0.5B decode from 38.6–38.9 to
43.5–43.7 tokens/s and saved 29.44 MiB of model tensor storage on the
i5-12400F. Paired-row verification raised repeated-prompt decode from
54.9–63.1 to 71.5–86.2 tokens/s with lookup enabled. All TezzNative output IDs
matched the prior build. llama.cpp reached 55.6 tokens/s in ordinary decode
and 138.0–160.6 tokens/s with lookup enabled. Closing the CPU bandwidth and
multi-token verification gaps remains open.
[Paired compact INT8 results](LOCAL_AI_VERIFICATION.md#compact-int8-weights-and-paired-projection-rows)

### CUDA prompt processing and placement

**Aligned Q8 single-token projection.** Aligned paired-block loads raised
RTX 3060 Qwen3-0.6B decode from 202–204 to 226–228 tokens/s. llama.cpp
`4c0ad42` reached 221–225 tokens/s with Flash Attention. All 32 output IDs
matched on both prompts. Qwen2.5-0.5B-Instruct improved from 262–264 to
288–289 tokens/s, with llama.cpp still leading at about 312 tokens/s. The
verified lead covers Qwen3 short-prompt decode. Wider model and prompt
coverage and a Qwen2.5 throughput lead remain open.
[Paired GPU results](LOCAL_AI_VERIFICATION.md#aligned-q8-cuda-projection)

**Parallel selection and graph recovery.** The default FP64 CUDA attention
path raised decode on a 766-token Qwen2.5 prompt from 67.59 to 113.51 tokens/s
on the RTX 3060. Both builds matched all 32 llama.cpp output IDs. Greedy
selection now uses AVX2 or NEON on CPU and a parallel vocabulary reduction
in CUDA Graphs. Preferred replay can resume eagerly after a recoverable
failure without duplicating an output token. llama.cpp still leads the
measured default-attention runs.
[Selection and recovery verification](LOCAL_AI_VERIFICATION.md#parallel-token-selection-and-replay-recovery)

**Mapped CUDA token readback and placement limits.** CUDA Graph replay can
publish the token to a pinned host slot, with stream-copy fallback for
unsupported mappings. Paired aligned loads also improved the opt-in integer
decoder while preserving its token IDs. The generation CLI defaults to a 95%
VRAM ceiling at placement and request allocation. Dense automatic placement
can retry on CPU before the first token. The CUDA, Windows ARM64, and Linux
test results distinguish GPU decode throughput from model residency and
prompt latency. [Readback and VRAM verification](LOCAL_AI_VERIFICATION.md#cuda-readback-and-vram-ceiling)

**CUDA prompt processing and placement follow-up.** On the RTX 3060,
contiguous prefill can reuse the fast CUDA attention kernel with the KV cache
treated as one page. On the 766-token Qwen2.5-0.5B fixture, the paired packed-Q8
trial reduced median first-token latency from 1,690 ms to 476 ms. llama.cpp
reached 153 ms using the original Q8_0 GGUF. All 32 generated token IDs matched.
Decode measured 191 tokens/s in TezzNative and 221 tokens/s in llama.cpp.
The separate FP32-expanded reference reached 218 ms to first token and 122
decode tokens/s. [Packed comparison](../build/verification/tensor-nn-phase5/vram-prefill-optimized-llama-q8.json) · [FP32 comparison](../build/verification/tensor-nn-phase5/vram-prefill-optimized-llama-f32.json)

The synchronized stage profile attributed 1,276 ms of the original prefill to
KV append and attention. The faster path took 54 ms in that stage. Feed-forward
work then accounted for 334 ms. A separate instrumented 256-row FP16 projection
trial reached its first token in 373 ms. Synchronized stage timings measure a
different execution profile from the paired latency trial.
[Stage profiles](../build/verification/tensor-nn-phase5/vram-prefill-profile-1.txt) · [FP16 trial](../build/verification/tensor-nn-phase5/vram-prefill-profile-half-256.txt)

Nsight Systems isolated prefill from model loading and subsequent decoding.
The original attention kernel took 1,235 ms across 2,016 launches. The fast
attention kernel took 49 ms across 144 launches at 128 rows. With 256-row FP16
prefill, the capture attributed 152 ms to Q8 projection kernels and 73 ms to
contiguous multiplication. Dispatching dense elementwise operations without
broadcast indexing reduced median first-token latency from 374 to 298 ms
over three runs per build. The multiplication kernels fell from 73.3 to
6.8 ms across the same 144 launches. A separate comparison with the original packed
Q8_0 GGUF measured 302 ms to first token and 191 decode tokens/s for
TezzNative, and 130 ms and 217 decode tokens/s for llama.cpp. All 32 output
IDs matched. [Original CUDA capture](../build/verification/tensor-nn-phase5/vram-nsys-baseline.csv) · [FP16 CUDA capture](../build/verification/tensor-nn-phase5/vram-nsys-fp16.csv) · [Dense CUDA capture](../build/verification/tensor-nn-phase5/vram-dense-dense.csv) · [Packed-Q8 comparison](../build/verification/tensor-nn-phase5/vram-dense-matched-q8.json)

On ARM64 WSL, the INT8 dot-product path shares activation loads across pairs
of output columns for multi-row projections. The 97-token Qwen2 prompt reached
its first token in 1,429 ms, down from 1,766 ms. TezzNative's two builds
produced the same eight IDs. llama.cpp took 358 ms and differed from the third
output token. Single-row decode keeps its existing kernel. On the matched
five-token prompt it reached 44.8 tokens/s compared with 72.7 for llama.cpp.
[ARM64 comparison](../build/verification/tensor-nn-phase5/vram-arm64-int8.json)

The serving follow-up added elapsed prefill and decode counters and an optional
time target for interleaved prompt waves. The scheduler guarantees at least one
prompt chunk and checks the clock between chunks. In three 37-request trials at
2.4 requests/s, throughput was 76.32–76.42 tokens/s and p95 inter-token latency
was 119–121 ms. All output IDs matched. The time target did not materially
increase throughput in this workload. With a 95% device usage target, the
runtime allowed about 9.65 GiB of additional tensor storage after model load.
Sampled peak device use was about 1.52 GiB out of 12 GiB. Allocations grew with
actual work. [Serving trace](../build/verification/tensor-nn-phase5/vram-prefill-wave-65.json)

After the dense CUDA change, both engines served all 1,184 expected tokens
using the same Q8_0 source weights and an offered load of 2.4 requests/s.
TezzNative reached 76.90 tokens/s, with p95 first-token and inter-token times
of 281.21 and 14.07 ms. llama.cpp reached 78.11 tokens/s, with p95 times of
90.08 and 3.95 ms. Peak device memory above each run's idle baseline was 864
MiB for TezzNative and 729 MiB for llama.cpp. TezzNative used 1,554 MiB at
the device-wide peak out of 12,288 MiB. These are equal-load runs. The earlier
FP32-expanded comparison below measures different resident weight formats and
offered request rates. A separate 1% CUDA target correctly rejected generation
when there was zero tensor headroom.
[TezzNative packed trace](../build/verification/tensor-nn-phase5/vram-dense-served-tezz.json) · [llama.cpp packed trace](../build/verification/tensor-nn-phase5/vram-dense-served-llama.json)

The higher-load TezzNative sweep served 89.17, 95.23, and 98.27 tokens/s
at 2.8, 3.0, and 3.2 requests/s. Each of the 73-request runs matched all
2,336 output IDs. At 3.2 requests/s, p95 first-token and inter-token times
were 1,051 and 105 ms, within the 2,000 and 150 ms limits. Peak added device
memory was 1,331 MiB. The previous qualifying build reached 76.23 tokens/s
at 2.4 requests/s. At the same 3.2 requests/s, llama.cpp reached 103.16
tokens/s with p95 times of 86 and 4 ms and 729 MiB peak added VRAM. It
also reached 128.75 tokens/s at 4.0 requests/s with p95 times of 91 and 4 ms.
All 2,336 expected output IDs matched in both packed-Q8 reference trials.
[TezzNative at 3.2 requests/s](../build/verification/tensor-nn-phase5/vram-dense-serving-3.2.json) · [llama.cpp at 3.2 requests/s](../build/verification/tensor-nn-phase5/vram-dense-llama-3.2.json) · [llama.cpp at 4.0 requests/s](../build/verification/tensor-nn-phase5/vram-dense-llama-4.0.json)

On the GTX 1650, stories42M CUDA-first QLoRA completed 12 batches in 18.06–18.51 s,
compared with 18.04 s for explicit CUDA and 55.98 s for measured automatic
placement. Measured placement spent 37.63 s on calibration. All three produced
the same reported held-out cross-entropy of 1.01088. CUDA-first attempts the
actual training step, retries on CPU after a budget rejection, and keeps the
fully measured placement policy available for longer or mixed-device jobs.
[CUDA-first trace](../build/verification/tensor-nn-phase5/vram-training-gtx1650-cuda-first.log) · [Measured trace](../build/verification/tensor-nn-phase5/vram-training-gtx1650-measured.log)

- CPU and CUDA generation accept `--kv-page-rows N` with page sizes from 1 through 256 rows. A request allocates pages as tokens are consumed and releases them on completion, error, EOS, or cancellation. Attention reads pages directly with FP32, FP16, or INT8 storage. The scoped memory limit includes temporary tensor buffers and the CUDA page directory. The contiguous cache remains the default and CUDA Graph replay requires it.
- `nn.serving.serve` accepts one frozen decoder, shared generation options, and callbacks for receiving tokenized prompts, emitting tokens, and completing requests. It admits new requests into available slots between decode steps. Each request has its own context position, page table, output limit, and completion status. The SDK supports up to 32 active requests on one caller thread, with aggregate host and CUDA tensor limits. The scheduler retries a failed shared decode with a narrower batch and releases pages when each request completes. Prompt prefill uses the regular chunked executor.
- `nn.serving.serve_cached` adds opt-in limits for retained prefixes and idle private pages. It shares the longest matching complete pages by exact token ID, and it can reuse the first prediction for a prompt that ends on a cached page boundary. It transfers released private pages to waiting requests. Retained storage is scoped to one serving invocation and one frozen model. The prefix limit accounts for token IDs and referenced KV payload, including shared bytes in each entry. Prefix entries are evicted by least recent use. Memory pressure drops retained cache entries and retries. Active requests keep references to their shared pages until completion.
- `generate --draft ARCHIVE` opts into speculative decoding. The draft proposes tokens and the target verifies them in a single decode tile. With sampling enabled, the target draws for each absolute position with the same seed as ordinary decoding. A matching draft token is accepted. A mismatch emits the target draw and discards the speculative suffix from both caches. Use `--draft-tokens` for the maximum lookahead and `--draft-cpu 1` to place the draft on CPU with a CUDA target. The runner checks token IDs and uses the smaller context limit. Cache and workspace limits cover both models. The stats report proposal and acceptance counts, verification steps, and time spent drafting and verifying.
- `generate --lookup-tokens N` drafts from matching token spans in the prompt and committed output. It searches the last 8,192 tokens for a matching suffix of three through eight tokens and verifies the proposed continuation with the target. It grows the lookahead after accepted batches and gives the target eight single-token steps after a first-token rejection. This mode uses one model.

On Windows ARM64, the Q8 stories15M decoder matched 32 greedy output tokens against the contiguous cache for FP32, FP16, and INT8 at page sizes 3, 8, 16, and 32. For the eight-row INT8 profile, peak scoped host tensor allocation fell from 636,000 to 339,968 bytes. A separate 100-token request cancelled after its first token and used 29,952 bytes of KV pages.

On the Intel i5-12400F, stories42M with INT8 dot products and an INT8 cache matched 48 greedy output tokens after a 529-token prompt in four paired trials. The 16-row pages lowered peak scoped host tensor allocation from 5,781,504 to 5,363,712 bytes. Median elapsed generation time was 1.95 seconds with the contiguous cache and 1.96 seconds with paging. Both profiles used four CPU threads.

On the RTX 3060, TinyLlama matched 40 greedy output tokens with FP32, FP16, and INT8 caches at page sizes 7, 16, and 64. A 2,025-token prompt and 23-token continuation matched the contiguous INT8 cache and reached 27,011,072 scoped CUDA tensor bytes with 32-row pages. An automatic CUDA request allowed 256 output tokens and stopped after its first token using one 95,744-byte cache page across the model's layers.

**Continuous batching on RTX 3060.** `benchmarks/tezz/serving_decoder.tn` compares one and four active requests on TinyLlama Q8 using 16-row INT8 pages. The six prompts produced the same 273 token IDs at both limits. The table reports medians of three paired runs after warmup. Request times start at admission, and the wall time covers all six requests with the model already loaded.

| Active request limit | Elapsed time | Aggregate output | Longest first-token wait | Longest request completion | Scoped CUDA tensor peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 7.35 s | 37.1 tokens/s | 147 ms | 1.29 s | 3,075,072 B |
| 4 | 4.96 s | 55.1 tokens/s | 145 ms | 3.43 s | 5,564,416 B |

The wider batch improved aggregate throughput by 48.4% and increased completion latency for the slowest request. Request admission and cancellation passed CPU and CUDA regressions with all three cache formats.

**Shared prefixes on RTX 3060.** The serving benchmark's `prefix` workload submits six TinyLlama requests with a shared 80-token prefix and a four-request limit. In three paired trials, the cache reused 400 prompt tokens and eight private pages while matching all 273 generated token IDs. Median batch time fell from 7.21 s to 5.24 s and peak scoped CUDA tensor memory fell from 9,011,200 to 6,521,856 bytes. The median of the longest first-token waits fell from 518 ms to 368 ms. The benchmark uses 16-row INT8 pages.

With stories15M as the draft, all tested RTX 3060 speculative runs matched the 48 greedy output tokens from the target alone. Four-token lookahead accepted 30 of 53 proposed tokens for stories42M and 17 of 91 for TinyLlama. Times are medians of three trials and include prefill with both archives already loaded.

| Target | Target alone | CUDA draft, lookahead 2 | CUDA draft, lookahead 4 | CPU draft, lookahead 4 |
| --- | ---: | ---: | ---: | ---: |
| stories42M Q8 | 0.231 s | 0.337 s | 0.332 s | 0.692 s |
| TinyLlama Q8 | 1.281 s | 1.490 s | 2.054 s | 2.523 s |

Speculation stays opt-in. Both targets spent more time drafting and verifying than they saved in target decode on this prompt.

**Prompt lookup on RTX 3060.** On TinyLlama Q8 with a contiguous INT8 cache, all three workloads matched all 96 greedy output tokens across three paired trials. The dialogue repeats `Alice: Yes. Bob: No. ` twenty times and ends with `Alice:`. The log repeats `INFO worker 1 ready. INFO worker 2 ready. ` twenty times and ends with `INFO worker`. The prose prompt is “Once upon a time a little blue bird flew over the hill and listened to the sound of the river.” Decode rates exclude the first token and use the medians of three paired trials after warmup.

| Prompt | Ordinary decode | Lookup with up to 8 proposals | Accepted / proposed |
| --- | ---: | ---: | ---: |
| Repeated dialogue | 38.0 tokens/s | 107.6 tokens/s | 83 / 83 |
| Repeated log | 36.2 tokens/s | 100.8 tokens/s | 83 / 83 |
| Ordinary prose | 39.6 tokens/s | 39.4 tokens/s | 1 / 7 |

**Matched stories15M decode.** `benchmarks/references/compare_offline_decoders.py` compares native generation to the llama.cpp C++ reference and rejects any prompt or output token mismatch. Both engines loaded the original stories15M FP32 weights and used an FP32 KV cache, greedy decoding, and one CPU thread. All trials matched the five prompt IDs and 48 generated IDs. Rates exclude the first token. Time to first token includes prefill and, for TezzNative replay, graph setup. The llama.cpp reference prefills one token per call and TezzNative batches prefill.

| Device and mode | TezzNative first token | llama.cpp first token | TezzNative decode | llama.cpp decode |
| --- | ---: | ---: | ---: | ---: |
| Intel i5-12400F CPU | 16.34 ms | 7.90 ms | 104 tokens/s | 327 tokens/s |
| RTX 3060 ordinary | 8.93 ms | 31.20 ms | 282 tokens/s | 1,572 tokens/s |
| RTX 3060 with TezzNative CUDA Graph replay | 9.20 ms | 29.88 ms | 560 tokens/s | 1,549 tokens/s |

Each row uses three paired trials after warmup. Create the Tezz archive with the reference trainer's `--import-llama` from the same GGUF as the C++ reference. Use the comparator with `--device cpu` or `--device cuda`, and add `--tezz-cuda-graph` to reproduce the replay profile.

The refreshed Windows x64 and ARM64 MSIs and Linux ARM64 SDK archive passed clean-extraction checks. Their runners matched 24 stories42M tokens across the contiguous FP16 cache, FP16 paging, draft-model speculation with stories15M, and prompt lookup. The x64 run used the RTX 3060 and both ARM64 runs used CPU. Each extracted SDK also type-checked the serving benchmark with prefix reuse.

```powershell
tezz-generate MODEL.tnmodel cpu 48 "Once upon a time" --kv-int8 1 --kv-page-rows 16 --stats 1
tezz-generate MODEL.tnmodel cuda 48 "Once upon a time" --kv-int8 1 --kv-page-rows 16 --draft DRAFT.tnmodel --draft-tokens 2 --stats 1
tezz-generate MODEL.tnmodel cuda 48 "Once upon a time" --kv-int8 1 --lookup-tokens 8 --stats 1
tezzc buildexe benchmarks/tezz/serving_decoder.tn serving_decoder.exe --verify
.\serving_decoder.exe MODEL.tnmodel cuda
.\serving_decoder.exe MODEL.tnmodel cuda prefix
```

**Qwen2.5 Instruct.** The GGUF importer converts Qwen2's query and key rotary layout at packaging time and loads its projection biases. The archive retains ranked byte-BPE merges, the Unicode pre-tokenizer profile, and control IDs. The official Qwen2.5-0.5B-Instruct Q8_0 model matched llama.cpp on all 61 IDs in a fixture containing contractions, Unicode, digits, repeated whitespace, and line breaks. A five-token raw prompt produced the same first 12 greedy IDs on ARM64 CPU, Intel CPU, and RTX 3060. The RTX 3060 also matched those IDs with packed integer weights and paged KV and with CUDA Graph replay. The Tezz Q8 export reblocks the original GGUF weights. These runs check output parity for the tested prompt. [Official Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5d/qwen2.5-0.5b-instruct-q8_0.gguf)

```powershell
tezzc buildexe benchmarks/references/train_stories260k.tn import_decoder.exe --verify
.\import_decoder.exe --import-qwen2-q8 MODEL.gguf MODEL.tnmodel
tezzc buildexe TEZZ/examples/generate.tn generate.exe --verify
.\generate.exe MODEL.tnmodel auto 32 "What is the capital of France?" --qwen-chat 1 --stats 1
```

The Qwen2.5 chat formatter adds an optional system message and alternating user and assistant messages before the next assistant header. The CLI formats a single user turn. The formatter encodes control markers explicitly and tokenizes message contents as literal text. The pinned llama.cpp reference matched all 36 IDs in the formatted prompt and all 4,695 IDs in a separate 10,169-byte mixed Unicode test. The model returned “The capital of France is Paris.” and stopped on EOS on Windows ARM64, Linux ARM64, and RTX 3060.

Storing vocabulary text in shared blocks cut the full GGUF tokenizer and chat verification in bytecode to 29.2 s on Windows ARM64. The initial run was stopped after eight CPU minutes. The same full fixture passed in 33.8 s on Windows x64. Native and bytecode checks also accepted a small valid Qwen2 tokenizer and rejected a malformed merge table.

In two timed trials after warmup, TezzNative expanded the Q8_0 source to FP32 and llama.cpp used the original packed weights. Both matched all five prompt IDs and 12 output IDs with FP32 KV storage. Median decode rates on the Intel CPU were 3.5 tokens/s for TezzNative and 30.2 for llama.cpp. On RTX 3060 with TezzNative CUDA Graph replay, the rates were 38.5 and 258.3 tokens/s. The RTX median first-token times were 47.0 and 61.2 ms. [Qwen2.5 benchmark log](../build/verification/tensor-nn-phase0/closure/intel-phase5-qwen-fp32.log)

**DirectML and QNN.** Build the Windows runtime with `-DTN_DIRECTML=ON` and set `TN_DIRECTML_INCLUDE_DIR` to the ONNX Runtime C headers. `nn.directml.open` takes the absolute path of the DirectML-enabled ONNX Runtime DLL, the ONNX model path, and a hardware GPU ordinal. Models have one fixed-size FP32 input and one fixed-size FP32 output. The runtime disables CPU fallback and enumerates D3D12 hardware adapters. Native and bytecode tests executed the ONNX ReLU graph on Adreno X1-85 and RTX 3060, checked repeated output values, and rejected invalid ordinals, sizes, and handles. On Adreno, 40 more evaluations passed across two sessions and four callers. The separate QNN test executed the quantized ReLU graph on one Qualcomm HTP NPU. [DirectML ONNX Runtime provider](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) · [QNN provider evidence](../build/verification/tensor-nn-phase5/qnn-msys/results.json)

**Direct3D 12 training.** Build with `-DTN_D3D12_TENSOR=ON` on Windows. Open a thread-local scope with `nn.d3d12.begin(ordinal, staging_bytes)` and release it with `nn.d3d12.end()` on the same thread. Host-backed FP32 tensors can run tiled matrix multiplication, affine forward with bias, both matrix adjoints, ReLU forward and backward, and SGD without momentum or decay on the selected hardware GPU. The scope tracks dispatch counts and the peak logical bytes in its upload, device output, and readback buffers. Tensor storage remains host-backed, so each accelerated operation stages its inputs and reads back its result. Unsupported operators, dtypes, and layouts retain their existing execution paths. An eligible dispatch that exceeds the staging limit fails and the training step rolls back.

For a GPU-resident model, open `nn.d3d12.begin_resident(ordinal, staging_bytes, tensor_bytes)` and upload row-major tensors explicitly. Resident matmul, affine layers, their adjoints, ReLU and its gradient, add, MSE and its gradient, column sums, and plain SGD return new handles in the same scope. Release handles with `free_tensor` or close the scope. The resident limit counts logical buffer bytes including alignment of packed values and intermediates held until a batch completes. `resident_stats()` reports live and peak buffer bytes, upload and readback bytes, dispatches, and compute submissions.

`record()` and `commit()` submit dependent operations as one command list. `cancel()` discards pending results without dispatching them. A failed operator invalidates the pending batch, and explicit transfers are available between batches. `dense_mse_step` batches an affine model's forward pass, optional ReLU, MSE backward, and SGD, returning a new parameter pair. The 80-step regression exercised 482 dispatches in 82 submissions, including the final evaluation. It verified zero uploads and readbacks during training, a final MSE below 0.025, and parameter preservation on a resident budget failure.

- `convolution` and `convolution_backward` run grouped 1D, 2D, and 3D convolution and their transposed forms. They handle per-axis stride, padding, dilation, and transposed output padding. Inputs flatten NCL, NCHW, or NCDHW after the batch axis. Forward filters put output channels first. Transposed filters put input channels first. Backward returns input, filter, and bias gradients.
- `attention` and `attention_backward` implement scaled dot-product attention with separate query and key lengths, grouped query heads, a causal offset, and broadcast or per-query additive masks. They compute gradients for Q, K, and V. A fully masked row produces zero output and zero gradients. Small workloads can cache dense scores and probabilities. When that workspace would exceed 8 MiB or the remaining resident budget, the runtime recomputes probabilities from three FP32 statistics per query row. This makes scratch storage linear in the number of query rows. The computation still evaluates the visible query–key pairs.
- `cast_format`, `upload_bits`, and `download_bits` manage packed FP16 and BF16 storage. Kernels read FP32, FP16, and BF16 buffers and use FP32 accumulation and outputs. Explicit casts round to nearest even, preserve FP16 overflow and subnormal encoding, and support mixed storage formats across operands.
- `optimizer_state`, `sgd_momentum`, and `adamw` keep FP32 parameter updates and moments on the GPU. Each update returns a new parameter and state, including the step number. Free previous state with `free_moments` after a successful commit. The optimizer regression also verifies that partial GPU allocation failure preserves the input parameter and both moments.
- `begin_auto(staging_bytes, tensor_bytes, minimum_work)` selects an adapter that fits the requested budgets and routes eligible host-backed operators by their estimated work. Covered paths include matrix and activation kernels, typed Conv2D and SDPA forward and backward, and momentum SGD and AdamW. The scope falls back to CPU for unsupported layouts, small work, and exhausted staging or resident budgets. A return of `0` opens the GPU scope, `1` selects CPU execution, and `-1` rejects invalid settings. Explicit CUDA tensors keep their CUDA placement. [SDK API](../TEZZ/lib/nn/d3d12.tn) · [Hardware regression](../TEZZ/tests/regression/sdk_ai/nn_d3d12_training.tn)
- `begin_profile(staging_bytes, tensor_bytes, D3D12Placement{...})` sets separate crossover thresholds for matrix multiplication, convolution, and attention forward and backward, plus elementwise operations and optimizer steps. Zero keeps an operator family on CPU. Matrix work is `M*N*K`, convolution work is output elements times input channels and filter area, attention work is query elements times key length, and elementwise and optimizer work is the element count. Staged Conv2D, SDPA, and optimizer paths now upload, compute, and read back in one queue submission per operator. `queue_submissions()` includes copies and compute. The combined upload and readback allocation is checked against the staging budget before recording. [Placement benchmark](../benchmarks/tezz/d3d12_placement.tn)

Native and bytecode tests passed on Adreno X1-85 and RTX 3060. On Adreno, the `385 × 257` by `257 × 321` matrix fixture took a median of 16.17 ms on the GPU and 32.82 ms on the CPU, including both adjoints. The five timed runs followed one warmup per profile and checked the output and gradient values. The GPU peak was 1,714,472 logical staging bytes. [Adreno timing log](../build/verification/tensor-nn-phase5/d3d12-matrix-bench-arm64.txt)

The resident dense fixture used 64 samples, 48 inputs, and 32 outputs. Over five trials of 96 steps, median step time fell from 1.94 ms with six submissions to 1.51 ms with one submission on RTX 3060, and from 1.38 ms to 1.12 ms on Adreno X1-85. Both modes used the same resident buffers and kernels and produced a final MSE of 0.165691. [Benchmark source](../benchmarks/tezz/d3d12_resident_dense.tn) · [RTX 3060 timing log](../build/verification/tensor-nn-phase0/closure/intel-d3d12-resident-bench.log) · [Adreno timing CSV](../build/verification/tensor-nn-phase5/resident-dense-adreno.csv)

A 96-step GPU-resident training fixture composed attention, convolution, both backward passes, and AdamW. It dispatched 1,536 kernels with one submission per step and no training-loop uploads or readbacks. Final MSE was about 0.000238 on both Adreno X1-85 and RTX 3060. [Adreno training log](../build/verification/tensor-nn-phase5/d3d12-resident-train-smoke.log) · [RTX 3060 training log](../build/verification/tensor-nn-phase0/closure/intel-d3d12-resident-train-smoke.log)

The low-memory attention regression compared streamed and dense outputs and Q/K/V gradients for causal, masked, grouped-query attention with FP16 keys and a BF16 mask. On Adreno, peak logical resident bytes fell from 54,232 to 3,544 on that fixture. Both Windows GPUs also passed a 1,025-token forward and backward regression under a 128 KiB resident limit, with no host transfers inside the operation. It peaked at 110,700 logical bytes on Adreno. [Memory measurements](../build/verification/tensor-nn-phase5/streamed-attention-memory.log) · [Adreno native and bytecode results](../build/verification/tensor-nn-phase5/streamed-d3d12-win-final/results.json) · [RTX 3060 native and bytecode results](../build/verification/tensor-nn-phase0/closure/intel-d3d12-training-test.log)

**Placement crossover on both Windows machines.** The native benchmark checked the outputs, gradients, and actual GPU submission counts for 40 workload and size combinations. Each CPU and GPU lane ran one warmup and five timed trials. Timings include host transfers for the GPU lanes and exclude input preparation. Each CPU baseline is local to its GPU. The table reports median wall time for the largest shape tested in each family. [Benchmark source](../benchmarks/tezz/d3d12_placement.tn) · [Adreno raw trials](../build/verification/tensor-nn-phase5/placement-adreno-final.csv) · [RTX 3060 raw trials](../build/verification/tensor-nn-phase0/closure/placement-rtx3060-final.csv)

| Host-backed fixture | Adreno host CPU | Adreno X1-85 | Intel host CPU | RTX 3060 |
| --- | ---: | ---: | ---: | ---: |
| 512-square matmul | 24.48 ms | 17.29 ms | 34.66 ms | 1.29 ms |
| 512-square matmul with both gradients | 132.55 ms | 41.11 ms | 146.00 ms | 4.49 ms |
| Conv2D at 96 × 96 with gradients | 1.99 ms | 16.59 ms | 1.34 ms | 8.13 ms |
| 256-token SDPA with gradients | 3.05 ms | 7.48 ms | 2.51 ms | 5.57 ms |
| 131,072-element ReLU | 0.171 ms | 0.569 ms | 0.028 ms | 0.195 ms |
| 131,072-element AdamW | 0.425 ms | 4.04 ms | 0.492 ms | 3.73 ms |

The earliest tested square-matrix crossover was size 256 on Adreno and 128 on RTX 3060, for both forward-only and forward-plus-backward. Matching starting `matrix` and `matrix_gradient` thresholds are 16,777,216 and 2,097,152 work units respectively. CPU execution won every tested host-backed convolution, attention, elementwise, and AdamW shape, so use zero for those profile fields on comparable workloads. Batching staging still cut the 256-token SDPA training-path median from 10.59 ms to 7.48 ms on Adreno and from 8.41 ms to 5.57 ms on the RTX 3060. The explicit resident API remains available for workloads that chain those operations on the GPU. [Adreno pre-batching trials](../build/verification/tensor-nn-phase5/placement-adreno.csv) · [RTX 3060 pre-batching trials](../build/verification/tensor-nn-phase0/closure/placement-rtx3060.csv)

The placement-profile regression verified separate forward and gradient choices, budget fallback, and transfer batching in native and bytecode on both GPUs. The latest Windows ARM64 build passed all 78 SDK AI and 130 tensor-core checks. Linux ARM64 passed the six focused tests covering the disabled backend. [Windows ARM64 SDK results](../build/verification/tensor-nn-phase5/placement-sdk-win/results.json) · [Windows ARM64 tensor-core results](../build/verification/tensor-nn-phase5/placement-core-win/results.json) · [Linux ARM64 results](../build/verification/tensor-nn-phase5/placement-batched-linux-final/results.json) · [RTX 3060 hardware tests](../build/verification/tensor-nn-phase0/closure/intel-d3d12-training-test.log)

**Distributed training.** `nn.distributed.train_cross_entropy` and `train_mean_squared_error` take a list of distinct local devices. The first owns the model and optimizer. Use `-1` for one CPU lane and nonnegative ordinals for CUDA. With multiple devices, supply a host batch and a batch-independent model. The scheduler accumulates sample-weighted gradients on replicas, reduces them into the primary, and commits one optimizer step. Checkpoints persist the primary model and optimizer. Temporary allocations share the training profile's host and aggregate CUDA budget. Uncapped CUDA lanes pack gradients and use peer access when the driver can enable it. Incompatible adapters use a bounded host staging buffer. Explicit budgeted profiles retain the per-parameter reduction path.

**Training across hosts.** Load the same checkpoint on all workers and assign each a distinct contiguous range within the global batch. `nn.distributed_files.save_shard` accepts the worker's local inputs and writes a sample-weighted FP32 gradient artifact without advancing the worker's optimizer. Give each attempt a fresh positive round token. Exchange the artifacts over a trusted transport such as SFTP. `commit_round` validates the model layout, precision, optimizer step, token, shapes, checksum, and full batch coverage before committing a single optimizer update. It reads contributions by parameter under a caller-supplied artifact size limit. Missing, overlapping, corrupt, and stale contributions preserve the last committed state. A coordinator can commit once and redistribute its checkpoint, or every replica can commit the same ordered set of contributions. This API currently accepts deterministic, batch-independent models. [Gradient exchange API](../TEZZ/lib/nn/distributed_files.tn) · [Regression and hardware fixture](../TEZZ/tests/regression/sdk_ai/nn_distributed_files.tn)

**Cross-host hardware verification.** CUDA builds targeted compute capability 8.6 for the RTX 3060 and 7.5 for the GTX 1650. Both GPUs computed gradients concurrently for an uneven seven-sample batch split into three and four samples. Roles swapped each round. Both GPUs reduced all contributions and applied AdamW locally for four rounds, alternating mean squared error and cross-entropy. Each process reloaded the preceding checkpoint, and the resulting weights, optimizer moments, and losses matched the full-batch CPU reference. The two GPU checkpoints had matching SHA-256 hashes at every step. The 368 bytes of gradient artifacts per round come from a small correctness fixture. [Replicated rounds](../build/verification/tensor-nn-phase5/nvidia-pair/replicated-rounds.log) · [GTX 1650 CUDA checks](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-cuda.log) · [GTX 1650 Direct3D 12 checks](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-d3d12.log) · [RTX 3060 CUDA checks](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-cuda.log) · [RTX 3060 Direct3D 12 checks](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-d3d12.log)

The native fixture accepts `init checkpoint`, `worker checkpoint output first count token`, `commit checkpoint shard0 shard1 output token`, and `verify checkpoint0 checkpoint1`. Set `TEZZ_DISTRIBUTED_COORDINATOR_CUDA=1` to apply the update on CUDA ordinal 0. The fixture checks each commit against a full-batch CPU update before publishing the new checkpoint. [Checkpoint hashes](../build/verification/tensor-nn-phase5/nvidia-pair/checkpoint-sha256.txt)

Each NVIDIA host passed all 80 SDK AI and 130 tensor-core checks with CUDA and Direct3D 12 enabled. The new SDK suite also passed all 80 checks on Windows ARM64 and Linux ARM64. The local gradient exchange regression verifies partial coverage, duplicate ranges, packet size limits, checksum damage, stale replay, and preservation of the optimizer on rejection. [GTX 1650 SDK AI](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-sdk_ai.json) · [GTX 1650 tensor core](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-tensor_core.json) · [RTX 3060 SDK AI](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-sdk_ai.json) · [RTX 3060 tensor core](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-tensor_core.json)

The GTX 1650 completed the same 400-sample Direct3D 12 placement sweep. Against its Ryzen 5 5600H CPU, the earliest tested square matmul crossover was 128 × 128 for forward and forward-plus-backward. At 512 × 512, median latency with both gradients was 184.96 ms on CPU and 15.01 ms on the GTX 1650. The CPU was faster for the tested host-backed convolution, attention, ReLU, and AdamW shapes. [GTX 1650 timing trials](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-placement.log)

Replica weights and FP32 copy adjoints use the same peer-first transport as grouped gradient merges. The inter-GPU host fallback copies at most 1 MiB at a time, including transfers from strided tensors. The backward tape follows typed copy edges across device ordinals and restores the caller's CUDA selection. The CPU and RTX 3060 passed distributed training with either device as primary, plus strided copy and gradient checks rooted on CPU and GPU. A simulated two-ordinal C test verified peer and chunked host transport, invalid shapes, allocation failure, and restoration of the current device. Set `TEZZ_TEST_REQUIRE_MULTI_CUDA=1` to require the two-CUDA and CPU-plus-two-CUDA cases. The Intel host exposes one CUDA device and returned the expected unavailable exit code. [Windows x64 hardware log](../build/verification/tensor-nn-phase0/closure/intel-resident-test.log)

**Matched classifier training.** Five trials per engine and device used the same dense and CNN fixtures, batches, FP32 validation thresholds, and exported-weight checks on the i5-12400F and RTX 3060. Median warm training step times are in microseconds. [Raw measurements](../build/verification/tensor-nn-phase5/training-raw.json)

| Fixture and device | TezzNative | PyTorch | LibTorch |
| --- | ---: | ---: | ---: |
| Dense, Intel CPU | 42.1 | 313.2 | 85.6 |
| Dense, RTX 3060 | 414.2 | 1,084.9 | 720.3 |
| CNN, Intel CPU | 198.5 | 816.5 | 347.5 |
| CNN, RTX 3060 | 494.0 | 1,490.9 | 850.0 |

**Matched combined CPU–CUDA training.** The Intel i5-12400F and RTX 3060 ran the same FP32 classifier fixtures on CPU, CUDA, and an even CPU–CUDA split. CPU and GPU each trained on 16 dense samples or eight CNN samples per step. The GPU owned the optimizer. Each lane's mean gradient was weighted by its sample fraction before one SGD update. All 90 trials met the same validation targets and step counts. The largest PyTorch-to-TezzNative exported-weight difference was (5.96 × 10^{-8}). [Raw trials](../build/verification/tensor-nn-phase5/verified-combined-training-raw.json) · [Full CSV](../build/verification/tensor-nn-phase5/verified-combined-training-summary.csv)

| CPU–CUDA fixture | Engine | Median warm step | Samples/s | Median time to target | Peak host memory | Sampled GPU growth |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Dense | TezzNative | 1.345 ms | 23,795 | 21.46 ms | 295 MiB | 97 MiB |
| Dense | PyTorch | 1.803 ms | 17,745 | 55.28 ms | 914 MiB | 149 MiB |
| Dense | LibTorch | 1.009 ms | 31,724 | 44.44 ms | 704 MiB | 149 MiB |
| CNN | TezzNative | 1.490 ms | 10,735 | 15.19 ms | 295 MiB | 97 MiB |
| CNN | PyTorch | 2.132 ms | 7,504 | 42.64 ms | 942 MiB | 161 MiB |
| CNN | LibTorch | 1.346 ms | 11,888 | 31.18 ms | 753 MiB | 151 MiB |

TezzNative reached the validation target sooner on both combined fixtures. LibTorch completed their warm steps faster. For these small batches, TezzNative's CPU-only and CUDA-only warm steps were faster than its combined steps. GPU growth is the maximum increase above the device-wide baseline sampled every 25 ms. The CSV also reports gradient join timing, which includes framework-specific waits and reduction work. Reproduce the benchmark with `compare_classifiers.py --cuda --combined --sample-gpu --iterations 5`.

**Matched continuous serving.** The same RTX 3060 ran the original stories260K FP32 weights, 128-token context, FP32 KV storage, greedy decoding, and four active request slots. Both engines used the same input IDs and emitted all 19,200 expected output IDs across the two schedules. The workloads requested 32 output tokens each and disabled prefix caching. TezzNative ran one continuous batch scheduler on Windows x64. vLLM 0.10.2 ran its eager FlexAttention backend on Linux x64 under WSL. Timing starts at the scheduled arrival and excludes model load and warmup. TezzNative timestamps the emit callback and vLLM timestamps delivery to its local Python client. [TezzNative 12 requests/s](../build/verification/tensor-nn-phase5/serving-full-12.json) · [TezzNative 80 requests/s](../build/verification/tensor-nn-phase5/serving-full-80.json) · [vLLM 12 requests/s](../build/verification/tensor-nn-phase5/serving-vllm-12.json) · [vLLM 80 requests/s](../build/verification/tensor-nn-phase5/serving-vllm-80.json)

| Engine | Offered requests/s | Requests | Output tokens/s | p95 first token | p95 inter-token gap | Peak GPU growth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TezzNative | 12 | 120 | 381.2 | 10.9 ms | 9.0 ms | 105 MiB |
| vLLM | 12 | 120 | 67.8 | 43.4 s | 67.8 ms | 170 MiB |
| TezzNative | 80 | 480 | 517.7 | 22.0 s | 14.1 ms | 141 MiB |
| vLLM | 80 | 480 | 69.8 | 201.8 s | 64.2 ms | 170 MiB |

The 80 requests/s run overloaded both engines. These measurements cover the small stories260K model and the tested OS and backend configurations. Use `compare_stories260k_serving.py --engine tezz-batched` with the executable built from `benchmarks/tezz/serving_trace.tn` to reproduce the scheduler lane.

**Regression verification.** Windows ARM64, Linux ARM64, and Windows x64 each passed 78 SDK AI checks and 130 tensor-core checks. Native and bytecode tests on both Windows GPUs covered operator values and gradients, FP16 rounding boundaries, FP32 optimizer state, cancelled batches, and automatic CPU fallback. Ten additional tensor and model fixtures passed with Direct3D 12 automatic placement enabled on Adreno in both execution modes. The simulated two-ordinal transport contract previously passed under AddressSanitizer and UndefinedBehaviorSanitizer on Linux ARM64. [Windows ARM64 SDK results](../build/verification/tensor-nn-phase5/extended-sdk-win-final/results.json) · [Windows ARM64 tensor-core results](../build/verification/tensor-nn-phase5/extended-core-win-final/results.json) · [Linux ARM64 SDK results](../build/verification/tensor-nn-phase5/extended-sdk-linux/results.json) · [Linux ARM64 tensor-core results](../build/verification/tensor-nn-phase5/extended-core-linux/results.json) · [Windows x64 SDK results](../build/verification/tensor-nn-phase5/intel-d3d12-final-sdk_ai.json) · [Windows x64 tensor-core results](../build/verification/tensor-nn-phase5/intel-d3d12-final-tensor_core.json) · [RTX 3060 hardware tests](../build/verification/tensor-nn-phase0/closure/intel-d3d12-training-test.log)

The generation changes passed 80 SDK AI checks each on Windows ARM64, Linux ARM64, RTX 3060, and GTX 1650. Regressions cover prefill chunk boundaries, serving with smaller chunks than a KV page, cancellation before graph setup, and exact Q8 affine results for a partial output tile. Windows ARM64 also passed 130 tensor-core checks and all six Direct3D 12 checks with hardware execution required on Adreno X1-85. [RTX 3060](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-generation-sdk-ai.json) · [GTX 1650](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-generation-sdk-ai.json) · [Adreno](../build/verification/tensor-nn-phase5/generation-adreno-d3d12/results.json)

**Live gradients and synchronized normalization.** `nn.distributed_files.stream_shard` and `commit_streams` use bounded, caller-provided byte streams with the same frame format, checksum, and one-update transaction as the file workflow. Tests cover short writes, short reads, and rollback after a corrupt second shard. Four live CUDA rounds alternated MSE and cross-entropy, sent the gradients over SSH-forwarded streams, and matched the full CPU batch reference. The rank-two FP32 `nn.sync_batch_norm` API exchanges channel reductions for mean, centered variance, and explicit backward. Its CUDA workers checked two and three local rows against an independent five-row reference for activations, local input gradients, and global scale and bias gradients. [Fourth training round](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-live-4-commit.log) · [Live BatchNorm](../build/verification/tensor-nn-phase5/sync-norm-live.log)

**Unified synchronized training.** `nn.distributed_sync.step` uses the model's BatchNorm layers and the regular optimizer. Every rank loads the same checkpoint, supplies a local shard, and provides an ordered sum transport. The forward and backward channel reductions handle rank-two inputs and rank-four spatial BatchNorm. Gradients and loss are weighted by the shard's sample count. Each rank stages its optimizer update and votes before committing. A rejected vote restores running statistics and gradient state. The replica configuration requires deterministic layers, matching feature shapes, and a transport that fails pending operations when a peer aborts. The RTX 3060 and GTX 1650 ran both shapes across two hosts. For each shape, the workers rolled back a rejected update and completed two AdamW updates. Losses, every named parameter, running buffers, and optimizer moments matched the CPU full-batch reference within the fixture's tolerances. [Trainer](../TEZZ/lib/nn/distributed_sync.tn) · [Live two-host results](../build/verification/tensor-nn-phase5/synchronized-trainer-live.json)

A second live run trained a 256×256 affine layer followed by BatchNorm. Each rank sent 528,384 gradient bytes per attempt across 18 bounded messages and received the same size in aggregate gradients. Both GPUs rolled back the refused step and matched the CPU reference after two commits. Each committed step took about 3 seconds through the SSH-forwarded sum broker. Enabling `TCP_NODELAY` on the worker sockets left the measured time near 3 seconds. [Wide layer run](../build/verification/tensor-nn-phase5/synchronized-trainer-wide.log) · [TCP_NODELAY run](../build/verification/tensor-nn-phase5/synchronized-trainer-wide-nodelay.log)

**Sparse and higher-order differentiation.** `nn.sparse` owns validated CSR row and column indices. CSR by dense multiplication uses native CPU and CUDA kernels with FP32 or FP64 values and a single reverse-mode tape operation. It handles repeated columns and empty rows, and an empty structure produces a zero adjoint for the dense operand. `nn.forward_ad` provides differentiable JVPs for arithmetic, matmul, affine, transpose, sum, mean, ReLU, sigmoid, last-axis softmax, and user-supplied unary rules. Reverse-mode on the tangent reproduced analytic Hessian-vector products. Tests also cover FP64 cancellation and tape rollback when a custom rule fails. [RTX 3060 numeric tests](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-device-sampling-numeric.log) · [GTX 1650 numeric tests](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-device-sampling-numeric.log)

**CUDA sampling throughput.** Each row reports the median decode rate from three trials on one GPU. The runs used the same packed weights, prompt, seed 1729, temperature 0.8, and 32 generated tokens. All modes emitted the same IDs within each profile. Rates exclude first-token time and graph setup time. The ranked profile uses top-k 40 and top-p 0.9. [Qwen2.5-0.5B on RTX 3060](../build/verification/tensor-nn-phase5/rtx3060-device-sampling-bench.json) · [stories15M on GTX 1650](../build/verification/tensor-nn-phase5/gtx1650-device-sampling-bench.json)

| Model and GPU | Profile | Host sampling, tokens/s | Device sampling, tokens/s | CUDA Graph, tokens/s |
| --- | --- | ---: | ---: | ---: |
| Qwen2.5-0.5B, RTX 3060 | Ranked | 41.9 | 50.7 | 103.2 |
| Qwen2.5-0.5B, RTX 3060 | Temperature | 14.3 | 48.7 | 91.0 |
| stories15M, GTX 1650 | Ranked | 119.9 | 146.4 | 620.7 |
| stories15M, GTX 1650 | Temperature | 50.6 | 139.6 | 498.6 |

On the RTX 3060, scoped host tensor allocation in ranked mode fell from 608,064 to 18,432 bytes. The GPU sort raised scoped CUDA allocation from 1,519,616 to 5,206,532 bytes in ordinary decoding. Temperature-only decoding used the same scoped CUDA peak as the host-sampling baseline. Both comparisons exclude the resident model weights.

**Sampled speculation at model scale.** With a repeated prompt, fixed seed, and a 256 MiB scoped CUDA budget, Qwen2.5-0.5B on RTX 3060 and stories15M on GTX 1650 each emitted the same 32 token IDs in ordinary, draft, and prompt-lookup modes. Using the target archive as the draft accepted all 24 proposals on both GPUs. Prompt lookup accepted 16 of 19 proposals on RTX 3060 and one of five on GTX 1650. In these single runs, the same-model draft increased elapsed generation time from 763 to 1,134 ms on RTX 3060 and from 275 to 380 ms on GTX 1650. Prompt lookup took 547 and 269 ms respectively. These timings cover that repeated prompt and one draw per position. [RTX 3060 run](../build/verification/tensor-nn-phase5/rtx3060-sampled-speculation-scale.json) · [GTX 1650 run](../build/verification/tensor-nn-phase5/gtx1650-sampled-speculation-scale.json)

**Current verification.** Windows and Linux ARM64 passed 88 SDK AI checks and 130 tensor-core checks each. Adreno X1-85 passed six Direct3D 12 checks with hardware execution required. The Snapdragon NPU passed the QNN QDQ ReLU inference fixture on its dedicated HTP device with CPU fallback disabled. Both NVIDIA GPUs passed native and bytecode checks for seeded decoding, CSR, forward AD, and synchronized training. The sampling test compares 64 seeded draws on 513 logits against the CPU implementation and checks invalid scores and insufficient workspace. The rebuilt x64 MSI contains both `sm_75` and `sm_86` kernels. Both machines verified 309 manifest hashes, trained and resumed QLoRA with byte-identical checkpoints and exports, and matched all 12 sampled token IDs between ordinary generation and CUDA Graph replay. [Windows ARM64 SDK](../build/verification/tensor-nn-phase5/current-final-sdk-win/results.json) · [Windows ARM64 tensor core](../build/verification/tensor-nn-phase5/current-final-core-win/results.json) · [Linux ARM64 SDK](../build/verification/tensor-nn-phase5/current-final-sdk-linux/results.json) · [Linux ARM64 tensor core](../build/verification/tensor-nn-phase5/current-final-core-linux/results.json) · [Adreno](../build/verification/tensor-nn-phase5/current-final-adreno/results.json) · [Snapdragon NPU](../build/verification/tensor-nn-phase5/current-final-qnn/results.json) · [CUDA numeric checks](../build/verification/tensor-nn-phase5/current-cuda-numeric.log) · [Clean MSI checks](../build/verification/tensor-nn-phase5/current-clean-msi.log)

Both Windows x64 hosts also passed all 88 SDK AI and 130 tensor-core checks with the standard regression configuration. [RTX 3060 host SDK](../build/verification/tensor-nn-phase5/rtx3060-current-x64-sdk_ai.json) · [RTX 3060 host tensor core](../build/verification/tensor-nn-phase5/rtx3060-current-x64-tensor_core.json) · [GTX 1650 host SDK](../build/verification/tensor-nn-phase5/gtx1650-current-x64-sdk_ai.json) · [GTX 1650 host tensor core](../build/verification/tensor-nn-phase5/gtx1650-current-x64-tensor_core.json)

**Sparse layouts and reduced precision.** `nn.sparse.from_coo` accepts unsorted coordinates and `from_csc` accepts compressed columns. Both build an owned CSR topology and retain a permutation so callers supply the values in the original order and receive gradients in that order. Duplicates are summed in the output and each stored value keeps its own adjoint. `matmul_precision` uses native FP16 or BF16 operand storage with FP32 output and adjoints. Existing FP32 and FP64 APIs retain their output types. The native and bytecode tests cover reduced-precision rounding, duplicates, empty rows and structures, freeing topology before backward, and invalid indices. [Sparse API](../TEZZ/lib/nn/sparse.tn) · [RTX 3060 checks](../build/verification/tensor-nn-phase5/extended-cuda-rtx-final.log) · [GTX 1650 checks](../build/verification/tensor-nn-phase5/extended-cuda-gtx-final.log)

**Matched sparse benchmark.** TezzNative CSR and PyTorch 2.8.0 COO used the same FP32 inputs, with 12 stored values per row and a 64-column dense operand. Every output and both adjoints matched exactly, including all 573,440 FP32 values at size 4,096. The table reports the median of 11 measured forward and backward steps on the Intel i5-12400F with one CPU thread and on its RTX 3060. The timers include each engine's sparse operation setup. [Benchmark driver](../benchmarks/references/compare_sparse_matmul.py) · [CPU results](../build/verification/tensor-nn-phase5/matched-sparse-cpu.json) · [CUDA results](../build/verification/tensor-nn-phase5/matched-sparse-cuda.json)

| Device | Rows | TezzNative CSR | PyTorch COO |
| --- | ---: | ---: | ---: |
| CPU | 2,048 | 4.34 ms | 10.92 ms |
| CPU | 4,096 | 9.16 ms | 30.17 ms |
| RTX 3060 | 2,048 | 0.48 ms | 1.33 ms |
| RTX 3060 | 4,096 | 0.61 ms | 1.71 ms |

**Higher-order differentiation.** The FP32 forward-mode path now supports division, reshape, slice, gather, Conv2D, inverse standard deviation, RMSNorm, LayerNorm, SiLU, and tanh. CPU and CUDA tests compare analytic Hessian-vector products for division, duplicate-index gather, convolution with tracked bias, LayerNorm, and the new activations. The CUDA inverse-standard-deviation kernel also keeps the corresponding synchronized BatchNorm calculation on-device. [Forward AD](../TEZZ/lib/nn/forward_ad.tn) · [Analytic regression](../TEZZ/tests/regression/sdk_ai/nn_forward_ad.tn)

**Ranked synchronized training.** `nn.distributed_sync.step_ranked` assigns contiguous shards by rank, including uneven shard sizes. Dropout consumes the same masked samples as a full ordered batch. Replicas agree on their starting RNG state and commit the final state together with the optimizer update. Rank-three and rank-five BatchNorm fixtures matched the full-batch CPU reference for loss, all weights, buffers, optimizer state, and RNG. Duplicate rank and mismatched seed reductions are rejected by the regression. The bounded FP64 reduction accepts a configurable `Reduction.chunk_elements` limit. In the 256×256 live fixture, a 65,536-element chunk reduced gradient messages from 18 to 3 per attempt, with identical transferred bytes and updates. The two-step timing varied over the SSH relay. [Rank-three run](../build/verification/tensor-nn-phase5/ranked-live-rank3.log) · [Rank-five run](../build/verification/tensor-nn-phase5/ranked-live-rank5.log) · [4,096-element chunks](../build/verification/tensor-nn-phase5/ranked-live-wide4096.log) · [65,536-element chunks](../build/verification/tensor-nn-phase5/ranked-live-wide65536.log)

**Interleaved serving prefill.** Set `ServingCacheOptions.prefill_chunks_per_wave` to bound the number of round-robin prompt chunks scheduled after a decode wave. Pending requests own their prompt data, with copies accounted for in the host budget. The default of zero preserves inline prefill. Both devices matched every token across three trials per profile with 48 mixed-length requests. At 24 requests/s, interleaving reduced p95 inter-token gaps from 13.9 to 11.8 ms on RTX 3060 and from 27.1 to 23.2 ms on GTX 1650. It increased p95 first-token latency from 17.6 to 109.8 ms and from 1,140 to 1,734 ms respectively. Throughput was 374.8 versus 372.3 tokens/s on RTX 3060 and 229.9 versus 192.2 tokens/s on GTX 1650. [RTX 3060 trace](../build/verification/tensor-nn-phase5/interleaved-serving/rtx3060-results.json) · [GTX 1650 trace](../build/verification/tensor-nn-phase5/interleaved-serving/gtx1650-results.json)

**Independent sampled draft.** The stories15M draft and stories42M target on RTX 3060 emitted the same 48 IDs as ordinary target sampling for each of three prompts under common 256 MiB host and CUDA tensor budgets. The CUDA draft accepted 26 of 78, 29 of 68, and 23 of 93 proposals. Ordinary decoding produced 197–200 tokens/s, with 78–102 tokens/s using the CUDA draft and 34–44 tokens/s using the CPU draft. The strict llama.cpp comparison for larger architectures detected divergence at output token four in a Qwen trial and token 16 in a TinyLlama trial. Those larger decoder runs did not qualify for a matched throughput result. [Draft trials](../build/verification/tensor-nn-phase5/independent-sampled-draft.json) · [llama.cpp parity results](../build/verification/tensor-nn-phase5/larger-matched-decoder.log)

**Expanded Direct3D 12 sweep.** Adreno X1-85, RTX 3060, and GTX 1650 ran native convolution forward and backward at image sizes 128 and 192, and attention forward and backward at sequence lengths 384 and 512. The placement benchmark checked analytic values and adjoints and verified the expected hardware submissions. [Reproduction fixture](../benchmarks/tezz/d3d12_placement.tn) · [Adreno measurements](../build/verification/tensor-nn-phase5/extended-d3d12-adreno.csv) · [RTX 3060 measurements](../build/verification/tensor-nn-phase5/extended-d3d12-rtx3060.csv) · [GTX 1650 measurements](../build/verification/tensor-nn-phase5/extended-d3d12-gtx1650.csv)

**Clean SDK checks.** The rebuilt x64 MSI passed packaged CUDA sparse and forward AD tests in native and bytecode on both NVIDIA GPUs. The stories260K training checkpoints and offline exports matched across uninterrupted and resumed runs. Ordinary and CUDA Graph replay matched 32 sampled IDs on the secondary archive, using Qwen2.5-0.5B on RTX 3060 and stories15M on GTX 1650. The Windows ARM64 MSI and Linux ARM64 archive passed packaged sparse and forward AD tests and reproduced CPU training, checkpoint resume, and export. The ARM64 packages produced the same 32 stories15M sampled IDs. Linux binaries resolve bundled libraries relative to the executable and publish copied sidecars atomically. Thirty-five repeated native builds in one freshly extracted Linux SDK passed. [x64 package tests](../build/verification/tensor-nn-phase5/extended-package-test.log) · [Windows ARM64 package tests](../build/verification/tensor-nn-phase5/extended-arm64-msi-test.log) · [Linux ARM64 package tests](../build/verification/tensor-nn-phase5/extended-arm64-tar-test.log) · [Repeated Linux builds](../build/verification/tensor-nn-phase5/extended-arm64-package-repeat.log)

Windows ARM64, Linux ARM64, and both Windows x64 hosts passed 88 SDK AI and 130 tensor-core regressions each. Both NVIDIA GPUs passed the hardware-required sparse, forward AD, synchronized training, and generation checks. The Linux ARM64 package passed the full installed-SDK conformance run, including the regression that builds two native executables in a single clean project. [Windows ARM64 SDK](../build/verification/tensor-nn-phase5/extended-final-sdk-win/results.json) · [Linux ARM64 SDK](../build/verification/tensor-nn-phase5/extended-final-sdk-linux/results.json) · [Windows x64 regressions](../build/verification/tensor-nn-phase5/extended-x64-regression.log) · [Linux SDK conformance](../build/verification/tensor-nn-phase5/extended-linux-conformance-full.log)

**Resident Direct3D 12 training.** The 192→256→128 FP32 MLP trained on 256 rows for 24 steps on Adreno X1-85, RTX 3060, and GTX 1650. Batched recording reduced submissions from 336 to 24 and matched the eager path's final loss on each device. Both paths kept training tensors on the GPU throughout the measured steps. Peak resident buffers in the batched path were 2,626,048 bytes. [Adreno](../build/verification/tensor-nn-phase5/resident-mlp-arm64/trials.log) · [RTX 3060](../build/verification/tensor-nn-phase5/nvidia-pair/rtx3060-resident-mlp.log) · [GTX 1650](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-resident-mlp.log)

**Shared-prefix serving.** The stories15M packed Q8 trace used 48 requests with a shared 80-token prefix and 16 generated tokens each. At 16 requests/s on RTX 3060, prefix caching preserved all 768 token IDs and lowered p95 time to first token from 93.0 to 11.6 ms. The trace reused 3,760 prefix rows and reduced peak scoped CUDA tensor allocation from 6.40 to 3.15 MiB. At 6 requests/s the retained prefix raised peak scoped memory from 1.68 to 2.94 MiB and lowered p95 latency from 52.9 to 30.0 ms. On the GTX 1650 at 16 requests/s, output rose from 118.0 to 197.1 tokens/s and p95 time to first token fell from 3,245 to 673 ms. Both schedules on the GTX 1650 matched all baseline token IDs. [RTX 3060 trace](../build/verification/tensor-nn-phase5/live-serving/rtx3060-results.json) · [GTX 1650 trace](../build/verification/tensor-nn-phase5/live-serving/gtx1650-results.json)

**Matched CNN and transformer training.** The CNN used 48 four-channel 32×32 images per step. The transformer used 24 sequences of 64 positions and a width of 128. Twelve training steps reduced the synthetic held-out cross-entropy from 1.379 to 0.00291 for the CNN and from 2.091 to 0.04174 for the transformer. All output checkpoint tensors matched the ARM64 CPU reference within `3e-6` absolute error. Direct3D 12 submitted 278 CNN and 1,042 transformer batches on Adreno X1-85, RTX 3060, and GTX 1650. [Training fixture](../benchmarks/tezz/model_workloads.tn) · [Checkpoint comparison](../benchmarks/references/compare_model_workload_states.py) · [Placement measurements](../build/verification/tensor-nn-phase5/model-workload-results.json)

| Model and GPU | CPU median step | Direct3D 12 median step | CUDA median step | Combined median step |
| --- | ---: | ---: | ---: | ---: |
| CNN · RTX 3060 | 103.60 ms | 132.26 ms | 44.15 ms | 27.63 ms |
| CNN · GTX 1650 | 96.40 ms | 147.38 ms | 57.47 ms | 44.08 ms |
| Transformer · RTX 3060 | 388.89 ms | 221.99 ms | 43.16 ms | 69.93 ms |
| Transformer · GTX 1650 | 424.06 ms | 310.63 ms | 72.89 ms | 79.91 ms |

Combined training assigned one eighth of each batch to the CPU. Medians omit the first step and exclude fixture construction and validation. The CNN benefited from the split on both GPUs. The transformer reached its highest throughput with all samples on CUDA for this shape.

**Cross-host TCP reductions.** `nn.collective_tcp` reuses bounded buffers, validates sequence, phase, and length, and applies the existing FP64 sum in rank order. The caller provides connected sockets, deadlines, and the trusted training network. Ten ranked steps on separate RTX 3060 and GTX 1650 hosts produced byte-identical checkpoints between ranks for each transport. Summing the timed updates for the slower rank, the CNN took 20.7 seconds with the native coordinator and 31.2 seconds with the legacy Python relay over 240 rounds. The transformer moved 23.89 MB of one-way payload per rank over 680 rounds, taking 104.1 seconds with the native coordinator and 118.4 seconds with the legacy relay. Both used the same SSH forwarding and 8,192-element reduction chunks. Truncated frames, incompatible headers, and non-finite sums aborted the group and released both peers. [TCP adapter](../TEZZ/lib/nn/collective_tcp.tn) · [Coordinator fixture](../benchmarks/tezz/collective_server.tn) · [Cross-host results](../build/verification/tensor-nn-phase5/model-workload-results.json) · [Protocol checks](../build/verification/tensor-nn-phase5/verify-collective-tcp.log)

**Source-packed decoder archives.** The Llama and Qwen GGUF importers accept `--import-llama-preserve-q8` and `--import-qwen2-preserve-q8`. These preserve the source blocks, including their FP16 scales, in a version 4 `.tnmodel`. CPU, CUDA, and CUDA Graph replay consume the original affine layout. Qwen2.5-0.5B and TinyLlama packed artifacts stored 680,203,773 and 1,171,824,412 bytes, respectively, around 27% of their FP32 archive sizes. On RTX 3060, ordinary CUDA generation, CUDA Graph replay, and the dense imports matched all 24 generated IDs for each of two prompts per model. The llama.cpp Q8 CUDA reference matched three of the four traces in full and diverged at token 14 on the other Qwen prompt. [Import fixture](../benchmarks/references/train_stories260k.tn) · [Decoder parity traces](../build/verification/tensor-nn-phase5/source-q8-parity.json)

Three interleaved measured rounds per prompt confirmed equal token IDs on the matched traces. Qwen replay reached 127.5 tokens/s with 42.9 ms median time to first token, compared with 277.1 tokens/s and 68.8 ms for llama.cpp. TinyLlama replay reached 72.3–73.7 tokens/s, compared with 204.1–204.7 tokens/s for llama.cpp. Both runners used FP32 KV caches. [Qwen timing](../build/verification/tensor-nn-phase5/strict-qwen-q8.json) · [TinyLlama timing](../build/verification/tensor-nn-phase5/strict-tinyllama-q8.json)

The Qwen divergence at token 14 was reproduced in the llama.cpp CPU and CUDA Q8 paths. With the same GGUF blocks expanded exactly to FP32, llama.cpp CUDA matched all 24 TezzNative tokens on that prompt. The two candidate logits at the divergence were 21.9622841 and 21.9101124 in the FP32 reference and 21.962288 and 21.910116 on the TezzNative ARM64 CPU. The Q8 CUDA reference reversed their order. [Logit probe](../benchmarks/tezz/decoder_logit_probe.tn) · [FP32 reference](../build/verification/tensor-nn-phase5/qwen-logits-llama-f32-cuda.log) · [Q8 reference](../build/verification/tensor-nn-phase5/qwen-logits-llama-cuda.log)

The expanded FP32 reference also matched all 64 generated IDs on both Qwen and both TinyLlama prompts in a warm-up followed by one measured run per prompt. These comparisons hold the weights and FP32 KV precision fixed and verify token quality. [Qwen equality check](../build/verification/tensor-nn-phase5/long-qwen-f32-parity.json) · [TinyLlama equality check](../build/verification/tensor-nn-phase5/long-tinyllama-f32-parity.json)

**Serving within a common latency budget.** The RTX 3060 served the same stories260K FP32 prompts with four concurrent requests and 32 generated tokens per request. Both paths matched every reference token. The highest measured rate satisfying p95 limits of 1,200 ms to first token and 100 ms between tokens was 509.6 tokens/s for TezzNative at 16 requests/s and 61.1 tokens/s for vLLM at 2 requests/s. Those trials ran for 30.1 and 31.4 seconds with p95 first-token latencies of 141.3 and 122.8 ms, respectively. Both engines exceeded the first-token limit at their highest offered loads. These measurements compare the Windows TezzNative scheduler with the WSL eager vLLM configuration for this small FP32 model. [Comparison tool](../benchmarks/references/compare_serving_slo.py) · [Latency and goodput measurements](../build/verification/tensor-nn-phase5/serving-slo-summary.jsonl)

The current compiler passed 88 SDK AI and 130 tensor-core checks on each of Windows ARM64, WSL ARM64, RTX 3060, and GTX 1650. The NVIDIA runs required CUDA for the packed affine regression. [Windows ARM64 SDK checks](../build/verification/tensor-nn-phase5/packed-q8-sdk-win/results.json) · [Linux ARM64 SDK checks](../build/verification/tensor-nn-phase5/packed-q8-sdk-linux/results.json) · [Windows x64 checks](../build/verification/tensor-nn-phase5/packed-q8-full-x64.log)

**Real-image training.** The CNN benchmark now reads bounded batches directly from Fashion-MNIST IDX files. It validates the complete 10,000-image test split and tracks both cross-entropy and classification accuracy. The one-epoch trials each processed all 60,000 training images, including the last partial batch. ARM64 CPU reached 84.04% accuracy in 63.6 seconds of training. Adreno X1-85 Direct3D 12 reached 84.01% in 99.7 seconds. On RTX 3060, CUDA reached 83.99% in 32.8 seconds, and combined CPU–CUDA reached 84.14% in 17.5 seconds. On GTX 1650, CUDA reached 83.97% in 41.2 seconds, and combined CPU–CUDA reached 84.29% in 28.6 seconds. The figures include batch reads and exclude the test-set pass. [Dataset preparation](../benchmarks/references/prepare_fashion_mnist.py) · [Training fixture](../benchmarks/tezz/model_workloads.tn) · [ARM64 CPU](../build/verification/tensor-nn-phase5/arm-fashion-cpu.log) · [Adreno](../build/verification/tensor-nn-phase5/arm-fashion-d3d12.log) · [RTX 3060](../build/verification/tensor-nn-phase5/fashion-final-rtx.log) · [GTX 1650](../build/verification/tensor-nn-phase5/fashion-epoch-gtx.log) · [Fashion-MNIST source](https://github.com/zalandoresearch/fashion-mnist)

The two NVIDIA hosts also processed 6,144 Fashion-MNIST images over 576 collective rounds and exported identical checkpoints. The ranked run reached 55.06% on the test split. A CPU run over the same images reached 59.10%. Single-device and distributed runs used different FP32 reduction orders. A separate ranked edge test processed 1,120 examples, including an uneven 96-example final batch, and again produced identical checkpoints. [Ranked run](../build/verification/tensor-nn-phase5/fashion-collective-results.json) · [CPU run](../build/verification/tensor-nn-phase5/arm-fashion-24-cpu.log) · [Partial batch test](../build/verification/tensor-nn-phase5/fashion-boundary.log)

**Full ranked epoch.** The RTX 3060 and GTX 1650 trained on all 60,000 Fashion-MNIST examples through 5,640 TCP collective rounds. Both ranks finished 235 updates, including the last 96-example batch, and produced byte-identical checkpoints. Both reached 82.97% accuracy and 0.47933 cross-entropy on the 10,000-image test split. The slower rank took 294.2 seconds including batch reads. The RTX 3060 single-host combined run reached 84.14% in 17.5 seconds on this workload. [Epoch results and checkpoint digest](../build/verification/tensor-nn-phase5/fashion-full-ranked.json)

**Streamed decoder training.** The bounded TinyStories fixture contains 512 training and 64 validation rows of 128 tokens from separate official splits. The GTX 1650 ran 24 stories15M QLoRA updates in two processes. It consumed 96 distinct sequences and evaluated 8,192 validation tokens on each pass. Held-out cross-entropy went from 1.47216 to 1.24873 at the resume boundary and ended at 1.27101. The exported CPU archive reproduced the final loss. The peak additional CUDA tensor allocation was 167,191,156 bytes. [Training log](../build/verification/tensor-nn-phase5/sustained-story-resume.log) · [Pinned TinyStories dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64)

**SentencePiece merge throughput.** The tokenizer maintains a bounded priority queue of adjacent merge candidates. It updates the two affected neighbors when a span changes and retains left-to-right tie-breaking. On Windows ARM64, the original merge scan and the heap produced the same 19,741 IDs on 600 test strings. Median tokenization time over three measured passes fell from 1.87 to 1.11 seconds, including process and archive startup. The dataset tokenizer can return a complete line before the fixture generator selects its model-sized training window. Windows ARM64 and WSL ARM64 each passed the 88 SDK AI checks with the updated tokenizer. [Tokenizer timing and equality](../build/verification/tensor-nn-phase5/heap-tokenizer-parity.json) · [Fixture generator](../benchmarks/references/prepare_stories260k_training.py) · [Windows checks](../build/verification/tensor-nn-phase5/sustained-sdk-win/results.json) · [WSL checks](../build/verification/tensor-nn-phase5/sustained-sdk-wsl/results.json)

**Long serving traces.** The version 2 trace encodes a per-request context limit and variable-length prompt IDs. The reader bounds allocations, handles the existing fixed-limit trace format, and supports selecting the cache page size independently of the output length. Source-packed Q8 CUDA prefill now reads adjacent weights along their stored output rows and transposes the shared-memory tile. On the RTX 3060, Qwen matched the expanded FP32 reference on all 32 output tokens at 4,096 and 8,192 input tokens using 128-row pages. TinyLlama matched all 32 output tokens on two prompts at 512 and 1,536 input tokens. The trace reader rejected five malformed inputs, and a legacy trace matched all 32 reference tokens. [Long-context fixture](../benchmarks/references/compare_long_context.py) · [Trace runner](../benchmarks/tezz/serving_trace.tn) · [Qwen verification](../build/verification/tensor-nn-phase5/qwen-long-tuned.json) · [TinyLlama verification](../build/verification/tensor-nn-phase5/tinyllama-long-tuned.json) · [Trace checks](../build/verification/tensor-nn-phase5/validate-trr.log)

**Larger cold serving.** With Qwen2.5-0.5B, 256- and 768-token prompts, and four active slots, both engines matched every reference token at an offered load of 0.7 requests/s. TezzNative produced 17.6 tokens/s with p95 first-token latency of 8.76 seconds and p95 token gap of 502.6 ms. The optimized llama.cpp server produced 23.3 tokens/s at 154.2 ms and 9.7 ms. The llama.cpp run used CUDA, continuous batching, and FP32 KV. The coalesced Q8 tile matched every token in a separate 16-request A/B and changed median admitted-to-first-token time from 1,235.2 to 1,231.3 ms. The measured change was small relative to the serving gap. [Cold serving trials](../build/verification/tensor-nn-phase5/sustained-slo-summary.jsonl) · [Q8 baseline](../build/verification/tensor-nn-phase5/sustained-kernel-tuned-baseline.json) · [Q8 coalesced](../build/verification/tensor-nn-phase5/sustained-kernel-tuned.json) · [llama.cpp server controls](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

**Prefix-cached Qwen serving.** At p95 limits of 2,000 ms to first token and 150 ms between tokens, TezzNative sustained 32.4 tokens/s and llama.cpp sustained 127.9 tokens/s on the highest qualifying loads tested. The traces ran for about 30 seconds on the RTX 3060 with four active slots and the same four 256-token prompts. Both started measurement with empty prefix caches and filled them during their runs. TezzNative ran from the source-packed Q8 archive and measured 1,648.6 ms first-token p95, 77.8 ms between tokens, and 893 MiB of peak additional GPU memory. The llama.cpp loopback HTTP server ran the same weights expanded to FP32 and measured 44.9 ms, 10.6 ms, and 2,069 MiB. Both used FP32 KV and generated every reference token. [Serving harness](../benchmarks/references/compare_stories260k_serving.py) · [Latency and memory comparison](../build/verification/tensor-nn-phase5/aligned-prefix-slo.jsonl)

**Dense Qwen3.** `--import-qwen3` and `--import-qwen3-preserve-q8` accept supported dense Qwen3 GGUF models with the Qwen byte BPE tokenizer. Attention can project to a width different from the residual stream. The importer interleaves Q and K weight rows and their per-head RMS scales for the runtime's rotary layout. The versioned CUDA Graph descriptor carries the wider projections and Q/K scales alongside the existing descriptor ABI. Qwen3-0.6B uses a 1,024-wide residual stream and a 2,048-wide query projection. Its source-packed Q8 archive matched the same GGUF weights expanded to FP32 in llama.cpp on two 24-token CUDA Graph prompts and one eight-token CPU prompt. [Importer](../benchmarks/references/train_stories260k.tn) · [Model weights](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/23749fe) · [llama.cpp Qwen3 implementation](https://github.com/ggml-org/llama.cpp/blob/master/src/models/qwen3.cpp) · [CUDA check](../build/verification/tensor-nn-phase5/qwen3-offline.json) · [CPU check](../build/verification/tensor-nn-phase5/qwen3-cpu.json)

The task check used four 792-token inventory prompts with known answers and 16 generated tokens each. Both four-request serving paths matched all 64 llama.cpp output token IDs. Qwen3 answered three of four questions correctly. It returned `cobalt` for a parcel marked `amber`, and both runtimes produced the same incorrect answer. The context check matched all 32 continuations at each of 1,024 and 2,048 input tokens. On the RTX 3060, a seeded sample with temperature 0.8, top-k 24, and top-p 0.9 matched all 24 token IDs across ordinary CUDA and CUDA Graph replay. The dense and source-packed imports matched 24 greedy token IDs, and the Qwen2 import command rejected the Qwen3 asset. The GTX 1650 passed the wider projection and Q/K normalization regression with a compact fixture. The full Qwen3-0.6B archive was verified on the RTX 3060. [Task harness](../benchmarks/references/compare_decoder_tasks.py) · [Task outputs](../build/verification/tensor-nn-phase5/qwen3-tasks.json) · [Context comparison](../build/verification/tensor-nn-phase5/qwen3-long.json) · [Seeded replay](../build/verification/tensor-nn-phase5/qwen3-seeded.json) · [Dense import comparison](../build/verification/tensor-nn-phase5/qwen3-dense.json) · [GTX fixture](../build/verification/tensor-nn-phase5/phase5-wide-decoder-gtx1650.json)

**CUDA Graph serving.** `GenerationOptions.cuda_graph` uses a contiguous KV allocation and captures a decode graph per active request after prefill. The scheduler retains interleaved prefill, seeded sampling, EOS, and callback cancellation support. It replays active graphs individually and reports replay steps and setup time. The paged batch path remains the default for continuous serving and supports shared prefixes. In the 21-request Qwen2 trace at 0.7 requests/s, the experimental graph build matched all tokens over 651 replay steps and measured 14.9 tokens/s, 15,468 ms first-token p95, and 666 ms p95 token gaps. At 1.6 requests/s it matched all 1,536 tokens and first-token p95 reached 71,286 ms. [Graph trace](../build/verification/tensor-nn-phase5/phase5-cold-graph.json) · [Higher-load trace](../build/verification/tensor-nn-phase5/phase5-cold-graph-heavy.json)

**Wide packed prefill.** CUDA reuses each unpacked Q8 weight tile across 64 prompt rows for eligible output-row matrices. The kernel keeps the packed weights and FP32 accumulation, with the same scoped allocation as the previous kernel in the matched Qwen2 trace. At 0.7 requests/s on the RTX 3060, all 672 tokens matched and throughput rose from 17.27 to 18.03 tokens/s. First-token p95 fell from 9,382 to 7,716 ms and inter-token p95 fell from 517 to 495 ms. A separate F32 expansion and cuBLAS experiment used more memory and was slower on this workload. The packed kernel is the retained implementation. [Prior packed trace](../build/verification/tensor-nn-phase5/phase5-cold-baseline.json) · [Wider tiled trace](../build/verification/tensor-nn-phase5/phase5-cold-packed.json) · [cuBLAS trial](../build/verification/tensor-nn-phase5/phase5-cold-blas.json)

**Packed decode batches.** A warp now reuses each loaded Q8 weight across two to four active rows for output-row projections with at least 512 outputs. On the GTX 1650, a four-row projection from 896 to 151,936 features dropped from 8.68 to 3.65 ms per dispatch. Four-row feed-forward cases dropped from 284 to 122 μs for 896 to 4,864 features and from 275 to 121 μs for the reverse. Each result is the median of five synchronized 40-dispatch samples. Output hashes matched for all 12 shape and row-count combinations. In the paired RTX 3060 serving trial, both builds matched all 672 tokens. With the wider prefill kernel in both builds, throughput rose from 17.98 to 18.32 tokens/s, first-token p95 dropped from 7,783 to 7,341 ms, and inter-token p95 dropped from 497 to 490 ms. [Packed kernel](../TEZZC/lib/tzgpu/q8.cuh) · [GTX before](../build/verification/tensor-nn-phase5/q8-decode-packed.json) · [GTX after](../build/verification/tensor-nn-phase5/q8-decode-grouped.json) · [RTX control](../build/verification/tensor-nn-phase5/phase5-cold-grouped-control.json) · [RTX grouped](../build/verification/tensor-nn-phase5/phase5-cold-grouped.json)

**Cold serving under a common latency budget.** The uncached Qwen2.5-0.5B comparison used warmed models, 256- and 768-token prompts, four active slots, FP32 KV, and 32 tokens per response. TezzNative used source-packed Q8 weights. The llama.cpp CUDA server used their exact FP32 expansion. Both matched the reference continuations. At 2,500 ms first-token p95 and 150 ms inter-token p95, the best tested TezzNative profile sustained 11.87 tokens/s at 0.35 requests/s with 256-row chunks and pages. Its first-token p95 was 2,145 ms, inter-token p95 was 41.3 ms, and peak additional GPU memory was 931 MiB. The llama.cpp server sustained 126.76 tokens/s at 4 requests/s with first-token p95 of 216 ms, inter-token p95 of 68.2 ms, and 2,132 MiB of peak additional GPU memory. The stricter 2,000 ms first-token limit was met by llama.cpp alone in these trials. [TezzNative trace](../build/verification/tensor-nn-phase5/phase5-cold-packed-wide.json) · [llama.cpp trace](../build/verification/tensor-nn-phase5/phase5-cold-reference.json) · [2,500 ms comparison](../build/verification/tensor-nn-phase5/phase5-cold-slo-2500ms.jsonl) · [2,000 ms comparison](../build/verification/tensor-nn-phase5/phase5-cold-slo-2000ms.jsonl)

**Decoder speed pass.** GPU generation and serving reuse up to 32 MiB of temporary tensor storage. Idle buffers remain charged to the active CUDA tensor budget, and a request can reclaim them before reaching its allocation limit. Separate inference workspaces can run inside a serving callback and restore the outer workspace on return. Sampling and greedy token selection release their CUDA scratch allocations on completion and on error. The standalone generator prefers CUDA Graph replay when the model and cache support it. `--cuda-graph 0` selects ordinary execution, and `--cuda-graph 1` requires replay. The generator uses 128-row prompt chunks on CUDA when both the chunk size and CUDA tensor cap are unspecified. [Generator](../TEZZ/examples/generate.tn) · [CUDA workspace implementation](../TEZZC/runtime/dynamic_tensor_impl.h)

The packed Q8 CUDA decoder uses eight lanes per output column on wide projections. FP32 and FP16 paged KV attention uses a single launch with per-block score storage for up to 32 pages and 2,048 active positions. Longer contexts and INT8 KV use the device-table path. `TEZZ_CUDA_Q8_FP16=1` enables optional FP16 Tensor Core prefill with FP32 accumulation on eligible NVIDIA builds. Values outside the finite FP16 range use FP32 for that tile. [Packed projection kernel](../TEZZC/lib/tzgpu/q8.cuh) · [Paged attention kernel](../TEZZC/lib/tzgpu/kv8.cuh) · [NVIDIA warp matrix operations](https://docs.nvidia.com/cuda/archive/13.4.2/cuda-programming-guide/05-appendices/cpp-language-extensions.html)

At 0.7 requests/s on the RTX 3060, all three 21-request Qwen2 traces matched the same 672 reference tokens. The previous build produced 18.32 tokens/s with 7,341 ms first-token p95 and 490 ms inter-token p95. The updated FP32 prefill profile produced 21.43 tokens/s with 2,834 ms and 412 ms. Optional FP16 prefill produced 21.92 tokens/s with 1,864 ms and 339 ms. At 1.6 requests/s the optional FP16 profile matched all 1,536 tokens and sustained 21.99 tokens/s, with first-token p95 of 36,591 ms. [Previous trace](../build/verification/tensor-nn-phase5/phase5-cold-grouped.json) · [FP32 trace](../build/verification/tensor-nn-phase5/token-inline-serving-07.json) · [FP16 trace](../build/verification/tensor-nn-phase5/token-inline-serving-fp16-07.json) · [Higher-load trace](../build/verification/tensor-nn-phase5/token-inline-serving-fp16-16.json)

The best tested TezzNative profile under the 2,000 ms first-token and 150 ms inter-token p95 limits used 64-row FP16 prefill chunks at 0.6 requests/s. It produced 19.26 tokens/s at 1,864 ms first-token p95 and 88.6 ms inter-token p95. The llama.cpp result under those limits remains 126.76 tokens/s at 4 requests/s. Both profiles preserved the reference output IDs. Peak additional GPU memory was 921 MiB for TezzNative and 2,132 MiB for llama.cpp. [TezzNative latency trace](../build/verification/tensor-nn-phase5/token-release-serving-fp16-60.json) · [Shared latency comparison](../build/verification/tensor-nn-phase5/token-speed-slo-2000ms.jsonl)

In three paired RTX 3060 trials on each of two five-token Qwen2 prompts, TezzNative CUDA Graph replay sustained median decode rates of 126.97 and 128.27 tokens/s. llama.cpp sustained 121.99 and 120.13 tokens/s with the source Q8 weights expanded to exact FP32 values. The runs matched all 32 output IDs per prompt and used FP32 KV. Median first-token latency was 39.3 to 39.5 ms for TezzNative and 57.9 to 60.7 ms for llama.cpp. [Paired single-stream results](../build/verification/tensor-nn-phase5/token-release-decode-qwen2-final.json)

The native Q8_0 Qwen3 comparison diverged at output tokens 6 and 12 on the two prompts. The benchmark records those prompts as token-parity failures and omits them from matched speed results. The Qwen2 paged path matched all 32 output tokens at both 2,048 and 4,096 input tokens, covering the inline and device-table CUDA paths. The Intel single-thread comparison also matched all output IDs. A candidate CPU projection change measured 2.45 tokens/s against 2.50 for the previous TezzNative implementation in two paired trials. The previous CPU projection was retained. A follow-up with the retained build measured 2.43 tokens/s for TezzNative and 10.88 for llama.cpp. [Native Q8 parity](../build/verification/tensor-nn-phase5/token-release-decode-qwen3-native-detail.json) · [Paged-context results](../build/verification/tensor-nn-phase5/token-release-long-context.json) · [CPU control](../build/verification/tensor-nn-phase5/token-release-decode-cpu-before.json) · [CPU candidate](../build/verification/tensor-nn-phase5/token-release-decode-cpu-after.json) · [Retained CPU build](../build/verification/tensor-nn-phase5/token-release-decode-cpu-retained.json)

**SIMD packed CPU projections.** The output-row Q8 path now widens the original signed blocks directly with AVX2 or Arm NEON and accumulates products in FP64. The x86-64 path checks for AVX2, FMA, and F16C before using hardware half-scale conversion. Prompt batches and single-token decode both use the vector path when available. On the first one-thread Intel Qwen2 prompt, the scalar build produced 2.48 tokens/s, the first SIMD build reached 10.01, and the retained build reached 11.30. In the paired tests, the retained build produced 11.30 and 11.01 tokens/s. llama.cpp reached 10.73 and 10.79 using the exact FP32 expansion of the packed weights. All 16 output IDs matched on each prompt. Median first-token times were 331–344 ms for TezzNative and 391–398 ms for llama.cpp. [Scalar control](../build/verification/tensor-nn-phase5/token-simd-previous.json) · [First SIMD trial](../build/verification/tensor-nn-phase5/token-simd-simd.json) · [First prompt](../build/verification/tensor-nn-phase5/token-final-rtx3060-decode-cpu.json) · [Second prompt](../build/verification/tensor-nn-phase5/token-final-rtx3060-decode-cpu-second.json) · [Packed CPU kernel](../TEZZC/runtime/dynamic_q8_impl.h) · [Microsoft x64 intrinsics](https://learn.microsoft.com/en-us/cpp/intrinsics/x64-amd64-intrinsics-list?view=msvc-170)

**FP32 paged-attention profile.** Set `TEZZ_CUDA_FAST_ATTENTION=1` to use FP32 dot products, softmax, and value accumulation in short FP32 and FP16 paged attention. It groups adjacent key coordinates across CUDA warp lanes for head widths of 32, 64, and 128. If the FP32 score or output becomes nonfinite, the block recomputes with the default FP64 path. The existing page and context bounds apply. At 0.6 requests/s, the profile matched all token IDs and reduced p95 first-token latency from 1,871 to 717 ms and p95 token gaps from 90.5 to 15.9 ms. At 1.2 requests/s, it sustained 38.48 tokens/s with p95 latencies of 716 ms and 66.1 ms. [CUDA Programming Guide](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/cpp-language-extensions.html) · [FP64 control](../build/verification/tensor-nn-phase5/token-alpha-serving-strict-60.json) · [FP32 trace](../build/verification/tensor-nn-phase5/token-alpha-serving-fast-60.json) · [Sustained FP32 trace](../build/verification/tensor-nn-phase5/token-alpha-serving-fast-12.json)

With both `TEZZ_CUDA_FAST_ATTENTION=1` and `TEZZ_CUDA_Q8_FP16=1`, 128-row prefill chunks, 128-row pages, and four serving slots, the RTX 3060 held 51.34 tokens/s at 1.7 requests/s. All 1,664 output IDs matched. First-token and inter-token p95 were 1,814 ms and 120 ms, with 943 MiB peak additional GPU memory. At 1.6 requests/s, the same profile delivered 50.70 tokens/s with lower p95 first-token latency of 647 ms and p95 inter-token latency of 110 ms. The previous best result within the 2,000 ms and 150 ms p95 latency limits was 19.26 tokens/s. The llama.cpp comparison reached 126.76 tokens/s under those limits with 2,132 MiB peak additional GPU memory. At 1.8 requests/s, TezzNative sustained 52.83 tokens/s while first-token p95 rose to 2,952 ms. [Best qualifying trace](../build/verification/tensor-nn-phase5/token-final-rtx3060-serving-followup.json) · [1.6 requests/s](../build/verification/tensor-nn-phase5/token-final-serving-16-128.json) · [Higher load](../build/verification/tensor-nn-phase5/token-final-serving-18-128.json) · [Shared latency comparison](../build/verification/tensor-nn-phase5/token-final-slo-2000ms.jsonl)

**CUDA Graph decoding profiles.** The retained FP32 activation profile produced 129.45 and 129.22 tokens/s on the two RTX 3060 Qwen2 continuations. The offline llama.cpp harness measured 120.94 and 121.75 tokens/s with the source weights expanded exactly to FP32, FP32 KV, and Flash Attention disabled. All 32 output IDs matched on both prompts. Set `TEZZ_CUDA_Q8_INT8=1` before launch to use block-wise INT8 activations with the original packed Q8 weights during CUDA Graph replay. The setting leaves model files intact and shares prepared activations across compatible query, key, value, gate, and up projections. It is opt-in because activation quantization can change output tokens. The Qwen2 INT8 trial reached 134.31 and 137.23 tokens/s, with a changed token at position 14 on the first prompt and full agreement on the second. On the two native Q8_0 Qwen3 prompts, INT8 matched all 32 llama.cpp output IDs in each trial, compared with matching prefixes of 5 and 11 in TezzNative's FP32 profile. TezzNative INT8 reached 83.10 and 82.92 tokens/s against 221.62 and 221.49 for llama.cpp. [Retained Qwen2 run](../build/verification/tensor-nn-phase5/token-final-rtx3060-decode-cuda.json) · [Qwen2 INT8 trials](../build/verification/tensor-nn-phase5/token-beta-qwen2-activations.json) · [Qwen3 native Q8 trials](../build/verification/tensor-nn-phase5/token-beta-qwen3-activations.json) · [CUDA graph dispatch](../TEZZC/lib/tzgpu/decoder_graph.cuh)

With llama.cpp using the original Qwen2 Q8_0 GGUF on the same two prompts, TezzNative's INT8 activation profile matched all 32 output IDs per prompt and produced 133.07 and 132.02 tokens/s. llama.cpp produced 270.37 and 265.41 tokens/s. The original TezzNative FP32 activation profile matched prefixes of 13 and 32 tokens. [Native Q8 Qwen2 trials](../build/verification/tensor-nn-phase5/token-final-rtx3060-qwen2-native-detail.json)

The RTX 3060 and GTX 1650 compared FP32 and FP16 paged attention with an independent CPU calculation for head widths 32, 64, and 128, using grouped queries across three pages. Fast-mode maximum absolute error was below `8.4e-8`. FP32-score overflow cases returned the same values as the FP64 calculation. At 2,048 and 4,096 Qwen2 input tokens, the retained serving build matched all 32 reference output IDs at each length. [RTX paged numerics](../build/verification/tensor-nn-phase5/token-final-rtx3060-paged-numerics-1.json) · [GTX paged numerics](../build/verification/tensor-nn-phase5/token-final-gtx1650-paged-numerics-1.json) · [Long-context comparison](../build/verification/tensor-nn-phase5/token-final-rtx3060-long-context.json)

The Intel WSL build exposed a calling-convention mismatch between the public declarations and Linux definitions of the DirectML fallback functions. The definitions now carry the native ABI attribute. The rebuilt x86-64 compiler passed the Q8 inference and DirectML fallback regressions in bytecode and native modes. [DirectML fallback](../TEZZC/runtime/directml.h) · [Intel WSL build and inference](../build/verification/tensor-nn-phase5/token-final-intel-wsl-abi.log) · [Intel WSL DirectML regression](../build/verification/tensor-nn-phase5/token-final-intel-wsl-directml-results.json)

Windows ARM64, WSL ARM64, RTX 3060, and GTX 1650 each passed 88 SDK AI and 130 tensor-core checks. Both NVIDIA cards also passed 22 model checks with the optional acceleration settings off and 22 with them on. Coverage includes grouped and paged KV, callback cancellation, a 514-output projection with a tie across the final partial tile, exact CPU agreement for packed GPU projections, tight CUDA allocation caps, and prefill values outside the FP16 range. [Windows SDK AI](../build/verification/tensor-nn-phase5/token-final-win-sdk/results.json) · [Windows tensor core](../build/verification/tensor-nn-phase5/token-final-win-core/results.json) · [ARM64 WSL suites](../build/verification/tensor-nn-phase5/token-beta-wsl.log) · [RTX SDK AI](../build/verification/tensor-nn-phase5/token-final-rtx3060-sdk_ai-results.json) · [RTX tensor core](../build/verification/tensor-nn-phase5/token-final-rtx3060-tensor_core-results.json) · [GTX SDK AI](../build/verification/tensor-nn-phase5/token-final-gtx1650-sdk_ai-results.json) · [GTX tensor core](../build/verification/tensor-nn-phase5/token-final-gtx1650-tensor_core-results.json)

**Inference head layouts and cache updates.** The decoder exchanges the token and head axes through a stride view, then materializes the result only where an operator needs contiguous storage. The CUDA runtime queues compact, aligned cache copies through a small compute kernel and keeps the two-dimensional copy path for wide strides, unaligned spans, and larger transfers. In the paired 1.7-request/s RTX 3060 run, the head-layout build matched all 1,664 output IDs and improved first-token p95 from 1,796 to 612 ms, with inter-token p95 dropping from 118 to 103 ms. Serving throughput rose from 51.39 to 53.59 tokens/s. [Control](../build/verification/tensor-nn-phase5/decoder-layout-serving-17-control.json) · [Layout trial](../build/verification/tensor-nn-phase5/decoder-layout-serving-17-layout.json) · [Inference layout](../TEZZ/lib/nn/model.tn)

**Block-scaled AVX2 projections.** The packed CPU kernel accumulates integer weights against FP32 activations in FP64 and applies each half scale once per block. Nonfinite weight scales retain scalar evaluation. In paired Intel single-thread Qwen2 runs, throughput rose from 11.51 to 12.28 tokens/s and from 11.33 to 11.98 tokens/s. Median first-token times fell from 333 to 310 ms and from 337 to 313 ms. All 16 output IDs matched on each prompt. [CPU results](../build/verification/tensor-nn-phase5/decoder-tiled-cpu-paired.json) · [AVX2 implementation](../TEZZC/runtime/dynamic_q8_impl.h)

**Fused CUDA Graph decode.** Residual addition, RMS normalization, and eligible INT8 activation preparation share a launch. Query, key, and value projections and both feed-forward branches reuse the prepared activations. The packed projection loop processes several consecutive blocks without changing its accumulation order. On the RTX 3060, native Q8 Qwen2 improved from 132.17–133.64 to 162.52–164.34 tokens/s. Qwen3 improved from 82.96–84.33 to 98.68–99.05 tokens/s. All 32 output IDs on each of the four prompts matched the prior INT8 profile and its recorded native-Q8 reference. [Paired graph runs](../build/verification/tensor-nn-phase5/decoder-fused-rtx3060-native-paired.json) · [CUDA Graph decoder](../TEZZC/lib/tzgpu/decoder_graph.cuh)

The updated FP32 activation graph produced 156.66 and 155.99 tokens/s on the Qwen2 prompts. The FP32-expanded llama.cpp reference produced 121.97 and 120.84 tokens/s with identical output IDs. At 1.8 requests/s, CUDA serving matched all 1,760 Qwen2 output IDs at 56.86 tokens/s, with p95 latencies of 640 ms to first token and 109 ms between tokens. At 1.9 requests/s, it matched all 1,856 IDs at 57.14 tokens/s, with p95 latencies of 1,989 ms and 112 ms. A 2.0-request/s trial with 128-row pages crossed the first-token limit at 3,510 ms. The 256-row page profile reached 63.36 tokens/s at that rate and missed the 150 ms inter-token p95 limit by 6 ms. With 256-row pages at 1.9 requests/s, inter-token p95 was 155 ms. The llama.cpp server sustained 126.76 tokens/s under the shared limits. [FP32 decode](../build/verification/tensor-nn-phase5/decoder-fused-decode-fp32.json) · [1.8 requests/s](../build/verification/tensor-nn-phase5/decoder-fused-serving-1.8.json) · [256-row pages](../build/verification/tensor-nn-phase5/decoder-fused-rtx3060-serving-wide-page.json) · [Shared latency limits](../build/verification/tensor-nn-phase5/decoder-fused-slo-2000ms.jsonl)

**Direct INT8 weight repacking.** `--weight-int8 1` now repacks resident CPU Q8_0 output rows without expanding and transposing a dense matrix. It copies block codes directly when the INT8 scale matches the original scale and uses the existing quantizer for other blocks. The regression compares the packed result byte for byte with expansion and requantization. On the RTX 3060 Qwen2 process, median launch-to-exit time dropped from 12.80 to 2.98 seconds and peak process working set dropped from 1.88 to 1.00 GiB. All 16 output IDs matched across three trials per build. [Repack implementation](../TEZZC/runtime/dynamic_int8_impl.h) · [Timing and memory samples](../build/verification/tensor-nn-phase5/decoder-fused-repack.json)

**CUDA prefill and cache microbenchmarks.** The optional FP16 Q8 projection uses a 32-element shared-memory panel for at least 96 prompt rows and 2,048 input channels. CUDA events measured 365.46 to 329.05 μs for 128 × 2,048 × 2,048 and 557.84 to 545.70 μs for 128 × 4,864 × 896, with identical output bytes in every tested shape. The 128 × 896 × 4,864 shape keeps its 16-element panel after the wider panel measured slower. For 14 cache rows of 512 bytes with a 4,096-byte destination pitch, the compact CUDA copy measured 7.91 to 5.91 μs and preserved every copied byte and the destination padding. [FP16 projection](../TEZZC/lib/tzgpu/q8.cuh) · [CUDA event medians](../build/verification/tensor-nn-phase5/decoder-fused-prefill-events.csv) · [Copy comparisons](../build/verification/tensor-nn-phase5/decoder-fused-kernels.json)

The decoder performance pass passed 88 SDK AI and 130 tensor-core checks on RTX 3060, GTX 1650, Windows ARM64, and WSL ARM64. Each NVIDIA card passed the model suite with the acceleration settings off and on. The final GTX build repeated the model suite after the direct INT8 repack change. The Intel x86-64 WSL build passed Q8 inference in bytecode and native modes. The RTX 3060 matched all 32 reference output IDs for a 4,096-token Qwen2 prompt and a 1,536-token TinyLlama prompt. [RTX verification](../build/verification/tensor-nn-phase5/decoder-fused-rtx-verify.log) · [GTX verification](../build/verification/tensor-nn-phase5/decoder-fused-gtx-verify.log) · [GTX repack verification](../build/verification/tensor-nn-phase5/decoder-release-gtx-models.json) · [Windows ARM64 SDK AI](../build/verification/tensor-nn-phase5/decoder-final-win-sdk/results.json) · [Windows ARM64 tensor core](../build/verification/tensor-nn-phase5/decoder-final-win-core/results.json) · [ARM64 WSL](../build/verification/tensor-nn-phase5/decoder-final-wsl-full.log) · [Intel WSL](../build/verification/tensor-nn-phase5/decoder-final-intel-wsl-results.json) · [Qwen2 long context](../build/verification/tensor-nn-phase5/decoder-fused-long-context.json) · [TinyLlama long context](../build/verification/tensor-nn-phase5/decoder-fused-rtx3060-long-tinyllama.json)

**FP32 normalization and cache updates.** CPU and CUDA RMS normalization accumulate squares directly in FP64. FP32 LayerNorm uses an FP64 mean around the first element and computes squared deviations in a second pass. FP64 tensors still use scaled arithmetic. Fresh CUDA forward results carry their own finite-input validation flag. The original sidecar entry points preserve caller-provided output on failure, and the compiler uses them when loading an older sidecar. CUDA Graph decoding rotates queries and keys together and writes FP32 or FP16 cache pairs in the same kernel. INT8 caches still quantize the rotated keys with their existing scale rules. [CPU normalization](../TEZZC/runtime/tensor_norm_impl.h) · [CUDA normalization](../TEZZC/lib/tzgpu/normalization.cuh) · [Graph cache update](../TEZZC/lib/tzgpu/decoder_graph.cuh)

On the GTX 1650 host, the 128 × 4,864 FP32 LayerNorm fixture fell from 6.43 to 4.35 ms on CPU and from 2.61 to 1.09 ms on CUDA. Its input gradient fell from 12.40 to 9.94 ms on CPU and from 4.14 to 2.67 ms on CUDA. Every tested normalization output and input gradient matched the prior build exactly. CUDA tests cover invalid inputs, very large and very small values, one-element rows, and subnormal epsilon through both forward entry points. [Final GTX kernel comparisons](../build/verification/tensor-nn-phase5/ops-retained-gtx1650-kernels.json) · [Legacy sidecar checks](../build/verification/tensor-nn-phase5/ops-compat.log) · [Extreme CUDA inputs](../build/verification/tensor-nn-phase5/nvidia-pair/gtx1650-ops-norm-extremes.log)

**Long-context CUDA paging.** The `TEZZ_CUDA_FAST_ATTENTION=1` profile distributes value accumulation across the CUDA block and also applies to FP32 or FP16 device page tables. On the RTX 3060, a width-128, 16-row FP32 kernel at offset 4,096 fell from 19.08 to 1.50 ms. On the GTX 1650 it fell from 35.08 to 2.26 ms. The largest absolute difference from the prior build across short and long shapes was `6.86e-7`. The FP64 fallback remains available for nonfinite fast-path results. The RTX 3060 also generated the same 32 output token IDs as the llama.cpp reference at both 4,096 and 8,192 input tokens. [RTX measurements](../build/verification/tensor-nn-phase5/ops-final-kernels.json) · [GTX measurements](../build/verification/tensor-nn-phase5/ops-final-gtx1650-kernels.json) · [Long-context model comparison](../build/verification/tensor-nn-phase5/ops-final-rtx3060-long-context.json) · [Paged attention](../TEZZC/lib/tzgpu/kv8.cuh)

**Q8 projection trials.** Four-lane accumulation preserved the eight-lane reduction order and reduced isolated RTX 3060 projection times from 7.22 to 5.55 μs for 64 inputs and 514 outputs and from 18.86 to 17.99 μs for 896 inputs and 4,864 outputs. Restricting four lanes to compact projections still lowered end-to-end decode throughput by about 6–8% across the Qwen2 and Qwen3 prompts. The trial that also fused gate and up projections was slower. Both experiments were removed. The final graph uses the eight-lane projection and the combined query, key, and cache update. [Lane microbenchmarks](../build/verification/tensor-nn-phase5/ops-final-q8-events.csv) · [Compact graph trial](../build/verification/tensor-nn-phase5/ops-retained-rtx3060-native-paired.json) · [Wider graph trial](../build/verification/tensor-nn-phase5/ops-final-rtx3060-native-paired.json) · [Packed INT8 kernel](../TEZZC/lib/tzgpu/int8_affine.cuh)

**Final native Q8 decode.** Paired RTX 3060 runs reached 206.26–209.02 tokens/s on Qwen2, up from 161.82–164.74, and 144.98–147.56 tokens/s on Qwen3, up from 97.67–97.96. Both models matched all 32 output IDs from the previous build and llama.cpp for each prompt. An earlier intermediate build measured about 220 tokens/s on Qwen2. The final build retains the larger paged-attention gains and is still below the 265–270 Qwen2 and 221–222 Qwen3 results from native Q8 llama.cpp. [Final paired decode](../build/verification/tensor-nn-phase5/ops-release-rtx3060-native-paired.json) · [Intermediate paired decode](../build/verification/tensor-nn-phase5/ops-pass-native-paired.json) · [Qwen2 reference](../build/verification/tensor-nn-phase5/token-final-rtx3060-qwen2-native-detail.json) · [Qwen3 reference](../build/verification/tensor-nn-phase5/token-beta-qwen3-activations.json)

**Serving under load.** With 256-row prefill chunks and pages, four active slots, optional FP16 prefill, and fast paged attention, Qwen2 reached 73.05 tokens/s at 2.4 requests/s. The final build repeated the run at 72.94 tokens/s. Both runs matched all 2,336 output IDs. First-token and inter-token p95 were 1,722 and 149.2 ms in the first run and 1,749 and 147.8 ms in the repeat, within the shared 2,000 and 150 ms limits. At 2.0 requests/s the build reached 64.00 tokens/s with p95 latencies of 401 and 17.2 ms. The 2.6 requests/s trial missed the first-token limit at 3,973 ms. Tests that limited prompt chunks to 128–224 rows during decode lowered throughput, so the scheduling option was removed. The previous qualifying build reached 57.14 tokens/s. The llama.cpp server reached 126.76 tokens/s under the same latency limits. [SLO results](../build/verification/tensor-nn-phase5/ops-serving-slo.jsonl) · [Final 2.4 requests/s run](../build/verification/tensor-nn-phase5/ops-release-rtx3060-serving-2.4.json) · [2.6 requests/s](../build/verification/tensor-nn-phase5/ops-retained-rtx3060-serving-tuned.json) · [Shorter interleaved chunks](../build/verification/tensor-nn-phase5/ops-pass-serving-20-128.json)

**Verification.** Windows ARM64, ARM64 WSL, RTX 3060, and GTX 1650 passed 88 SDK AI and 130 tensor-core checks each during this pass. The final CUDA builds repeated and passed 22 model checks on each GPU. The latest paired kernel comparisons covered 44 cases per GPU host and returned identical numerical results in all 32 normalization cases per host. An older CUDA sidecar passed the normalization model check with the new runtime. [Windows ARM64 checks](../build/verification/tensor-nn-phase5/ops-retained-win-core.log) · [ARM64 WSL checks](../build/verification/tensor-nn-phase5/ops-retained-wsl.log) · [RTX model checks](../build/verification/tensor-nn-phase5/ops-release-rtx.log) · [GTX model checks](../build/verification/tensor-nn-phase5/ops-release-gtx.log) · [RTX kernel comparisons](../build/verification/tensor-nn-phase5/ops-retained-rtx3060-kernels.json) · [Legacy sidecar checks](../build/verification/tensor-nn-phase5/ops-compat.log)

**Cache-page traversal.** CUDA fast attention loads each page address outside its token loop and preserves the warp assigned to each token, including partial pages. The intermediate GTX 1650 FP32 case at width 128, 64 rows, and offset 768 fell from 1.10 to 1.02 ms. On the same GPU the FP32 width-64 case at offset 2,048 fell from 2.51 to 1.98 ms. All 16 fast-attention cases improved on both GPUs in the first paired run and matched the previous outputs bit for bit. The FP64 reduction also uses warp shuffles for its final five steps and preserves its reduction order and nonfinite handling. [GTX paired attention](../build/verification/tensor-nn-phase5/ops-next-attn-gtx1650-paged-timings.json) · [RTX paired attention](../build/verification/tensor-nn-phase5/ops-next-attn-rtx3060-paged-timings.json) · [Paged attention kernel](../TEZZC/lib/tzgpu/kv8.cuh)

**Q8 weight and activation reuse.** ARM64 processes two CPU input rows at a time so it can decode each Q8 weight block once. Its odd-row tail uses the existing single-row kernel. On ARM64 WSL, the 8 × 4,864 × 896 affine fell from 11.07 to 6.58 ms, with exact output bytes across all eight tested shapes. CUDA decode stages the long activations in shared memory. On the RTX 3060, the 4,864 × 896 projection fell from 34.08 to 22.80 μs in a CUDA-event loop. End-to-end Qwen2 generation rose from 207–209 to 212–213 tokens/s, and Qwen3 remained within 1% of the paired baseline. Both continued to match the reference output IDs. Aligned-word loading was faster for a few small shapes and slower on the wide projections, so it was removed from consideration. [ARM64 Q8 timings](../build/verification/tensor-nn-phase5/ops-next-cpu-q8.json) · [RTX CUDA events](../build/verification/tensor-nn-phase5/ops-next-q8-rtx3060-events.csv) · [Paired token rates](../build/verification/tensor-nn-phase5/ops-next-stage-native-paired.json)

On one ARM64 CPU thread, source-Q8 Qwen2 with a 149-token prompt reached its first output in 10.40 seconds, down from 15.64 seconds. The median of four timed trials excludes model loading, and all eight output IDs matched. The stories42M archive showed less than 1% change at 158 and 470 prompt tokens, with identical output IDs. [Qwen2 CPU trace](../build/verification/tensor-nn-phase5/ops-next-cpu-qwen2.json) · [stories42M CPU trace](../build/verification/tensor-nn-phase5/ops-next-cpu-prefill.json)

**Serving after page traversal changes.** At 2.4 requests/s, RTX 3060 throughput rose from 72.94 to 76.00–76.23 tokens/s over two runs. First-token p95 fell from 1,749 to 429–466 ms, and inter-token p95 fell from 147.8 to 139.4–139.5 ms. Each trace matched all 2,336 output IDs. At 2.5 requests/s the trace also met both latency limits, with 75.71 tokens/s and p95 latencies of 1,690 and 143.8 ms. The one-chunk trial at 2.6 requests/s exceeded the 2,000 ms first-token p95 limit. [Latency-budget comparison](../build/verification/tensor-nn-phase5/ops-next-serving-slo.jsonl) · [2.4 requests/s repeat](../build/verification/tensor-nn-phase5/ops-next-rtx3060-serving-repeat.json)

The 64-row CUDA prefill tiles and warp-broadcast Q8 scales slowed most event-timed projection shapes. The two-pass greedy selector matched the existing outputs for ties, signed zero, and nonfinite values. On the 151,936-logit fixture it took 47.12 μs compared with 23.09 μs for the one-pass selector. These trials were removed. [Prefill tile trial](../build/verification/tensor-nn-phase5/ops-next-prefill-events.csv) · [Scale broadcast trial](../build/verification/tensor-nn-phase5/ops-next-stage-prefill-scale.csv) · [Greedy selector trial](../build/verification/tensor-nn-phase5/ops-next-wide-greedy-events.csv)

**Regression results.** Both NVIDIA GPUs, Windows ARM64, and ARM64 WSL passed 88 SDK AI and 130 tensor-core checks each. The paired CUDA attention output was identical with the fast profile enabled and disabled. The Q8 model regression also checks both paired CPU rows and the odd-row tail against an independent scalar calculation. [RTX 3060](../build/verification/tensor-nn-phase5/ops-next-stage-rtx3060.log) · [GTX 1650](../build/verification/tensor-nn-phase5/ops-next-stage-gtx1650.log) · [Windows ARM64](../build/verification/tensor-nn-phase5/ops-next-win-arm64.log) · [ARM64 WSL](../build/verification/tensor-nn-phase5/ops-next-linux-arm64.log) · [Q8 oracle](../TEZZ/tests/regression/sdk_ai/nn_model_inference.tn)

**Matched stories42M training.** The GTX 1650 host ran twelve rank-4 QLoRA updates per placement with batches of four 128-token sequences. Each run consumed the same 48 training sequences and evaluated 2,048 tokens from a separate TinyStories validation split. All three reached the same reported validation cross-entropy, from 1.19601 to 1.01088. CUDA took 17.91 s, combined CPU–CUDA took 54.10 s, and CPU took 326.77 s. Combined placement used one CPU and three CUDA sequences per batch and reached the same 329,915,552-byte additional CUDA tensor peak as CUDA alone. [CUDA training](../build/verification/tensor-nn-phase5/ops-next-training-gtx1650-cuda.log) · [Combined training](../build/verification/tensor-nn-phase5/ops-next-training-gtx1650-combined.log) · [CPU training](../build/verification/tensor-nn-phase5/ops-next-training-gtx1650-cpu.log) · [Pinned TinyStories dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64)

Automatic placement chose CUDA for all four rows and reached the same reported cross-entropy. Its 101.95 s total included 83.85 s of calibration for the first batch shape. The remaining 18.10 s was close to the explicit CUDA run. [Automatic placement trace](../build/verification/tensor-nn-phase5/ops-next-gtx1650-auto.log)

**Shorter placement calibration.** The same 42M-model fixture selected CUDA again and reached the same reported validation cross-entropy of 1.01088. Calibration took 36.78 s, down from 83.85 s. Total training with calibration fell from 101.95 to 55.46 s. This comparison uses the earlier TezzNative training run as its control. The llama.cpp inference harness has no matched placement-calibration workload. [Retimed automatic placement](../build/verification/tensor-nn-phase5/ops-fused-gtx1650-auto.log)

**Fused decoder graph.** The packed down projection now receives its INT8 activations directly from the gated activation kernel. The Qwen3 graph also normalizes its query and key heads, rotates them, and writes the cache in one kernel per layer. Across two prompts in interleaved RTX 3060 runs, native Q8 Qwen3 rose from 159.47–162.63 to 181.20–182.34 tokens/s. llama.cpp reached 237.18–239.00 tokens/s. Qwen2 measured 237.93–239.58 tokens/s after the changes, compared with 237.66–243.08 for the previous build and 287.52–288.94 for llama.cpp. All 32 output IDs matched on each of the four prompts. The paired comparison uses the same original Q8_0 source weights and checks prompt IDs in all three builds. [Matched decoder trials](../build/verification/tensor-nn-phase5/ops-fused-head-rtx3060-decode.json) · [CUDA Graph kernels](../TEZZC/lib/tzgpu/decoder_graph.cuh) · [Comparison command](BENCHMARKS.md)

**ARM64 Q8 prompt processing and INT8 decode.** Larger batched Q8 projections widen their input once and reuse it across output columns. One ARM64 WSL projection fell from 12.36 to 10.02 ms, with identical output bytes. The 97-token native Q8 Qwen2 prompt reached its first token in 5.66 s, down from 6.80 s. llama.cpp took 0.36 s on the same prompt and source weights. The two TezzNative builds generated identical outputs, and the reference differed after the second output token. With `--weight-int8 1` on a five-token prompt, ARM64 dot-product instructions raised decode from 34.44 to 42.57 tokens/s. llama.cpp ran at 72.40 tokens/s, and all eight generated IDs matched in this case. [Q8 projection timings](../build/verification/tensor-nn-phase5/ops-fused-cpu-final-kernels.json) · [Q8 CPU comparison](../build/verification/tensor-nn-phase5/ops-fused-cpu-final.json) · [INT8 CPU comparison](../build/verification/tensor-nn-phase5/ops-fused-cpu-int8.json)

**Long-context CUDA Graph attention.** The opt-in `TEZZ_CUDA_FAST_ATTENTION=1` profile now uses the paged attention kernel for a contiguous graph cache, treating it as one page and reusing the graph's existing scratch space. On a 766-token Qwen2 prompt, the RTX 3060 reached 189.89 generation tokens/s after prefill, up from 66.27. The llama.cpp reference reached 122.16 tokens/s with the same source Q8 weights expanded exactly to FP32. All three generated the same 32 IDs. TezzNative first-token time was 1,683 ms and llama.cpp first-token time was 219 ms. llama.cpp completed the full request sooner. [Paired long-context trial](../build/verification/tensor-nn-phase5/ops-fused-attention-rtx3060-long.json) · [Shared attention kernel](../TEZZC/lib/tzgpu/kv8.cuh)

On the repeat with optional FP16 prompt projections, TezzNative reached its first token in 1,627 ms compared with 226 ms for llama.cpp. The 32 output IDs matched. Prompt processing remains the main end-to-end latency gap for this example. [FP16 prefill trial](../build/verification/tensor-nn-phase5/ops-fused-long-fp16-prefill.json)

Windows ARM64, ARM64 WSL, RTX 3060, and GTX 1650 each passed 130 tensor-core and 88 SDK AI checks. With graph fast attention enabled, the RTX 3060 also matched the previous build's 16 output IDs for Qwen2 and Qwen3 using FP16 and INT8 caches. [Windows ARM64](../build/verification/tensor-nn-phase5/ops-fused-win.log) · [ARM64 WSL](../build/verification/tensor-nn-phase5/ops-fused-cpu-final.log) · [RTX 3060](../build/verification/tensor-nn-phase5/ops-fused-attention-rtx3060-recheck.log) · [GTX 1650](../build/verification/tensor-nn-phase5/ops-fused-attention-gtx1650-recheck.log) · [Cache format parity](../build/verification/tensor-nn-phase5/ops-fused-kv-parity.json)

**Open.**

- Broaden matched-quality placement measurements to more models and datasets. Compare larger-model ranked training at matched validation quality.
- Extend CUDA-first placement measurements to more models and workloads. Reduce calibration overhead for runs that compare CPU, CUDA, and combined placement.
- Improve native Q8 decode throughput to close the gap with llama.cpp on Qwen2 and Qwen3. Expand measured quality for INT8 activations and long contexts across multiple model families and task-based corpora.
- Improve ARM64 CPU decode throughput and investigate the Qwen2 continuation mismatch on the 97-token prompt.
- Reduce uncached prefill and decode stalls as serving load and model size grow. Expand the measured load and context ranges under the same latency limits. [PagedAttention paper](https://arxiv.org/abs/2309.06180) · [vLLM optimization guide](https://docs.vllm.ai/en/latest/configuration/optimization/)

**Deferred.** Same-host multi-CUDA peer transport and checkpoint verification await a system with multiple CUDA GPUs. NPU training remains deferred. The verified NPU inference path is documented separately. [NPU provider status](NPU_PROVIDERS.md)

**Exit check.** Produce reproducible public evidence that TezzNative meets model quality targets, fits its declared resource profiles, and improves at least one named metric on each workload promoted as a competitive win.

## Proposed targets for the first release

These are initial engineering targets to confirm against the reference fixtures in Phase 0. Each result should identify the hardware and workload to which it applies.

| Target | How to measure it |
| --- | --- |
| Small-model CPU inference on a 2 GiB system profile. | Run the exported classifier and CNN offline with a one- or two-thread CPU profile. Aim for at most 128 MiB peak process memory for the reference classifier, including model loading. Report the actual CNN peak separately. |
| Small-model training on a 4 GiB system profile. | Train the reference MLP or CNN on CPU with a proposed 1 GiB process-memory budget. Reach the matched validation target and verify resume and peak memory. |
| Faster combined CPU–GPU training. | On the Intel and RTX 3060 system, compare all three placements at the same effective batch size and validation target. Report samples per second, time to target quality, device split, transfer and synchronization time, and peak RAM and VRAM. Include PyTorch and LibTorch single-device baselines under matched settings. |
| Competitive CPU inference. | Target at least 20% lower peak memory or cold-start latency on two reference workloads compared with the corresponding CPU framework configuration, with the same validation-quality target and the runtime footprint included. |
| Competitive CUDA matrix performance. | First target 1024 × 1024 FP16 GEMM within 1.5× cuBLAS latency on the RTX 3060 with FP32 accumulation. Report the 256 × 256, 512 × 512, strided, and backward results alongside it. |
| Sustained local token generation. | Run the same decoder on CPU and RTX 3060 at matched prompt and output lengths. Compare sustained output tokens per second, first-token latency, p95 inter-token latency, and peak RAM and VRAM against llama.cpp under matched quality limits. |
| Longer output within a fixed budget. | Hold model, prompt, memory budget, and quality limits fixed. Verify the largest completed output within the model’s context limit and report the precision and cache configuration used. |
| Portable and accurate exports. | Run the same artifact on supported x64 and ARM64 CPU runners. Set FP32 numerical tolerances and per-model quality limits for INT8 before benchmarking. Include the original FP32 model and a comparable quantized baseline when available. |

## Implementation order

Start with the end-to-end decoder baseline and cuBLASLt integration for the measured large-GEMM gap on the RTX 3060. Use the first CPU and CUDA profiles to prioritize quantized decoding, attention, or kernel fusion. Then verify a typed classifier trains on CPU and CUDA through the same model API, resumes from a checkpoint, and exports to a clean CPU-only target. Add concurrent CPU–GPU training and verify optimizer updates and throughput against the single-device baselines. Extend the API to the CNN and decoder, verify offline device selection and sustained generation, and then test concurrent serving and speculative decoding.

### First verification results

The seeded CPU decoder now attends to the full cached prefix and has separate
feed-forward buffers. A scalar reference checks the logits for four consecutive
positions and two attention heads. The decoder benchmark produced the same
token hashes in native and bytecode runs on Windows ARM64 and Linux ARM64
under WSL. The fixture uses synthetic weights and a 158 KiB model slab,
including its KV cache.
[Decoder fixture](../benchmarks/tezz/llm_decoder.tn) · [Correctness fixture](../TEZZ/tests/conformance/native/llm_decoder_cached.tn)

| Prompt / generated tokens | Native first token | Native p95 per decode token | Native sustained decode |
| --- | ---: | ---: | ---: |
| 4 / 8 | 1.49 ms | 0.40 ms | 2,572 tokens/s |
| 16 / 16 | 6.26 ms | 0.48 ms | 2,232 tokens/s |

Each entry is the median of five runs. Sustained decode excludes prompt prefill
and the first output token. The harness recorded up to 8.4 MiB peak working set
for the native process and 117.5 MiB for the bytecode compiler process.
[Raw CPU timings](../build/verification/tensor-nn-phase0/decoder-cpu.csv) · [Run metadata](../build/verification/tensor-nn-phase0/decoder-cpu.metadata.json) · [Harness results](../build/verification/tensor-nn-phase0/harness.csv)

The optional cuBLASLt build enables aligned, contiguous FP16 or BF16 forward
GEMM with FP32 output and zero cuBLASLt workspace. On the RTX 3060, wall-clock
latency for the 1024 × 1024 FP16 fixture was 0.128 ms with the CMake-built
cuBLASLt target. The native CUDA kernel took 0.391 ms, and the cuBLAS reference
took 0.112 ms. The FP16 output matched cuBLAS, and the rectangular BF16 case
passed the scalar reference and contiguous and padded stride checks.
[Benchmark commands](BENCHMARKS.md) · [RTX 3060 CMake run](../build/verification/tensor-nn-phase0/intel-cmake-gemm.log) · [Direct CUDA build run](../build/verification/tensor-nn-phase0/intel-gemm.log)

### Dense classifier training results

The 8 → 16 → 4 FP32 classifier uses a fixed initializer, generated training
batches of 32 samples, and a held-out validation batch. TezzNative on CPU and
CUDA, PyTorch 2.15 on CPU, and LibTorch 2.15 on CPU all reached 32 of 32 correct
predictions with cross-entropy 0.194738 in 12 SGD updates.
[Fixture and commands](BENCHMARKS.md#dense-classifier-training)

| Windows x64 placement | Time to target | Warm step median | Warm step p95 | Validation median |
| --- | ---: | ---: | ---: | ---: |
| TezzNative on i5-12400F | 0.979 ms | 0.049 ms | 0.077 ms | 0.026 ms |
| TezzNative on RTX 3060 | 7.438 ms | 0.413 ms | 0.524 ms | 0.173 ms |
| PyTorch on i5-12400F | 4.545 ms | 0.246 ms | 0.406 ms | 0.030 ms |
| LibTorch on i5-12400F | 1.786 ms | 0.082 ms | 0.114 ms | 0.022 ms |

Each value is the median across five runs. Time to target includes CPU batch
generation and per-step validation. Warm step measurements exclude the
first step. CUDA batch upload took 0.017 ms at the median. The largest observed
host working sets for TezzNative training were 4.86 MiB on CPU and 285.13 MiB
on CUDA, including the runtime and driver in each process where applicable.
The CUDA build enabled cuBLASLt and used TezzNative's FP32 kernels for this
workload. The CUDA training trace below records its device allocations.
[Per-run results](../build/verification/tensor-nn-phase0/classifier-intel.csv) · [Metadata](../build/verification/tensor-nn-phase0/classifier-intel.metadata.json)

Each TezzNative run exported 212 FP32 weights in a 1,096-byte Safetensors file.
All exports passed validation in a separate Intel CPU process, and the RTX 3060
export also passed on Windows ARM64 and Linux ARM64 under WSL. The largest
parameter difference between TezzNative CPU and CUDA exports was
`5.96 × 10⁻⁸`. The PyTorch CPU reference independently matched the trained
TezzNative CPU and CUDA parameters within the same tolerance and evaluated
both exports. The small workload ran fastest on the CPU in the TezzNative
comparison.
[TezzNative logs](../build/verification/tensor-nn-phase0/intel-classifier-matched.log) · [PyTorch logs](../build/verification/tensor-nn-phase0/intel-classifier-pytorch.log) · [LibTorch logs](../build/verification/tensor-nn-phase0/intel-classifier-libtorch.log)

### CNN training results

The FP32 CNN trains through convolution, ReLU, max pooling, and a linear
classifier. TezzNative on CPU and CUDA and the PyTorch and LibTorch CPU
references reached 16 of 16 correct held-out predictions with cross-entropy
0.0411002 in eight SGD updates. The training set consists of generated 8 × 8
stroke images with noise and position shifts.
[Fixture and commands](BENCHMARKS.md#cnn-classifier-training)

| Windows x64 placement | Time to target | Warm step median | Warm step p95 | Validation median |
| --- | ---: | ---: | ---: | ---: |
| TezzNative on i5-12400F | 2.190 ms | 0.194 ms | 0.199 ms | 0.091 ms |
| TezzNative on RTX 3060, initial CUDA baseline | 6.559 ms | 0.604 ms | 0.718 ms | 0.157 ms |
| PyTorch on i5-12400F | 8.335 ms | 0.689 ms | 0.761 ms | 0.122 ms |
| LibTorch on i5-12400F | 4.349 ms | 0.293 ms | 0.348 ms | 0.090 ms |

Each value is the median across five runs. The largest observed training host
working sets for TezzNative were 4.63 MiB on CPU and 286.00 MiB on CUDA.
CUDA batch upload took 0.018 ms at the median. The tested CNN fits a small
CPU working set and reaches the target faster on CPU.
[CNN results](../build/verification/tensor-nn-phase0/cnn-intel.csv) · [Metadata](../build/verification/tensor-nn-phase0/cnn-intel.metadata.json)

The 1,456-byte Safetensors export contains 300 FP32 parameters. CPU and CUDA
exports agreed within `5.96 × 10⁻⁸`, and the independent PyTorch training
reference matched both exports within that tolerance. The RTX 3060 export
passed offline CPU evaluation on Intel x64, Windows ARM64, and Linux ARM64
under WSL. The CNN also rejected truncated payloads, trailing data, and the
wrong parameter shape.
[CUDA export](../build/verification/tensor-nn-phase0/cnn-cuda-1.safetensors) · [PyTorch log](../build/verification/tensor-nn-phase0/intel-cnn-pytorch.log) · [LibTorch log](../build/verification/tensor-nn-phase0/intel-cnn-libtorch.log)

### CUDA training profiles and convolution backward

The initial Nsight Systems CNN trace attributed 1.189 ms of the 2.257 ms of
total kernel time to convolution weight gradients. The new implementation
uses a 128-thread block per weight when the filter has at most 256 coefficients
and each coefficient reduces at least 256 batch and spatial positions. The
block reduces through registers and shared memory, with no extra device
allocation. The same dispatch applies to contiguous and strided operands.

| RTX 3060 CNN metric | Initial reduction | Parallel reduction |
| --- | ---: | ---: |
| Time to target, median of five interleaved runs per build | 6.121 ms | 5.040 ms |
| Warm step median | 0.587 ms | 0.452 ms |
| Weight-gradient kernel time, sum of eight calls in each trace | 1.189 ms | 0.050 ms |
| Peak live device allocations in the trace | 93,576 bytes | 93,576 bytes |

Each trace captured 252 CNN allocations and 252 frees. The dense-classifier
trace peaked at 14,056 live device bytes and captured 311 allocations and
311 frees. The traced allocation totals cover CUDA device and array allocations
and exclude driver and context overhead. The optimized CNN agreed with the
initial export within `5.96 × 10⁻⁸` across the five runs and passed offline
evaluation on both ARM64 hosts. All 69 RTX 3060 device-oracle checks passed.
The added gradient case covers a partial reduction block, padding, stride,
accumulation into prefilled outputs, FP64, and strided FP16 input. Compute
Sanitizer reported zero errors and zero leaked bytes.
[Interleaved timings](../build/verification/tensor-nn-phase0/cnn-cuda-parallel.csv) · [CNN trace summary](../build/verification/tensor-nn-phase0/cnn-cuda-train-parallel.json) · [Dense trace summary](../build/verification/tensor-nn-phase0/dense-cuda-train.json) · [CUDA verification](../build/verification/tensor-nn-phase0/intel-cnn-parallel.log)

### Matched FP32 decoder results

The `llm.device` module runs the existing GPT-style weight layout on native
CPU or CUDA kernels. It reserves weights, KV cache, logits, and scratch at
initialization and reuses them through prefill, decode, and reset. CUDA
updates the cache on-device and uses a device argmax. The sampled step
returns a 32-bit token ID and the inspection API can copy logits on request.
[Module](../TEZZ/lib/llm/device.tn) · [Benchmark commands](BENCHMARKS.md#matched-fp32-decoder)

TezzNative CPU, TezzNative CUDA, and an independent PyTorch 2.15 CPU reference
produced the same token hashes for 4/8, 16/16, and 32/96 prompt/generated
tokens. The last case fills the synthetic model's 128-token context. The
reference checks use the same FP32 weights, tokens, and greedy policy.
A separate 20-logit oracle verifies cache updates, reset, and context bounds
in native and bytecode execution.

| Windows x64 placement, 32 prompt and 96 generated | Prefill | First token | Decode p95 | Sustained decode | Peak host working set |
| --- | ---: | ---: | ---: | ---: | ---: |
| TezzNative on i5-12400F | 8.85 ms | 8.88 ms | 0.389 ms | 2,944 tokens/s | 12.26 MiB |
| TezzNative on RTX 3060 | 9.83 ms | 9.96 ms | 0.510 ms | 3,686 tokens/s | 285.19 MiB |
| PyTorch on i5-12400F | 6.65 ms | 6.89 ms | 0.298 ms | 4,209 tokens/s | 205.16 MiB |

Timings use the median of five runs. The host working sets are the largest
observed across those runs. Sustained decode excludes the first token, and
prefill includes processing the full prompt one token at a time.
[Raw timings](../build/verification/tensor-nn-phase0/device-decoder-intel.csv) · [Metadata](../build/verification/tensor-nn-phase0/device-decoder-intel.metadata.json)

The wider CUDA trace recorded one live device allocation of 2,110,980 bytes,
one initial upload, and 384 bytes of downloads for the 96 token IDs. The
allocation count covers the application trace and excludes CUDA context and
driver memory. Matrix products and layer normalization accounted for the
largest shares of recorded kernel time. All 70 real-device CUDA checks passed.
Compute Sanitizer reported zero errors and zero leaked bytes for the wider
decode. Windows ARM64 and Linux ARM64 under WSL matched the wider token hash.
[CUDA trace](../build/verification/tensor-nn-phase0/device-decoder-cuda.json) · [Device verification](../build/verification/tensor-nn-phase0/intel-device-decoder.log)

### Trained decoder and Phase 0 verification

The stories260K fixture loads a pinned FP32 TinyStories GGUF. Its five
transformer layers exercise RMS normalization, SiLU gating, RoPE, and grouped
query attention with a resident KV cache. TEZZC can read the weights in native
and bytecode execution. The CUDA runner retains the weights, cache, and scratch
on the GPU and returns one token ID at a time.
[Model artifact](https://huggingface.co/ggml-org/tiny-llamas/blob/def3e2dd70df35ecbf6403ea347de4c5977220c1/stories260K.gguf)
· [Reproduction commands](BENCHMARKS.md#trained-fp32-decoder)

Native TezzNative and llama.cpp agreed on every output ID over 31 repetitions
of both prompt lengths and both output lengths on Snapdragon X Elite WSL ARM64.
The comparison fills the 128-token context at 5 prompt and 123 generated
tokens, or 8 prompt and 120 generated tokens. All runs used one CPU and FP32
cache and weights.

| WSL ARM64, 5 prompt and 123 generated | Prefill median | Decode tokens/s median | Inter-token p95 | Peak host RSS median |
| --- | ---: | ---: | ---: | ---: |
| TezzNative | 1.01 ms | 925 | 1.841 ms | 5.38 MiB |
| llama.cpp | 0.78 ms | 8,809 | 0.125 ms | 12.75 MiB |

TezzNative takes 4.0 times as long per decoded token in the 32-token run
and 9.5 times as long in the 123-token run. The benchmark's CPU attention
loop revisits the growing KV cache from Tezz code, while llama.cpp uses
optimized native kernels. The measured throughput and memory deltas apply to
this single small model.
[Raw samples](../build/verification/tensor-nn-phase0/closure/wsl/decoder-trained-raw.json)
· [Summary](../build/verification/tensor-nn-phase0/closure/wsl/decoder-trained-summary.csv)

On the i5-12400F and RTX 3060, all four native configurations produced the
same tokens in 336 runs. This comparison used Windows x64, CUDA 13.5, driver
610.88, and the same model, prompt counts, and 128-token limit as ARM64.
The llama.cpp CPU lane used its CUDA-enabled build with layer offload
disabled. Its host working set includes the linked CUDA runtime.
The benchmark limits both engines to 128 prompt-plus-output tokens.
llama.cpp pads its internal context allocation to 256 slots on this build.

| Intel Windows x64, 5 prompt and 123 generated | First token median after initialization | Decode tokens/s median | Inter-token p95 | Peak host working set median |
| --- | ---: | ---: | ---: | ---: |
| TezzNative CPU | 0.58 ms | 2,648 | 0.635 ms | 7.66 MiB |
| llama.cpp CPU | 1.12 ms | 7,067 | 0.167 ms | 219.30 MiB |
| TezzNative RTX 3060 | 8.09 ms | 1,059 | 1.427 ms | 285.86 MiB |
| llama.cpp RTX 3060 | 30.20 ms | 4,023 | 0.350 ms | 367.73 MiB |

[Intel raw samples](../build/verification/tensor-nn-phase0/closure/intel/decoder-trained-raw.json)
· [Intel summary](../build/verification/tensor-nn-phase0/closure/intel/decoder-trained-summary.csv)

The ARM64 training references passed 15 runs per engine and fixture. Both
models achieved their validation targets in every run, and PyTorch checked
the trained TezzNative parameters within `2e-6`. Fresh TezzNative CPU
processes loaded and evaluated the exported weights.

| WSL ARM64, median time to target | TezzNative | PyTorch 2.8 | LibTorch 2.8 |
| --- | ---: | ---: | ---: |
| Dense classifier, 12 updates | 1.01 ms | 3.61 ms | 2.07 ms |
| CNN, 8 updates | 2.40 ms | 5.36 ms | 2.80 ms |

[Training summary](../build/verification/tensor-nn-phase0/closure/training-wsl/training-summary.csv)
· [Training and reload samples](../build/verification/tensor-nn-phase0/closure/training-wsl/training-raw.json)

The Intel comparison ran 15 repetitions for each model, placement, and
engine. All 180 runs reached their validation target. PyTorch and LibTorch
used 2.8.0 with the CUDA 12.8 runtime. TezzNative used the CUDA 13.5 toolkit.
The exact training batches, FP32 initializer, SGD update count, and
validation criteria were shared across all six lanes per model.

| Intel Windows x64, median time to target | TezzNative | PyTorch | LibTorch |
| --- | ---: | ---: | ---: |
| Dense classifier, CPU | 0.74 ms | 20.73 ms | 18.22 ms |
| Dense classifier, RTX 3060 | 6.61 ms | 48.74 ms | 40.55 ms |
| CNN, CPU | 2.27 ms | 24.26 ms | 20.63 ms |
| CNN, RTX 3060 | 5.05 ms | 39.68 ms | 29.80 ms |

The cold training timings above include the first update and every validation
batch. The CSV also records warm step and validation distributions, host
working sets, and per-batch upload times. The CUDA runs exported 1,096-byte
dense checkpoints and 1,456-byte CNN checkpoints. All 60 TezzNative exports
passed fresh CPU evaluation. The CUDA exports also passed on Snapdragon
Windows ARM64 and ARM64 WSL. The largest PyTorch-to-TezzNative trained
parameter error was `5.96 × 10⁻⁸`.
[Intel training summary](../build/verification/tensor-nn-phase0/closure/intel/training-summary.csv)
· [Intel training and reload samples](../build/verification/tensor-nn-phase0/closure/intel/training-raw.json)

The native Linux x64 compiler built and ran all three fixtures on Intel WSL.
Both classifiers reached the same validation targets and the decoder matched
the five-token smoke sequence.
[Intel WSL verification](../build/verification/tensor-nn-phase0/closure/intel-wsl-cpu.log)

The RTX 3060 passed 77 device checks covering every exported CUDA function.
Nsight Systems recorded 14,056 live device bytes at peak in the dense fixture,
93,576 in the CNN, and 1,344,280 in an FP32 decoder run with 5 prompt and
32 output tokens. The matching llama.cpp trace peaked at 1,379,072 live
device bytes. These traced peaks cover CUDA allocations. Nsight Compute
captured counters for the classifier validation kernels, convolution bias
gradient, tiled GEMM, RMSNorm, and grouped attention. The decoder trace records about
4.59 ms of GEMM, 4.03 ms of normalization, and 1.31 ms of grouped attention
kernel time. Launch, allocation, and synchronization overhead also matter
because each projection is small and the checked RMSNorm path allocates and
reads back a validation flag.
[CUDA oracle](../build/verification/tensor-nn-phase0/closure/intel/cuda-device-results.json)
· [Decoder trace summary](../build/verification/tensor-nn-phase0/closure/intel/llama_stories260k_cuda.summary.json)
· [Profiler log](../build/verification/tensor-nn-phase0/closure/intel-profiles-run.log)

TezzNative and vLLM streamed all 38,400 expected tokens across both arrival
schedules on the same i5-12400F and RTX 3060. The TezzNative workers ran on
Windows x64. The vLLM lane used Linux x64 under WSL with an unmodified vLLM
0.10.2 engine, FP32 eager FlexAttention, a 2 MiB
KV-cache allocation, and the same 128-token context limit. Torch 2.8's
compiled FlexAttention rejected this model's eight-channel heads. Eager
execution preserves the model architecture and weights.
[vLLM FlexAttention backend](https://docs.vllm.ai/en/v0.10.2/api/vllm/v1/attention/backends/flex_attention.html)

| Engine | Offered requests/s | Requests | Peak active | Aggregate tokens/s | First-token p95 including queue | Inter-token p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TezzNative | 12 | 120 | 1 | 384 | 25.8 ms | 2.34 ms |
| vLLM eager | 12 | 120 | 4 | 68.7 | 42.66 s | 64.00 ms |
| TezzNative | 80 | 480 | 4 | 609 | 18.19 s | 7.33 ms |
| vLLM eager | 80 | 480 | 4 | 68.3 | 206.24 s | 66.52 ms |

The maximum sampled GPU-memory increase was 397 MiB for the four TezzNative
workers and 171 MiB for the single vLLM engine. Both stayed within the same
1.8 GiB GPU-memory budget. These timings characterize the two engine
configurations on Windows and WSL for this FP32 fixture.
[TezzNative 12 requests/s](../build/verification/tensor-nn-phase0/closure/intel/serving-tezz.json)
· [TezzNative 80 requests/s](../build/verification/tensor-nn-phase0/closure/intel/serving-tezz-stress.json)
· [vLLM 12 requests/s](../build/verification/tensor-nn-phase0/closure/intel/serving-vllm.json)
· [vLLM 80 requests/s](../build/verification/tensor-nn-phase0/closure/intel/serving-vllm-stress.json)

### Why decoder throughput was low

The decoder does one token's projections at a time. On CPU, the previous
FP32 matrix kernel computed one output column at a time and jumped by the
full output width between weight reads. It now accumulates a panel of
outputs together, reading adjacent weights while preserving the summation
order for each output.

On the RTX 3060, the old CUDA path issued 3,559 kernel launches to process
127 transformer steps. Its single-row projections used a general matrix
tile, and normalization, residual updates, and activation incurred extra
launches. Matrix products took 7.89 ms and layer normalization took 5.47 ms
of the 18.34 ms of summed kernel execution. The host spent 24.54 ms inside
CUDA launch calls in that trace. CPU and device activity can overlap, so
these timings measure different costs.

The CUDA decoder now uses a single-row projection with adjacent weight reads,
parallel layer normalization, and fused projection with residual addition
or ReLU. The trace fell to 2,193 launches, down 38%, and summed kernel time
fell to 7.63 ms. Both traces use a single 2,110,980-byte device allocation for
weights, KV cache, and scratch.
[Baseline trace](../build/verification/tensor-nn-phase0/device-decoder-cuda.json) · [Optimized trace](../build/verification/tensor-nn-phase0/device-decoder-cuda-fast.json)

| Windows x64 A/B test | Baseline decode | Optimized decode | Baseline → optimized first token | Baseline → optimized decode p95 |
| --- | ---: | ---: | ---: | ---: |
| Intel Core i5-12400F | 3,741 tokens/s | 13,754 tokens/s (3.68×) | 7.22 → 1.76 ms | 0.363 → 0.089 ms |
| NVIDIA RTX 3060 | 4,336 tokens/s | 6,149 tokens/s (1.42×) | 9.77 → 6.87 ms | 0.288 → 0.208 ms |

The table reports medians of five interleaved baseline and optimized runs of
the same synthetic FP32 request with 32 prompt tokens and 96 generated tokens.
Every run returned token hash `1904041415`. First-token timing starts after
model initialization. The optimized CUDA suite passed all 72 real-device
checks and Compute Sanitizer reported zero memory errors and leaks. The
decoder also passed native and bytecode CUDA parity checks. Windows ARM64
and Linux ARM64 under WSL matched the wider token hash. CPU kernel checks
passed on Windows x64, Windows ARM64, and Linux ARM64.
[Interleaved timings](../build/verification/tensor-nn-phase0/device-decoder-fast-intel.csv) · [CUDA verification](../build/verification/tensor-nn-phase0/intel-device-decoder-fast.log)

### Cached attention and chunked generation

Cached attention accounted for about 41% of summed GPU kernel time in the
projection-optimized trace. Two RTX 3060 experiments increased attention
kernel time. A separate short-context kernel took 4.35 ms across 254 calls
in its streaming trace, compared with 3.13 ms for the prior kernel.
A warp-shuffle reduction took 3.64 ms across 254 calls, compared with
3.23 ms in a fresh trace of the prior kernel. The decoder uses the faster
existing kernel, and cached attention remains an optimization target.
[Short-context trace](../build/verification/tensor-nn-phase0/device-decoder-streaming-new.json) · [Warp-reduction trace](../build/verification/tensor-nn-phase0/device-decoder-streaming-warp.json)

The streaming API waits for the host to receive each generated token. The
96 downloads in the wide trace carried only 384 bytes. The new
`llm.device.generate` API lets CUDA use a selected token directly for the
next embedding lookup. It reads back up to 16 token IDs together and adds
60 bytes of reusable token storage. For the 32-prompt, 96-output benchmark,
the code schedules seven token downloads, including the first prediction,
with the same 384-byte payload. The CPU implementation exposes the same
greedy generation API. That benchmark processed the prompt one token at a
time.

Streaming and chunked decoding produced the same wide token hash on
Windows ARM64, Linux ARM64, and the RTX 3060. Native and bytecode tests
covered context bounds, logits, and position after a failed sample. The
final RTX 3060 build passed all 73 device checks. Compute Sanitizer reported
zero memory errors, zero leaked bytes, and zero race hazards.
[Hardware verification](../build/verification/tensor-nn-phase0/intel-device-decoder-final-chunks.log)

| RTX 3060 FP32 decode mode | Sustained decode | First token |
| --- | ---: | ---: |
| Projection-optimized baseline, streaming | 6,989 tokens/s | 6.80 ms |
| Current build, streaming | 6,826 tokens/s | 6.84 ms |
| Current build, chunked | 7,294 tokens/s | 6.75 ms |

The table reports medians of nine interleaved runs per mode on the same
synthetic request. Chunked decoding was 6.9% faster than streaming on
the current build and finished faster in six of nine trials. Every run
returned token hash `1904041415`. The trace confirmed the expected seven
device-to-host token reads in chunked mode and 96 in streaming mode.
Trained-model token rates, batched decoding across requests, and quantized
inference need their own matching measurements.
[Decoder API](../TEZZ/lib/llm/device.tn) · [Benchmark commands](BENCHMARKS.md#matched-fp32-decoder) · [Interleaved timings](../build/verification/tensor-nn-phase0/device-decoder-final-chunks-intel.csv) · [Streaming trace](../build/verification/tensor-nn-phase0/device-decoder-streaming-final-chunks.json) · [Chunked trace](../build/verification/tensor-nn-phase0/device-decoder-chunked-final-chunks.json)

### Batched prompt prefill

`llm.device.prefill` appends a host prompt to an existing prefix and
prepares the final hidden state for `predict`. On CUDA, it uploads up to
32 token IDs at once, runs matrix projections across the prompt rows, and
updates the KV cache by layer. Each query reads only its causal prefix.
The CPU measurements below used serial prefill. CUDA allocates the
separate workspace on first use and reuses it across requests. The
workspace is capped at 8 MiB per decoder. CUDA uses serial prefill when
the workspace is unavailable.

| Hardware and prompt mode | Prefill | First token |
| --- | ---: | ---: |
| RTX 3060, serial | 7.23 ms | 7.33 ms |
| RTX 3060, batched | 4.20 ms | 4.36 ms |
| Intel Core i5-12400F, serial pushes | 1.98 ms | 2.00 ms |
| Intel Core i5-12400F, prefill API | 2.03 ms | 2.05 ms |

These are medians of nine interleaved runs per mode with 32 prompt tokens,
96 generated tokens, and chunked generation on the same synthetic FP32
model. CUDA prefill latency fell 42%, including the first workspace
allocation. The request used 224 KiB of extra CUDA workspace and issued
1,733 kernel launches, down from 2,193. Sustained CUDA generation
measured 8,243 tokens/s with batched prefill and 7,970 with serial prefill.
Both modes use the same generation code.
[Timings](../build/verification/tensor-nn-phase0/decoder-prefill-oom-intel.csv) · [Serial trace](../build/verification/tensor-nn-phase0/decoder-prefill-oom-serial.json) · [Batched trace](../build/verification/tensor-nn-phase0/decoder-prefill-oom-batched.json)

All timed runs returned token hash `1904041415`. Native and bytecode CUDA
tests matched logits after appending a 37-token prompt to a nonempty
prefix and decoding the next token. All 74 RTX 3060 device checks passed,
including a kernel launch after a forced allocation failure. Compute
Sanitizer reported zero memory errors, leaked bytes, or race hazards.
The native and bytecode decoder tests also passed on Windows ARM64 and
Linux ARM64 under WSL.
[Prefill implementation](../TEZZ/lib/llm/device.tn) · [Hardware verification](../build/verification/tensor-nn-phase0/intel-decoder-prefill-oom.log)

### CPU projection tiling and batched prefill

FP32 CPU GEMM now reuses each 64-column weight panel across four
activation rows. It handles partial panels and tail rows and preserves
the order of each dot product. CPU `llm.device.prefill` uses the same
layer-by-layer prompt batching as CUDA. It reuses the existing attention
score buffer across queries. Prompts shorter than four tokens and
requests without batching workspace use the serial path. The optional
workspace holds up to 32 rows and is capped at 8 MiB per decoder.

| FP32 CPU GEMM shape M × K × N | Previous | Tiled |
| --- | ---: | ---: |
| 1 × 128 × 384 | 5.04 µs | 4.99 µs |
| 9 × 27 × 67 | 5.91 µs | 2.44 µs |
| 32 × 128 × 384 | 665.01 µs | 106.70 µs |
| 32 × 128 × 512 | 1,075.01 µs | 140.05 µs |
| 32 × 512 × 128 | 1,103.26 µs | 136.73 µs |

The GEMM measurements use two Release CPU libraries in the same process
on the Intel Core i5-12400F. Each figure is the median of nine groups of
21 calls per implementation. The libraries matched on all measured
outputs.
[GEMM samples](../build/verification/tensor-nn-phase0/decoder-prefill-cpu-gemm.csv)

| Intel Core i5-12400F decoder mode | Prefill | First token |
| --- | ---: | ---: |
| Serial | 1.74 ms | 1.74 ms |
| Batched | 1.24 ms | 1.25 ms |

Nine interleaved runs per mode used the same 32-token prompt, 96 generated
tokens, and FP32 synthetic model. CPU prefill took 29% less time with
160 KiB of reusable workspace. All runs matched token hash `1904041415`.
Median request time after model initialization was 8.97 ms with serial
prefill and 9.07 ms with batched prefill. Both modes use the same
generation code.

The CUDA regression run used the shared decoder path and passed all 74
device checks. Compute Sanitizer reported zero memory errors, leaked
bytes, and race hazards. Windows ARM64 and Linux ARM64 under WSL passed
the decoder regressions as well.
[Decoder timings](../build/verification/tensor-nn-phase0/decoder-prefill-cpu-intel.csv) · [Hardware verification](../build/verification/tensor-nn-phase0/intel-decoder-prefill-cpu.log)

### FP32 CPU matrix products for backward passes

The SDK's left-transposed product, `AᵀB`, reads the transposed operand
through strides and reuses the four-row matrix tile. The right-transposed
product, `ABᵀ`, packs one panel at a time and reuses it across output rows.
Packing is capped at 256 KiB. Small products and requests that cannot
reserve a useful panel use the original dot-product loop. The kernels
preserve accumulation order and support gradient accumulation through
`alpha` and `beta`.

| Intel i5-12400F FP32 product, M × K × N | Previous | Optimized | Paired speedup |
| --- | ---: | ---: | ---: |
| `AB`, 32 × 128 × 384 | 105.09 µs | 108.20 µs | 0.99× |
| `ABᵀ`, 8 × 16 × 8 | 1.13 µs | 1.15 µs | 0.99× |
| `ABᵀ`, 9 × 27 × 67 | 4.41 µs | 3.09 µs | 1.42× |
| `ABᵀ`, 32 × 64 × 128 | 65.79 µs | 20.48 µs | 3.21× |
| `ABᵀ`, 32 × 128 × 384 | 508.40 µs | 121.76 µs | 4.06× |
| `AᵀB`, 128 × 32 × 64 | 122.69 µs | 19.54 µs | 6.34× |
| `AᵀB`, 384 × 32 × 128 | 772.07 µs | 113.55 µs | 6.73× |

The benchmark compared two Release libraries on one logical processor.
It alternated their order across 15 paired trials of 41 calls each with
`alpha = 0.75` and `beta = 0.5`. Latencies are medians per variant.
Speedup is the median of the paired ratios. These figures measure matrix
products. End-to-end training throughput needs a separate measurement.
[Raw samples](../build/verification/tensor-nn-phase0/transposed-gemm-intel.csv) · [Intel verification](../build/verification/tensor-nn-phase0/intel-transposed-gemm.log)

A rectangular SDK regression checked both input gradients in native and
bytecode execution. All 44 SDK AI checks passed on Windows ARM64 and Linux
ARM64 under WSL. The CPU numerical checks passed on those systems and on
Intel x64. A kernel-only CMake rebuild now refreshes the CPU library next
to the compiler, which was verified by comparing the built and staged files.
[SDK test](../TEZZ/tests/regression/sdk_ai/matmul.tn) · [CPU numerical tests](../TEZZ/tests/kernel_numeric.py)

### FP32 CUDA matrix products for backward passes

With `TN_CUDA_CUBLASLT=ON`, contiguous FP32 input- and weight-gradient
products can use cuBLASLt with FP32 accumulation and zero bytes of
caller-provided workspace. The plans are keyed by transpose direction,
shape, and dtype. Dispatch requires at least 128 rows, 64 inner elements,
and 128 columns, with every dimension a multiple of 16 and 16-byte
aligned buffers. In this revision, the native path handled smaller,
unaligned, strided, and mixed-precision products, plus zero product scales
and shapes for which cuBLASLt had no eligible algorithm.
[cuBLASLt matmul reference](https://docs.nvidia.com/cuda/cublas/index.html#cublasltmatmul)

| RTX 3060 FP32 product, M × K × N | Native CUDA | cuBLASLt dispatch | Direct cuBLAS | Speedup over native |
| --- | ---: | ---: | ---: | ---: |
| `AB`, 384 × 512 × 512 | 209.94 µs | 221.47 µs | 60.92 µs | 0.95× |
| `ABᵀ`, 33 × 64 × 131 | 5.91 µs | 5.76 µs | 7.68 µs | 1.03× |
| `ABᵀ`, 128 × 128 × 256 | 13.50 µs | 7.42 µs | 7.37 µs | 1.82× |
| `ABᵀ`, 384 × 512 × 512 | 250.50 µs | 42.99 µs | 48.49 µs | 5.83× |
| `AᵀB`, 384 × 512 × 512 | 249.36 µs | 34.18 µs | 49.45 µs | 7.29× |
| `ABᵀ`, 1024 × 1024 × 1024 | 2,578.83 µs | 346.56 µs | 296.83 µs | 7.44× |
| `AᵀB`, 1024 × 1024 × 1024 | 2,595.03 µs | 332.20 µs | 290.20 µs | 7.81× |

Figures are median CUDA-event times per call across nine interleaved
trials on the RTX 3060. The Windows x64 Release builds used resident
buffers, `alpha = 0.75`, and `beta = 0.5`. The nontransposed
control and partial shapes ran native kernels in both libraries.
The tested shared-memory transpose alternative increased latency on
larger shapes. The shipped fallback uses the original native tile.
The profiler recorded library kernels for both transpose directions
and both entry points, with only the three operand allocations.
[Benchmark samples](../build/verification/tensor-nn-phase0/cuda-backward-lt-intel.csv) · [Native tile experiment](../build/verification/tensor-nn-phase0/cuda-backward-experiment.csv) · [CUDA trace](../build/verification/tensor-nn-phase0/gradient-gemm-lt-final.json) · [Benchmark commands](BENCHMARKS.md#rtx-3060-typed-matrix-benchmark)

Both CUDA builds passed all 75 real-device checks. The checks included
nonzero gradient accumulation, FP32 precision, zero-scale behavior,
misaligned buffers, and padded FP16 and BF16 operands. Native and
bytecode SDK training regressions passed on the cuBLASLt build, and the
existing FP16 and BF16 forward references matched. Compute Sanitizer
reported zero memory errors, leaks, and race hazards in the checks.
A CUDA-library-only rebuild refreshed the library next to `tezzc`.
[cuBLASLt checks](../build/verification/tensor-nn-phase0/intel-cuda-backward-lt-final.log) · [Native fallback and forward checks](../build/verification/tensor-nn-phase0/intel-cuda-backward-native-final.log) · [Sanitizer results](../build/verification/tensor-nn-phase0/intel-cuda-backward-lt-final-checks.log)

### Padded and mixed-precision CUDA backward products

The cuBLASLt backward dispatch accepts row padding with unit column
strides. It caches plans by physical row pitches as well as shape,
transpose direction, and dtype. Matching FP16 and BF16 inputs can use
cuBLASLt directly and accumulate into FP32. For sufficiently large
FP32/FP16 and FP32/BF16 products, the dispatch widens only the reduced
operand to FP32. The existing FP32 values keep their precision.

Widening uses up to 4 MiB of temporary storage per product. Allocation,
conversion, multiplication, and release are ordered on the CUDA stream.
The dispatch requires a supported memory pool, an inner dimension of at
least 128, and at least 50,331,648 multiply-add pairs for mixed inputs.
Smaller mixed products, interleaved columns, and unsupported layouts
use the native path. The same native path also handles mixed FP16/BF16
operand pairs.
[cuBLASLt datatype and layout reference](https://docs.nvidia.com/cuda/cublas/index.html#cublasltmatmul)

| RTX 3060 backward layout, 384 × 512 × 512 | Input gradient before → after | Weight gradient before → after |
| --- | ---: | ---: |
| Padded FP32 | 227.32 → 43.88 µs | 204.80 → 35.45 µs |
| Contiguous FP16 | 250.88 → 29.89 µs | 225.21 → 23.07 µs |
| Padded BF16 | 239.86 → 27.46 µs | 200.29 → 23.58 µs |
| Padded FP32/FP16 | 216.03 → 93.47 µs | 196.83 → 75.10 µs |
| Padded FP32/BF16 | 216.16 → 91.23 µs | 196.69 → 76.45 µs |
| Interleaved FP32 control | 251.52 → 228.42 µs | 206.71 → 207.36 µs |

Figures are warm median CUDA-event times across nine interleaved trials
of 32 calls per variant on Windows x64. The benchmark seeds the FP32
output before the first call and includes temporary conversion in the
mixed timings. Both libraries used the native kernel for the interleaved
control. The initial widening experiment took about 54–56 µs for mixed
128 × 128 × 256 products. After dispatch tuning, those shapes use the
native kernel and take about 14 µs. The intermediate shape sweep informed
the widening threshold.
[Final samples](../build/verification/tensor-nn-phase0/cuda-backward-layouts-final-intel.csv) · [Initial samples](../build/verification/tensor-nn-phase0/cuda-backward-layouts-intel.csv) · [Shape sweep](../build/verification/tensor-nn-phase0/cuda-backward-layouts-sweep-intel.csv) · [Benchmark commands](BENCHMARKS.md#rtx-3060-typed-matrix-benchmark)

Both CUDA builds passed 76 real-device checks, including gradient
accumulation and padded FP32, FP16, and BF16 operands. Native and
bytecode autograd passed on the RTX 3060, including a 384 × 256 × 512
mixed-precision product with padded tensor views. Nsight recorded two
widening kernels, two stream-ordered allocations, and two releases in
that fixture. Its two allocation calls took 4.77 ms of aggregate host
API time under the profiler. Compute Sanitizer reported zero memory
errors, leaked bytes, or stream-ordering errors.
[CUDA verification](../build/verification/tensor-nn-phase0/intel-cuda-backward-layouts-final.log) · [Autograd fixture](../TEZZ/tests/regression/tensor_core/dynamic_strided_matrix.tn) · [Autograd trace](../build/verification/tensor-nn-phase0/gradient-layouts-autograd.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/intel-cuda-backward-layouts-autograd.log)

### CPU SIMD dispatch for FP32 matrix products

The CPU library dispatches eligible FP32 tiles to AVX2 on x64 and NEON
on ARM64. Windows x64 checks AVX2 and the OS vector-register state before
entering the vector code. The kernels keep the same accumulation order
along the inner dimension and support unaligned buffer addresses and
partial column tiles. The portable path is available in all builds.
Configure with `-DTN_CPU_SIMD=OFF` to compile without the dispatched kernels.

The x64 path also handles single-row projections. ARM64 uses the
portable kernel for single rows. A trial NEON single-row kernel took
37.38 µs for the 1 × 512 × 512 shape under WSL, compared with 23.38 µs
for the portable kernel. NEON stays enabled for four-row tiles.
[Single-row NEON experiment](../build/verification/tensor-nn-phase0/cpu-gemm-simd-wsl-row-experiment.csv)

| FP32 product, M × K × N | Intel x64 AVX2 | Snapdragon Windows ARM64 NEON | Snapdragon WSL ARM64 NEON |
| --- | ---: | ---: | ---: |
| `AB`, 1 × 128 × 384 | 1.47× | 1.00× | 1.01× |
| `AB`, 32 × 128 × 384 | 2.32× | 1.36× | 1.28× |
| `AB`, 64 × 512 × 512 | 2.21× | 1.41× | 1.38× |
| `ABᵀ`, 32 × 128 × 384 | 1.97× | 1.14× | 1.09× |
| `AᵀB`, 384 × 32 × 128 | 2.52× | 1.23× | 1.42× |

The table reports median paired speedups on the Intel i5-12400F and
Snapdragon X Elite X1E78100. Each case alternated variants across 15
single-processor trials of 41 calls per variant with `alpha = 0.75` and
`beta = 0.5`. The portable builds used the same compiler settings with
explicit SIMD dispatch disabled.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-gemm-simd-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-gemm-simd-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-gemm-simd-wsl.csv)

The Intel synthetic decoder benchmark used identical executables with
distinct CPU library hashes. With the same 32-token prompt and 96 generated
tokens, median prefill was 1.14 ms with the portable library and 0.71 ms
with AVX2. Sustained decode rose from 13,121 to 15,722 tokens/s, and median
request time after model initialization fell from 8.37 ms to 6.76 ms.
Every run produced token hash `1904041415`.
[Decoder timings](../build/verification/tensor-nn-phase0/cpu-gemm-simd-decoder-intel.csv) · [Decoder verification](../build/verification/tensor-nn-phase0/intel-cpu-gemm-simd-decoder.log)

The CPU numerical suite passed in both variants on Intel x64, Windows
ARM64, and WSL ARM64. The matrix cases checked unaligned input and output
addresses, partial tiles, and nonzero and zero beta. The Intel native and
bytecode SDK gradient tests also passed with AVX2. Windows ARM64 passed
44 SDK AI checks and four native decoder checks. WSL ARM64 passed the
native and bytecode matrix-gradient tests.
[CPU numerical tests](../TEZZ/tests/kernel_numeric.py) · [Intel bytecode verification](../build/verification/tensor-nn-phase0/intel-cpu-gemm-simd-bytecode.log) · [Windows ARM64 SDK checks](../build/verification/tensor-nn-phase0/cpu-gemm-simd-arm64/sdk/results.json) · [WSL SDK checks](../build/verification/tensor-nn-phase0/cpu-gemm-simd-wsl/sdk/results.json)

### CPU SIMD dispatch for FP32 convolution forward

The typed tensor runtime and the legacy CPU SDK share the AVX2 and NEON
implementation for dense NCHW convolution at stride one. It processes
adjacent output columns with complete horizontal windows and clips
vertical taps at the image boundary. Each output accumulates taps in
the original order. The code accepts unaligned buffers and uses no
packing or scratch allocation.

Scalar C handles horizontal padding, partial tiles, narrow rows,
larger strides, FP64, and overlapping destination buffers at the
legacy entry point. The compiler, native runtime, and CPU SDK honor
`-DTN_CPU_SIMD=OFF`.

| FP32 forward convolution | Intel x64 AVX2 | Snapdragon Windows ARM64 NEON | Snapdragon WSL ARM64 NEON |
| --- | ---: | ---: | ---: |
| 3 × 3, padding 1, 35 input columns | 8.06× | 6.67× | 5.02× |
| 3 × 3, no bias or padding, 64 input columns | 3.70× | 5.25× | 4.68× |
| 1 × 1, 32 input and output channels, 64 input columns | 17.69× | 12.12× | 6.55× |
| 2 × 5, padding 3, 41 input columns | 3.35× | 2.88× | 2.82× |

The table reports median paired speedups across 11 pinned-core trials
against builds with SIMD dispatch disabled. These are isolated kernel
timings. The 8 × 8 CNN fixture and stride-two control used scalar C in
both builds. The largest absolute output difference across the six
benchmark shapes was `2.38e-7`.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-simd-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-simd-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-simd-wsl.csv)

Native and bytecode typed vision checks passed on Intel x64, Windows
ARM64, and WSL ARM64. The 17 CPU vision oracle checks passed on Windows
and WSL ARM64, including padded and unaligned buffers, non-finite
weights on clipped taps, and overlapped buffers. WSL also passed the
wide convolution case under AddressSanitizer and UndefinedBehaviorSanitizer.
[Intel typed checks](../build/verification/tensor-nn-phase0/intel-cpu-conv-simd-typed.log) · [Windows ARM64 oracle](../build/verification/tensor-nn-phase0/cpu-conv-simd-arm64/oracle/results.json) · [WSL ARM64 oracle](../build/verification/tensor-nn-phase0/cpu-conv-simd-wsl/oracle/results.json)

The native Windows ARM64 CPU CNN fixture reached 16 of 16 correct
validation predictions in eight training steps with a loss of 0.0411.
Windows ARM64 passed all 116 tensor-core and 44 SDK AI regression checks.
[CNN training run](../build/verification/tensor-nn-phase0/cpu-conv-simd-arm64/cnn-training.log) · [Tensor-core checks](../build/verification/tensor-nn-phase0/cpu-conv-simd-arm64/tensor-core/results.json) · [SDK AI checks](../build/verification/tensor-nn-phase0/cpu-conv-simd-arm64/sdk-ai/results.json)

### CPU FP32 convolution backward

Dense stride-one backward calls use AVX2 or NEON to compute adjacent
input-gradient elements. They gather the contributing upstream values
in the original scatter order, including clipped boundaries. Weight
gradients process three neighboring filter coefficients together where
their valid input spans overlap. The three accumulators share upstream
loads and preserve the batch and spatial order for each coefficient.
Combined calls also accumulate bias gradients in batch and spatial
order. The kernels allocate no scratch buffers.

The typed runtime accumulates into existing input gradients. The legacy
SDK resets the requested input gradient and accumulates into requested
weight and bias gradients. Narrow rows, larger strides, FP64, and calls
with overlapping destinations use the portable scatter loop.

| Combined FP32 input, weight, and bias gradients | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| 3 × 3, padding 1, 35 input columns | 3.77× | 2.73× | 1.58× |
| 3 × 3, no padding, 64 input columns | 3.41× | 2.59× | 1.71× |
| 1 × 1, 32 input and output channels, 64 input columns | 9.45× | 4.26× | 8.09× |
| 2 × 5, padding 3, 41 input columns | 2.60× | 1.78× | 1.14× |

These are median paired kernel speedups across 11 pinned-core trials
against builds with SIMD dispatch disabled. The narrow CNN and stride-two
controls exercised the scalar scatter loop on both builds. Those controls
ranged from 0.95× to 1.01×. The maximum absolute difference across the
isolated input, weight, and combined gradient benchmarks was about `1.07e-6`.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-bwd-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-bwd-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-bwd-wsl.csv)

Typed native and bytecode autograd passed on all three platforms. Each
platform matched the portable outputs on a seeded sweep of 180 shapes.
The wide numerical oracle covered accumulation into existing gradients,
padding with non-finite upstream values, and aliased legacy buffers.
WSL ARM64 passed the wide case under AddressSanitizer and
UndefinedBehaviorSanitizer.
[Intel oracle and shape sweep](../build/verification/tensor-nn-phase0/intel-cpu-conv-bwd-oracle.log) · [Windows ARM64 oracle](../build/verification/tensor-nn-phase0/cpu-conv-bwd-arm64/oracle/results.json) · [WSL ARM64 verification](../build/verification/tensor-nn-phase0/cpu-conv-bwd-wsl.log)

### CPU SIMD for typed FP32 attention

Typed scaled dot-product attention dispatches dense FP32 operands to
AVX2 or NEON when query and value widths are at least 16 and there are
at least two keys. The kernel widens to FP64 before arithmetic, keeps
the dot-product summation order, and uses compensated sums for value
aggregation. It vectorizes query, key, and value gradient updates and
shares the same traversal for grouped heads, rectangular sequences, and
the causal mask. The implementation uses the existing score and
gradient buffers.

The kernel skips values at zero probability and uses scalar
compensation for blocks with active non-finite values. Narrow rows,
mixed dtypes, FP64, and overlapping raw buffers use the portable path.
The existing `TN_CPU_SIMD` build option can disable the dispatch.

| FP32 shape | Intel x64 forward / query gradient | Windows ARM64 forward / query gradient | WSL ARM64 forward / query gradient |
| --- | ---: | ---: | ---: |
| Grouped causal, 96 queries and keys, width 64 | 5.43× / 3.82× | 2.41× / 2.81× | 4.18× / 3.13× |
| Rectangular, 32 queries and 128 keys, widths 65 and 67 | 4.24× / 3.88× | 2.34× / 2.64× | 3.53× / 3.09× |
| Single query over 512 keys, width 64 | 4.11× / 4.03× | 2.22× / 2.81× | 3.18× / 3.20× |

The table reports median paired kernel speedups across 11 pinned-core
trials. Windows comparisons use the previous scalar runtime, and the
WSL comparison uses an otherwise matching build with SIMD disabled.
All timed outputs matched the scalar values. The width-eight control
used the portable path and ranged from 0.94× to 1.02×.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-sdpa-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-sdpa-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-sdpa-wsl.csv)

The scalar reference checked grouped and rectangular forward attention
and all three gradients, with causal and unmasked sequences. Additional
checks covered compensated cancellation, masked NaNs, active
non-finite values, and overlapping buffers. The typed tape fixture
checked two heads sharing a key/value head, feature tails, and all
three adjoints in native and bytecode execution. Windows ARM64 also
passed all 116 tensor-core checks.
[Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-sdpa.log) · [Windows ARM64 regression](../build/verification/tensor-nn-phase0/cpu-sdpa-arm64/attention/results.json) · [WSL ARM64 regression](../build/verification/tensor-nn-phase0/cpu-sdpa-wsl/attention/results.json) · [Tensor-core checks](../build/verification/tensor-nn-phase0/cpu-sdpa-arm64/tensor-core/results.json)

### CPU SIMD for sum, mean, and dense axis reductions

Whole-tensor FP32 sum and mean use compensated FP64 SIMD lanes when
there are at least 128 elements. The merge adds the partial sums and
corrections separately. Mean divides each term before accumulation,
as in the ordered reducer. The runtime retries in scalar order when
the input contains non-finite values or the result is small relative
to the term magnitudes, which protects severe cancellation.

Dense `tensor_sum_to` uses SIMD across the surviving columns when
the reduced axes form a prefix and at least 16 columns remain.
Each column keeps the original accumulation order. FP32 and FP64
inputs and outputs can be combined. If a vector contains a non-finite
intermediate, the affected columns are recomputed with the scalar
accumulator to retain its overflow and NaN behavior. This first version
used the portable path for reduced-precision inputs and middle axes.
The kernels use a small fixed stack workspace and honor
`TN_CPU_SIMD=OFF`. [Expanded dtype and layout coverage](#simd-for-reduced-precision-and-middle-axis-cpu-reductions)

| Reduction | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP32 sum, 262,147 elements | 2.16× | 2.60× | 2.19× |
| FP32 mean, 262,147 elements | 2.71× | 2.09× | 1.73× |
| FP32 `sum_to`, 256 × 259 to 259 | 4.88× | 3.60× | 3.98× |
| FP64 `sum_to`, 256 × 259 to 259 | 4.98× | 3.49× | 4.20× |

These are median paired kernel speedups over 11 pinned-core trials.
Windows comparisons use the previous scalar runtime, and WSL uses an
otherwise matching build with SIMD disabled. All timed outputs matched
the scalar runtime. The 32-element controls measured 0.99× to 1.00×.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-reduce-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-wsl.csv)

The reference checked tails, non-finite inputs, FP64 overflow, and both
dense and strided layouts. A three-scale FP32 cancellation case exposed
a lost unit in the initial SIMD reducer. The ordered retry preserved it
in both sum and mean. Native and bytecode fixtures also cover the
fixed-shape, dynamic, and broadcast-gradient entry points. Windows
ARM64 passed all 116 tensor-core checks.
[Intel checks](../build/verification/tensor-nn-phase0/intel-cpu-reduce.log) · [Windows ARM64 numerical checks](../build/verification/tensor-nn-phase0/cpu-reduce-arm64.log) · [WSL ARM64 checks](../build/verification/tensor-nn-phase0/cpu-reduce-wsl.log) · [Tensor-core regression](../build/verification/tensor-nn-phase0/cpu-reduce-arm64/tensor-core/results.json)

### Scoped CPU attention workspace

CPU attention uses a 2 KiB stack buffer for small calls and one scoped
heap allocation for larger calls. Causal attention sizes the score rows
to the largest prefix any query can reach. For FP32 autograd, the
runtime reuses FP64 gradient scratch for one batch and key/value head
group at a time. It allocates the workspace before writing gradients.
When destination ranges overlap each other or an input, the runtime
computes all contributions before committing them from full-size
scratch. Shared destinations retain their compensated merge.

| CPU attention call | Heap allocations before → after | Peak requested heap bytes before → after |
| --- | ---: | ---: |
| Causal forward, 16 queries and 1,024 keys | 1 → 0 | 8,192 → 0 |
| Causal query gradient, 8 queries and 1,024 keys | 2 → 1 | 18,560 → 2,304 |
| Backward, batch 2, eight query heads, four key/value heads | 4 → 1 | 1,574,912 → 198,656 |
| Backward with shared adjoints | 4 → 1 | 16,400 → 16,400 |
| Small grouped backward | 4 → 0 | 5,680 → 0 |

The WSL ARM64 heap trace covers allocations inside each kernel call.
The larger backward case uses 64 queries and 128 keys per head with
feature width 64. It uses 87% less temporary heap memory. Heap failure
injection left destinations intact and each traced call released its
heap allocations.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-wsl.log)

Warm, pinned-core measurements on Intel x64, Windows ARM64, and WSL
ARM64 put the larger backward case within 2% of the previous runtime.
Seeded gradients agreed across both runtimes in checks for omitted
gradients, overlapping sources and destinations, and concurrent calls
with independent buffers. Native and bytecode attention checks include
multiple batches and key/value head groups. Windows ARM64 passed all
116 tensor-core checks. The WSL bytecode fixture and raw forward and
backward cases passed AddressSanitizer and UndefinedBehaviorSanitizer.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-wsl.csv) · [Tensor-core regression](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-arm64/tensor-core/results.json) · [Sanitized kernel checks](../build/verification/tensor-nn-phase0/cpu-sdpa-workspace-wsl/sanitized-kernels.log)

### Bounded CPU normalization workspace

Explicit LayerNorm and RMSNorm parameter gradients share the workspace
code with the autograd path. Small reductions keep up to 128 compensated
FP64 pairs in 2 KiB of stack storage. Wide reductions can reuse that
storage across column tiles and cache each row's normalization
statistics once. The first 32 row records fit in another 1 KiB of stack
storage. Larger sets of row records use heap storage when it is smaller
than the full-width accumulators. Bias-only reductions need no row
records.

Each output column retains the row accumulation order. Weight and bias
can share a destination and combine their contributions before writing.
Partial output overlaps and overlaps with input buffers use full-width
accumulators to preserve write order.

| CPU normalization case | Heap allocations before → after | Peak requested heap bytes before → after |
| --- | ---: | ---: |
| LayerNorm backward, 8 × 64 | 1 → 0 | 2,048 → 0 |
| LayerNorm backward, 16 × 4,096 | 1 → 0 | 131,072 → 0 |
| LayerNorm backward, 128 × 2,048 | 1 → 1 | 65,536 → 4,096 |
| RMSNorm backward, 16 × 3,073 | 1 → 0 | 49,168 → 0 |
| Explicit LayerNorm weight gradient, 16 × 4,097 | 1 → 0 | 65,552 → 0 |
| Explicit LayerNorm bias gradient, 64 × 4,097 | 1 → 0 | 65,552 → 0 |

The heap trace was captured on WSL ARM64. An upstream-alias case
retained its original 4,384-byte buffer. The tall 512 × 257 LayerNorm
case retained its 8,224-byte buffer because row records would use
more space. Injected allocation failures left the destinations intact,
and each traced call released its heap allocation.
[WSL heap trace](../build/verification/tensor-nn-phase0/cpu-norm-workspace-wsl-trace.log)

Across 11 paired, pinned-core trials, the 16 × 4,096 LayerNorm case
measured 1.130× on Intel x64, 1.005× on Windows ARM64, and 1.068× on
WSL ARM64. The wide explicit weight gradient measured 0.95× on
Windows ARM64. Both runtimes agreed for seeded adjoints, exact and
partial aliases, omitted gradients, and concurrent calls. The suite
also checks compensated cancellation and output preservation on invalid
input.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-norm-workspace-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-norm-workspace-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-norm-workspace-wsl.csv)

Native and bytecode normalization checks passed on all three platforms.
Windows ARM64 passed all 116 tensor-core checks. The WSL raw and explicit
gradient checks passed AddressSanitizer and UndefinedBehaviorSanitizer.
[Intel checks](../build/verification/tensor-nn-phase0/intel-cpu-norm-workspace.log) · [Windows ARM64 tensor core](../build/verification/tensor-nn-phase0/cpu-norm-workspace-arm64/tensor-core/results.json) · [WSL sanitizer checks](../build/verification/tensor-nn-phase0/cpu-norm-workspace-wsl/sanitized.log)

### CPU mixed-precision elementwise backward workspace

CPU backward for FP16 and BF16 elementwise operations reads reduced
values as FP32 at the point of use. Addition, subtraction, and
transpose need only the upstream gradient. ReLU and GELU read the
input, while sigmoid and softmax read the saved output. Multiplication
and division read both inputs. A fixed 4 KiB stack buffer can hold
small reduced operands that a broadcast multiplication or division
reads repeatedly. The backward arithmetic and FP32 accumulation order
are shared with the FP32 kernels.

When a reduced input or saved output overlaps a gradient destination
and the derivative reads it, the runtime uses the existing FP32
snapshot path. This preserves earlier values through the accumulation.
Matrix backward and accelerator dispatch have their own workspace
paths.

| CPU backward case | Heap allocations before → after | Peak requested heap bytes before → after |
| --- | ---: | ---: |
| FP16 addition, 262,147 elements | 3 → 0 | 3,146,049 → 0 |
| FP16/BF16 multiplication, 262,147 elements | 2 → 0 | 2,097,366 → 0 |
| Broadcast division, 256 × 513 with a 513-element divisor | 2 → 0 | 527,554 → 0 |
| FP16 transpose, 512 × 513 | 2 → 0 | 2,101,438 → 0 |
| BF16 softmax, 256 × 513 | 2 → 0 | 1,050,814 → 0 |

The WSL ARM64 heap trace retained the original two allocations when a
gradient overlapped a reduced input that multiplication reads. An
overlap with an unused addition operand needed zero allocations.
An injected allocation failure in the snapshot path left gradient
buffers unchanged, and all tracked allocations were released.
[WSL heap trace](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-wsl.log)

| CPU backward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16 addition | 6.99× | 3.83× | 4.36× |
| FP16/BF16 multiplication | 1.70× | 1.74× | 1.13× |
| Broadcast division | 0.93× | 1.03× | 0.99× |
| BF16 ReLU | 2.04× | 0.96× | 0.99× |
| FP16 transpose | 1.95× | 3.53× | 2.88× |
| BF16 softmax | 1.79× | 1.03× | 1.23× |

These are median paired kernel speedups over 11 pinned-core trials
against the previous runtime. The FP32 control ranged from 0.98× to
1.00×. Numerical comparisons covered all nine elementwise operations
in this path, broadcasts with one or two reused inputs, non-finite
values, omitted gradients, aliases, and concurrent calls.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-wsl.csv)

Native and bytecode mixed-precision fixtures passed on all three
platforms. The wide autograd fixture covers FP16 transpose and ReLU
feeding a broadcast FP16/BF16 multiplication. Windows ARM64 passed
all 116 tensor-core checks. The WSL raw ABI checks passed
AddressSanitizer and UndefinedBehaviorSanitizer.
[Intel checks](../build/verification/tensor-nn-phase0/intel-cpu-mixed-vjp.log) · [Windows ARM64 tensor core](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-arm64/tensor-core/results.json) · [WSL sanitizer checks](../build/verification/tensor-nn-phase0/cpu-mixed-vjp-wsl/sanitized.log)

### Bounded CPU mixed-precision matrix backward

For FP16 and BF16 matrix inputs, CPU backward can avoid whole-input
FP32 copies. Input gradients widen up to 256 weight elements at a
time and reuse the panel across up to 16 rows. Weight gradients widen
an input coefficient once per block of 32 output columns. Each dot
product preserves the FP64 summation order and rounds to FP32 once
per batch before updating the accumulated gradient.

The same batch traversal handles matmul, shared and broadcast weights,
and linear layers. A bias-only request reads the upstream gradient
directly. When a destination overlaps a source that backward reads,
the runtime uses the original staging path to preserve its reads and
writes.

| CPU backward case | Heap allocations before → after | Peak requested heap bytes before → after |
| --- | ---: | ---: |
| Dense FP16/BF16, 96 × 193 by 193 × 257 | 2 → 0 | 272,706 → 0 |
| Wide FP16/BF16, 33 × 257 by 257 × 1,025 | 2 → 0 | 1,087,814 → 0 |
| Four batches with shared weights | 2 → 0 | 85,210 → 0 |
| Weight gradient only, 128 × 193 by 193 × 257 | 2 → 0 | 297,410 → 0 |
| Linear bias gradient only, 32 × 257 by 257 × 513 | 2 → 0 | 560,450 → 0 |

The WSL ARM64 heap trace recorded the original two allocations when
the input-gradient destination overlapped the reduced input used for
weight gradients. A forced allocation failure left both gradient
destinations intact, and traced calls released all heap scratch.
[WSL heap trace](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-wsl.log)

| CPU backward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Dense FP16/BF16 | 1.55× | 1.64× | 1.68× |
| Wide FP16/BF16 | 1.60× | 1.67× | 1.57× |
| Shared weights | 1.47× | 1.27× | 1.24× |
| Weight gradient only | 2.94× | 3.49× | 4.25× |
| Linear bias gradient only | 13.69× | 20.98× | 7.28× |

These are median paired kernel speedups over 11 pinned-core trials.
The FP32 control was within 2% of the previous runtime. The checks
compared repeated accumulation, shared gradient destinations, source
and upstream-gradient overlap, and omitted outputs. A cancellation
fixture checks the order across a weight panel boundary. The native
and bytecode linear fixture crosses both row and column tile
boundaries and checks input, weight, and bias gradients.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-wsl.csv)

Native and bytecode fixtures passed on Intel x64, Windows ARM64, and
WSL ARM64. Windows ARM64 passed all 116 tensor-core checks. The WSL
raw matrix and linear cases passed AddressSanitizer and
UndefinedBehaviorSanitizer.
[Intel numerical checks](../build/verification/tensor-nn-phase0/intel-cpu-mixed-matrix-benchmark.log) · [Windows ARM64 tensor core](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-arm64/tensor-core/results.json) · [WSL sanitizer checks](../build/verification/tensor-nn-phase0/cpu-mixed-matrix-wsl/sanitized.log)

### SIMD CPU mixed-precision matrix forward

The CPU matmul and linear kernels process four output rows by eight
columns using AVX2 on x64 and NEON on ARM64. Each tile widens a
weight once and reuses it across the four rows. For FP16 inputs with
up to 512 values per row and at least two column tiles, the kernel
decodes four input rows into an 8 KiB stack buffer for reuse across
column tiles. The kernel uses fixed-size scratch and allocates no heap
memory. Each output keeps its original FP64 accumulation order, with
bias added before conversion to the requested output dtype.

The same kernel handles independent batch weights, shared weights, and
broadcast batch axes. The scalar path handles partial tiles, small
shapes, CPUs without the required SIMD support, and destinations that
overlap the inputs or bias.

| CPU forward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16 × BF16, 64 × 193 by 193 × 257 | 6.88× | 1.46× | 3.17× |
| FP16 × BF16 with bias, 33 × 257 by 257 × 1,025 | 6.53× | 1.39× | 3.02× |
| Four batches with shared BF16 weights, 17 × 65 by 65 × 259 | 4.81× | 1.29× | 2.71× |
| Two-axis broadcast, BF16 × FP16, 9 × 65 by 65 × 131 | 2.78× | 2.41× | 2.31× |
| Single-row FP16 × BF16 control | 0.97× | 1.01× | 1.00× |
| FP32-only control | 0.95× | 0.99× | 1.00× |

These figures are median paired speedups over 11 pinned-core trials
against the previous CPU runtime. They measure matrix kernels directly.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-mixed-forward-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-forward-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mixed-forward-wsl.csv)

All three environments passed 16 direct checks for output dtypes,
bias rounding, row and column tails, overlapping buffers, cancellation,
non-finite inputs, and invalid descriptors. The mixed-precision linear
fixture checks outputs in complete tiles and tails as well as input,
weight, and bias gradients in native and bytecode execution.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_cpu_mixed_tape.tn) · [Intel checks](../build/verification/tensor-nn-phase0/intel-cpu-mixed-forward.log) · [WSL checks](../build/verification/tensor-nn-phase0/cpu-mixed-forward-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. The 16 direct cases
also passed AddressSanitizer and UndefinedBehaviorSanitizer on WSL ARM64.
[Full tensor-core results](../build/verification/tensor-nn-phase0/cpu-mixed-forward-arm64/tensor-core/results.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/cpu-mixed-forward-wsl/sanitized.log)

### SIMD for reduced-precision and middle-axis CPU reductions

FP16 and BF16 whole-tensor sum and mean now use compensated FP64 SIMD
lanes for at least 128 elements. The runtime widens inputs as it reads
them and keeps its ordered retry for severe cancellation or non-finite
inputs. Mean still divides each term before accumulating it.

Dense `tensor_sum_to` can reduce a single block of adjacent axes in the
middle of a tensor when at least 16 contiguous columns survive. It
reduces each leading group independently while keeping each column's
original summation order. Dense prefix and middle-axis reductions
support all four existing float input and output dtypes. This version
used the scalar path for strided layouts and separated blocks of
reduced axes. The kernels allocate no heap scratch.
[Expanded layout coverage](#simd-for-interleaved-and-strided-cpu-reductions)

| CPU reduction | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16 sum, 262,147 elements | 1.32× | 1.45× | 2.25× |
| FP16 mean, 262,147 elements | 1.39× | 1.49× | 1.92× |
| BF16 sum, 262,147 elements | 3.14× | 1.67× | 2.25× |
| BF16 mean, 262,147 elements | 2.91× | 1.68× | 1.91× |
| FP16 to FP32 prefix, 256 × 259 to 259 | 2.44× | 2.45× | 2.37× |
| BF16 to BF16 prefix, 256 × 259 to 259 | 4.78× | 3.58× | 4.23× |
| FP16 to FP32 middle axis, 8 × 96 × 131 to 8 × 1 × 131 | 2.82× | 2.40× | 2.73× |
| BF16 to FP16 middle axis, 8 × 96 × 131 to 8 × 1 × 131 | 5.51× | 3.63× | 5.10× |
| FP32 middle axis, 8 × 96 × 131 to 8 × 1 × 131 | 6.08× | 3.64× | 4.90× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. The FP32 and FP64 prefix controls were
within 3% on all three platforms. The FP32 whole-tensor controls were
within 2% on ARM64 and improved on Intel.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-reduce-layout-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-layout-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-layout-wsl.csv)

The direct axis checks covered every FP16 and BF16 bit pattern,
including subnormals, infinities, and NaNs. They also checked each
input and output dtype pair, incomplete SIMD tiles, scalar fallback
layouts, and overlapping input and output buffers. Native and bytecode
fixtures cover FP16 whole-tensor reductions, cancellation in a dynamic
BF16 tensor, and BF16 to FP16 middle-axis sums.
[Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-reduce-layout.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-reduce-layout-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. The direct cases also
passed under AddressSanitizer and UndefinedBehaviorSanitizer and with
SIMD disabled on WSL ARM64.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-reduce-layout-arm64/tensor-core/results.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/cpu-reduce-layout-wsl/sanitized.log) · [Portable results](../build/verification/tensor-nn-phase0/cpu-reduce-layout-wsl/portable.log)

### SIMD for interleaved and strided CPU reductions

`tensor_sum_to` now uses SIMD when separated groups of axes are
reduced and at least 16 contiguous input columns survive. The same
path handles permuted outer input strides. For example, it reduces
`[batch, heads, time, width]` to `[1, heads, 1, width]` even when
the source stores its outer axes in a different order.

The kernel advances each output group through the original input
strides. It combines adjacent reduced axes into row blocks whenever
a single stride can traverse them in the same order. Each column
keeps its compensated FP64 sum and the original conversion to FP16,
BF16, FP32, or FP64. The scalar reducer handles non-finite tiles
and leftover columns. This version used the scalar path for layouts
without a sufficiently wide contiguous column group. Overlapping
buffers use the scalar path. Scratch space is fixed on the stack.
[Non-contiguous layout coverage](#simd-for-non-contiguous-cpu-reductions)

| CPU `sum_to` case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP32, 16 × 10 × 32 × 129 to 1 × 10 × 1 × 129 | 5.02× | 3.79× | 4.30× |
| BF16 to FP16, three separated reduced axes in an 8 × 7 × 3 × 5 × 9 × 65 tensor | 6.12× | 3.91× | 3.77× |
| FP16 to FP32, 64 × 11 × 193 with permuted outer strides | 3.27× | 2.30× | 2.85× |
| FP64, 7 × 64 × 19 × 65 with permuted reduction strides | 5.30× | 3.57× | 4.20× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. Dense prefix and middle-axis controls,
the non-unit column stride control, and the narrow column control
were within 4% of baseline.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-reduce-strided-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-strided-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-strided-wsl.csv)

Direct checks compared 140 generated layouts of ranks three through
eight and checked output buffer boundaries. They also checked
zero strides, overlapping buffers, cancellation, overflow, and
non-finite values. The fixed-shape regression checks cancellation
across two separated reduced axes, including the SIMD tail. The
updated fixture passed in native and bytecode execution on Intel x64,
Windows ARM64, and WSL ARM64.
[Fixture](../TEZZ/tests/regression/tensor_core/broadcast_gradients.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-reduce-strided.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-reduce-strided-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. On WSL ARM64, the
direct checks passed under AddressSanitizer and UndefinedBehaviorSanitizer
and in a build with SIMD disabled.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-reduce-strided-arm64/tensor-core/results.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/cpu-reduce-strided-wsl/sanitized.log) · [Portable results](../build/verification/tensor-nn-phase0/cpu-reduce-strided-wsl/portable.log)

### SIMD for non-contiguous CPU reductions

`tensor_sum_to` can gather independent source offsets into SIMD lanes
for layout descriptors with at least 16 outputs and eight values per
output. This covers suffix reductions such as `[rows, width]` to
`[rows, 1]`, transposed input strides, and output tiles that span
several narrow groups. The runtime collects the source offsets once
per output tile and keeps the original compensated FP64 summation
order for each lane.

AVX2 uses vector gathers for FP32 and FP64. ARM64 and the 16-bit
dtypes load the addressed elements individually before using SIMD
for the sums and compensation. FP16 and BF16 loads read exactly two
bytes per element. Dense and contiguous layouts keep their specialized
paths. Overlapping buffers, smaller reductions without contiguous
columns, non-finite tiles, and partial tiles use the appropriate scalar
reducer. The accelerated paths use fixed stack scratch.
[Small-output reductions](#ordered-cpu-reductions-with-few-outputs)

| CPU `sum_to` case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP32 suffix, 1,027 × 257 to 1,027 × 1 | 1.96× | 3.74× | 4.30× |
| BF16 suffix, 515 × 129 to 515 × 1 | 3.90× | 1.31× | 4.54× |
| FP16 to FP32, 16 × 10 × 128 × 9 to 1 × 10 × 1 × 9 | 1.90× | 2.30× | 1.73× |
| FP64 reduction with permuted retained axes, 7 × 11 × 129 × 23 | 4.56× | 3.68× | 4.70× |
| FP32 reduction with non-unit column stride, 37 × 31 × 129 | 1.84× | 3.91× | 3.91× |
| BF16 to FP16 with irregular source offsets, 8 × 31 × 17 × 3 | 3.02× | 1.39× | 3.26× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. Existing contiguous cases and the
small reduction controls stayed within 4% on all three platforms.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-reduce-gather-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-gather-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-gather-wsl.csv)

Direct checks covered every FP16 and BF16 encoding through the
gathered path, 48 dtype and layout combinations, repeated source
offsets, output guard elements, accumulation order, and overlapping
buffers. The native and bytecode fixture checks cancellation and the
output tile tail for a suffix reduction.
[Fixture](../TEZZ/tests/regression/tensor_core/broadcast_gradients.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-reduce-gather.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-reduce-gather-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. On WSL ARM64 the
direct cases passed under AddressSanitizer and UndefinedBehaviorSanitizer
and in a build with SIMD disabled.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-reduce-gather-arm64/tensor-core/results.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/cpu-reduce-gather-wsl/sanitized.log) · [Portable results](../build/verification/tensor-nn-phase0/cpu-reduce-gather-wsl/portable.log)

### Ordered CPU reductions with few outputs

`tensor_sum_to` now uses a constant-stride inner loop for ordered
scalar reductions whenever adjacent reduced axes can be traversed in
their original order. The runtime advances the multidimensional
cursor between row blocks. This benefits reductions to one output,
short reductions, overlapping input and output, and the scalar work
needed for SIMD tails and non-finite tiles. It preserves the
compensated FP64 accumulator, conversion to the output dtype, and
the order of writes for overlapping buffers.

Reductions with fewer than 16 outputs can use SIMD when they fill
one vector and each output has at least 64 terms. That requires at
least two outputs on ARM64 or four on AVX2. The runtime uses stack
scratch and the existing per-output accumulation order for both paths.

| CPU `sum_to` case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP64, one output from 65,537 elements | 1.49× | 1.91× | 1.42× |
| FP16 to FP32, one output from a permuted 17 × 211 × 23 tensor | 1.25× | 1.72× | 1.34× |
| BF16 to FP32, 2,579 × 3 to 1 × 3 | 1.29× | 2.56× | 2.38× |
| FP32 suffix, 5 × 8,193 to 5 × 1 | 1.34× | 3.11× | 2.81× |
| FP64 interleaved, 8 × 7 × 1,025 to 1 × 7 × 1 | 2.19× | 3.25× | 2.81× |
| FP16 prefix, 4,099 × 13 to 1 × 13 | 1.64× | 1.48× | 1.61× |
| FP32 suffix, 5 × 65 to 5 × 1 | 1.32× | 1.67× | 1.82× |
| FP32 short scalar reduction, 1,027 × 7 to 1,027 × 1 | 1.19× | 1.99× | 1.40× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. The existing dense, contiguous
interleaved, and gathered controls stayed within 2%. The three-output
BF16 case uses the scalar path on Intel x64.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-reduce-small-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-small-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-reduce-small-wsl.csv)

Direct tests checked 160 dtype and layout combinations around the
dispatch thresholds, output bounds, repeated source offsets, overlap,
FP64 overflow, and non-finite results. The native and bytecode fixture
checks severe cancellation in the five-output case and in the
single-output scalar case.
[Fixture](../TEZZ/tests/regression/tensor_core/broadcast_gradients.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-reduce-small.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-reduce-small-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. On WSL ARM64 the
direct cases passed under AddressSanitizer and UndefinedBehaviorSanitizer
and in a build with SIMD disabled.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-reduce-small-arm64/tensor-core/results.json) · [Sanitizer results](../build/verification/tensor-nn-phase0/cpu-reduce-small-wsl/sanitized.log) · [Portable results](../build/verification/tensor-nn-phase0/cpu-reduce-small-wsl/portable.log)

### Ten Phase 1 CPU kernel paths

This implementation batch covers six dense elementwise operators and
four mixed-precision scaled dot-product attention paths. Both use
runtime AVX2 or NEON dispatch and retain portable C paths.

Dense add, subtract, multiply, divide, cast, and ReLU use SIMD at 128
elements or more. The general paths widen to FP64 for arithmetic and
round to the requested output dtype once. The shared conversion code
decodes FP16 subnormals exactly and rounds BF16 stores to nearest,
ties to even. Same-type FP16 ReLU uses integer lanes to preserve
positive values and signed zero, zero negative numeric values, and
quiet NaNs. Elementwise SIMD allows same-type in-place execution.
Partially overlapping or differently typed overlapping buffers keep
the ordered scalar path. [Broadcast arithmetic](#simd-for-cpu-broadcast-arithmetic)

Mixed FP16, BF16, and FP32 attention uses SIMD for forward evaluation
and the query, key, and value gradients. It requires unit feature
strides, at least 16 query/key features and 16 value features, and
at least two keys. The kernel keeps the existing FP64 dot-product
order, masking, compensated value sums, and workspace. The same
dispatch serves explicit gradients and the dynamic autograd tape.
Overlapping buffers and unsupported strides use the scalar path.

| Completed CPU path | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16 to BF16 cast | 3.39× | 2.53× | 1.91× |
| FP16 + BF16 to FP32 | 4.59× | 3.77× | 2.22× |
| FP16 − BF16 to FP32 | 4.49× | 3.87× | 2.75× |
| FP16 × BF16 to FP32 | 4.80× | 3.84× | 2.43× |
| FP16 ÷ BF16 to FP32 | 4.60× | 3.63× | 2.19× |
| FP16 ReLU | 184.25× | 89.88× | 103.05× |
| Mixed attention forward | 3.03× | 1.88× | 2.70× |
| Mixed attention query gradient | 2.74× | 1.65× | 2.39× |
| Mixed attention key gradient | 2.88× | 1.65× | 2.16× |
| Mixed attention value gradient | 2.77× | 1.46× | 1.97× |

These are median paired CPU kernel speedups over 11 pinned-core
trials against the preceding runtime. The elementwise inputs had
262,147 elements. FP16 ReLU median time went from 2.605 ms to 0.0145
ms on Intel, from 2.316 ms to 0.0257 ms on Windows ARM64, and from
2.358 ms to 0.0229 ms on WSL ARM64. The attention case used four
query heads, two KV heads, 33 queries, 129 keys, and feature widths
65 and 67. Query storage was FP16, key storage was BF16, and value,
upstream, and result storage were FP32. The FP32 attention controls
stayed within 5%. The samples also include pure BF16 attention and
FP32 elementwise throughput.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-phase1-batch-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-phase1-batch-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-phase1-batch-wsl.csv)

Direct tests covered 288 elementwise dtype combinations, all FP16 and
BF16 bit patterns for cast and ReLU, overlapping buffers, and 192
attention dtype, causal-mode, and gradient combinations. The attention
comparisons use relative tolerance `2e-6` or absolute tolerance
`2e-8`. The fixtures also verify odd feature tails, grouped causal
attention, masked non-finite values, and gradients through the mixed
autograd tape.
[Elementwise fixture](../TEZZ/tests/regression/tensor_core/shapes_and_precision.tn) · [Attention fixture](../TEZZ/tests/regression/tensor_core/attention_gradients.tn) · [Autograd fixture](../TEZZ/tests/regression/tensor_core/dynamic_attention.tn)

Intel x64, Windows ARM64, and WSL ARM64 each passed 116 tensor-core
checks. The two Windows machines also passed 44 SDK AI checks each.
The real-device typed CUDA training fixture passed in native and
bytecode modes on the RTX 3060. WSL ARM64 passed direct checks under
AddressSanitizer and UndefinedBehaviorSanitizer and in a CPU-only
build with SIMD disabled. The existing reduction references also
passed on Windows ARM64 and WSL ARM64 after the conversion changes.
[Intel suites and CUDA](../build/verification/tensor-nn-phase0/intel-cpu-phase1-batch-full.log) · [Windows tensor core](../build/verification/tensor-nn-phase0/cpu-phase1-batch-arm64/tensor_core/results.json) · [Windows SDK AI](../build/verification/tensor-nn-phase0/cpu-phase1-batch-arm64/sdk_ai/results.json) · [WSL tensor core](../build/verification/tensor-nn-phase0/cpu-phase1-batch-wsl/tensor_core/results.json) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-phase1-batch-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-phase1-batch-wsl/portable.log)

### SIMD for CPU broadcast arithmetic

Broadcast add, subtract, multiply, and divide use AVX2 or NEON
when the output has at least 128 elements and the innermost axes
form a run of at least 16 elements. Each input may advance
contiguously or repeat one value throughout the run. The runtime
traverses outer axes using the validated layout, widens to FP64 for
arithmetic, and rounds once to the output dtype. The path supports
FP16, BF16, FP32, and FP64 for both inputs and the result.

Short runs, non-unit inner input strides, and overlapping buffers
use the existing scalar traversal. The SIMD path uses fixed stack
scratch and falls back to scalar operations for run tails.

| CPU broadcast case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP32 row-vector addition | 6.51× | 2.32× | 3.30× |
| FP16 − BF16 with repeating right operand | 4.90× | 2.02× | 4.16× |
| BF16 ÷ FP32 with repeating left operand | 5.41× | 3.01× | 7.10× |
| Rank-four FP64 multiplication | 6.87× | 2.42× | 2.49× |
| FP16 scalar broadcast with BF16 output | 3.92× | 1.99× | 2.58× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. The Intel short-run scalar control
measured 0.95× on the final run. Other scalar controls were within 2%.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-broadcast-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-broadcast-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-broadcast-wsl.csv)

The direct oracle compared 2,048 dtype, operation, and layout
combinations and checked overlapping storage and invalid descriptors.
The broadcast fixture exercises all four operations with 17-element
rows and checks the dynamic tensor entry point. It passed in native
and bytecode modes on all three platforms. The direct oracle also
passed on WSL with AddressSanitizer and UndefinedBehaviorSanitizer
and with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/broadcast_gradients.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-broadcast.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-broadcast-wsl.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-broadcast-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-broadcast-wsl/portable.log)

Windows ARM64 passed all 116 tensor-core checks and the direct
elementwise and attention controls.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-broadcast-arm64/tensor-core/results.json) · [Direct controls](../build/verification/tensor-nn-phase0/cpu-broadcast-arm64/dense-controls.log)

### CPU softmax exponent reuse and explicit gradients

Softmax evaluates each shifted exponential once for rows with 8–512
FP16, BF16, or FP32 values, using a 4 KiB stack buffer shared across
rows. FP64 rows with at least eight values temporarily store the
exponentials in the destination before normalizing. Both paths support
exact in-place calls, including the FP64 score normalization in CPU
attention. The existing path handles shifted buffer overlap and wider
FP16, BF16, and FP32 rows. NaN and infinity handling and the
denominator's accumulation order are preserved.

Explicit softmax gradients use AVX2 or NEON for the output pass when
the row has at least 16 values and the tensor has at least 128. The
dot product uses the original ordered calculation. A vector of zero
probabilities writes positive zero without reading its upstream
values. Mixed zero and nonzero vectors use the ordered scalar output
pass. [Dynamic tape accumulation](#simd-for-cpu-softmax-autograd)

| CPU softmax case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP32 forward, 256 × 129 | 1.60× | 1.54× | 1.59× |
| BF16 forward, 129 × 257 | 1.74× | 1.32× | 1.60× |
| FP64 forward, 64 × 1,025 | 1.48× | 1.37× | 1.51× |
| FP32 gradient, 256 × 129 | 1.60× | 1.44× | 1.87× |
| FP16/BF16 gradient to FP32, 129 × 257 | 1.47× | 1.22× | 1.07× |
| FP64 gradient, 64 × 1,025 | 1.65× | 1.66× | 1.34× |
| FP32 gradient with two nonzero probabilities per row, 256 × 129 | 1.66× | 1.31× | 2.17× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. Short and wide FP32 forward controls
stayed within 4% of baseline. The mixed-attention forward control
measured 1.01–1.02× end to end for the attention operator.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-softmax-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-softmax-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-softmax-wsl.csv)

Direct comparisons covered all four dtypes, cache and SIMD thresholds,
NaNs, infinities, signed zero, in-place and shifted overlap, and mixed
attention. The native and bytecode training fixture checks explicit
gradients with infinite upstream values at zero-probability positions
and checks the dynamic softmax output.
[Fixture](../TEZZ/tests/regression/tensor_core/training.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-softmax.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-softmax-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. The direct comparisons
passed on WSL under AddressSanitizer and UndefinedBehaviorSanitizer
and in a build with SIMD disabled.
[Tensor-core results](../build/verification/tensor-nn-phase0/cpu-softmax-arm64/tensor-core/results.json) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-softmax-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-softmax-wsl/portable.log)

### SIMD for CPU softmax autograd

CPU softmax backward on the dynamic tape now uses AVX2 or NEON for
FP16, BF16, and FP32 probabilities with FP32 adjoints. The path needs
at least 16 values per row and 128 elements per tensor. It preserves
the order of the FP64 dot product, rounds each gradient contribution
to FP32 before adding it to the stored adjoint, and leaves adjoints
untouched at zero-probability positions. The scalar path handles
shifted overlaps and smaller shapes. The kernel uses fixed stack
scratch.

| CPU softmax tape case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Dense FP32, 256 × 129 | 2.08× | 1.40× | 1.33× |
| Dense FP16, 129 × 257 | 2.14× | 1.16× | 1.35× |
| Dense BF16, 129 × 257 | 2.38× | 1.32× | 1.37× |
| Sparse FP32, 256 × 129 | 2.27× | 1.31× | 2.28× |
| Sparse BF16, 129 × 257 | 3.00× | 1.14× | 1.91× |

These are median paired kernel speedups over 11 pinned-core trials
against the preceding runtime. Sparse rows contain two nonzero
probabilities. The seven-column scalar control stayed within 1%.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-softmax-tape-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-softmax-tape-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-softmax-tape-wsl.csv)

The direct checks compare repeated calls into populated adjoints,
including a case where rounding only after the addition would produce
a different result. They also cover masked infinities and NaNs,
signed zero, exact and shifted aliases, and the explicit gradient
path. At the language entry point, the mixed-precision fixture
accumulates into a BF16 leaf across two separately recorded forward
passes. The backward call consumes the tape for each graph.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_cpu_mixed_tape.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-softmax-tape.log) · [WSL fixture](../build/verification/tensor-nn-phase0/cpu-softmax-tape-wsl/final-fixture/results.json)

Windows ARM64 passed all 116 tensor-core checks and a separate run of
the two-pass fixture. The direct checks passed on WSL under
AddressSanitizer and UndefinedBehaviorSanitizer and with SIMD disabled.
[Windows tensor core](../build/verification/tensor-nn-phase0/cpu-softmax-tape-arm64/tensor-core/results.json) · [Windows two-pass fixture](../build/verification/tensor-nn-phase0/cpu-softmax-tape-arm64/final-fixture/results.json) · [WSL sanitizer](../build/verification/tensor-nn-phase0/cpu-softmax-tape-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-softmax-tape-wsl/portable.log)

### FP64 CPU softmax tape accumulation

The FP64 tape now accumulates softmax gradients directly into the
input adjoint. This removes a temporary tensor and its extra
accumulation pass for disjoint buffers. AVX2 and NEON handle wide
final-axis rows and process adjacent independent lanes for middle-axis
reductions. Causal rows retain their original per-row limits. The
runtime preserves dot-product order, IEEE arithmetic inside the
active region, and positive-zero contributions outside that region.
Short or narrow layouts use the ordered C kernel. Shifted aliases
stage the contribution before applying it so writes cannot change
later reads.

For a 16 × 65 × 129 FP64 tensor with disjoint buffers, direct
accumulation removes 1,073,280 bytes of temporary gradient data
per tape step.

| Windows ARM64 FP64 tape step | Previous SDK | Native accumulation |
| --- | ---: | ---: |
| Final axis | 43.318 ms | 0.141 ms |
| Causal final axis | 41.374 ms | 0.044 ms |
| Middle axis | 43.318 ms | 0.092 ms |
| Causal middle axis | 41.094 ms | 0.034 ms |

These are median per-step times from 11 paired, pinned-core trials
of 60 updates on the same 16 × 65 × 129 tensor. Both executables
used the same compiler. The benchmark times the backward tape
step on an existing graph, including the previous implementation's
temporary allocation and per-element multidimensional offset
calculation. It excludes the rest of the training step.
[Benchmark fixture](../build/verification/tensor-nn-phase0/bench_softmax_f64.tn) · [Raw samples](../build/verification/tensor-nn-phase0/cpu-softmax-f64-arm64/sdk-benchmark.csv)

The language fixture exercises the typed FP64 tape and the SDK's
causal middle-axis path. Both native and bytecode passed on Intel
x64, Windows ARM64, and WSL ARM64. Direct checks covered signed zeros,
NaNs and infinities, invalid dimensions, repeated accumulation,
and exact and shifted aliases. Windows ARM64 passed all 116
tensor-core checks. WSL direct tests passed under AddressSanitizer
and UndefinedBehaviorSanitizer and with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/training.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-softmax-f64.log) · [Windows tensor core](../build/verification/tensor-nn-phase0/cpu-softmax-f64-arm64/tensor-core/results.json) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-softmax-f64-wsl.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-softmax-f64-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-softmax-f64-wsl/portable.log)

### Bounded CPU cross-entropy gradient workspace

Explicit cross-entropy gradients and CPU autograd reuse the shifted
exponentials for rows of 16–512 classes. One 4 KiB stack buffer is
reused across rows. On eligible FP64 tape calls, AVX2 or NEON also
computes and accumulates the logits and target gradients. The tape
skips the softmax denominator when only the target gradient is
requested. Forward loss only reads a logit in its weighted-gap pass
when its normalized target weight is positive.

The implementation keeps the original denominator and target-mass
accumulation order. The tape validates every row before writing
gradients. Overlapping output buffers use the original traversal, and
the tape reuses exponentials only in round-to-nearest mode.

| CPU cross-entropy case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Explicit FP16/BF16 gradient, 257 × 129 | 1.34× | 1.33× | 2.25× |
| Explicit FP64 gradient, 129 × 257 | 1.19× | 1.19× | 2.35× |
| FP64 tape, both gradients | 1.09× | 1.19× | 1.23× |
| FP64 tape, logits only | 1.04× | 1.20× | 1.21× |
| FP64 tape, targets only | 1.44× | 1.31× | 1.32× |

These are median paired speedups over 11 pinned-core trials against
the preceding CPU runtime. All tape cases used 129 × 257 tensors.
The wide FP32 explicit-gradient control was up to 3% slower on
Windows ARM64.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-wsl.csv)

The direct checks exercised all input and output dtype triples,
cache boundaries, extreme logits, aliased or omitted destinations,
and invalid targets. The FP64 classification fixture verifies an
explicit logits gradient and target-only autograd on a 17-class row.
It passed in native and bytecode modes on all three platforms.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_classification.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-cross-entropy.log) · [WSL verification](../build/verification/tensor-nn-phase0/cpu-cross-entropy-wsl.log)

Windows ARM64 passed all 116 tensor-core checks. The direct comparisons
also passed on WSL with AddressSanitizer and UndefinedBehaviorSanitizer
and with SIMD disabled.
[Windows tensor core](../build/verification/tensor-nn-phase0/cpu-cross-entropy-arm64/tensor-core/results.json) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-cross-entropy-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-cross-entropy-wsl/portable.log)

### Bounded mixed-precision CPU cross-entropy backward

Dynamic CPU autograd widens FP16 and BF16 logits and targets one
row at a time. Rows wider than 512 classes use 512-value tiles.
The kernel combines the target mass, softmax denominator, and
weighted target gap in one pass while preserving each sum's order.
Short rows reuse exponentials in round-to-nearest mode. Wide rows
reuse the first 256 row maxima computed during validation.

The kernel validates the entire batch before writing FP32 adjoints.
Overlapping input and adjoint buffers, or overlapping adjoints, use
the existing staging path to preserve accumulation behavior. On WSL
ARM64, allocation tracing for a 1,024 × 1,025 FP16/BF16 backward pass
measured 8,396,990 bytes of peak temporary heap use before the change
and zero heap allocations afterward. The updated path also passed
with allocations forced to fail. It uses 8 KiB of fixed scratch arrays.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-wsl/verification.log)

| CPU cross-entropy backward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16/BF16, both gradients, 129 × 257 | 1.08× | 1.14× | 1.08× |
| FP16/BF16, logits only, 129 × 257 | 1.04× | 1.21× | 1.05× |
| FP16/BF16, targets only, 129 × 257 | 1.01× | 1.29× | 1.00× |
| BF16/FP16, both gradients, 65 × 1,025 | 1.09× | 1.02× | 1.26× |
| BF16/FP16, both gradients, 273 × 513 | 1.08× | 1.02× | 1.24× |
| FP16/BF16, both gradients, 4,096 × 11 | 1.02× | 1.17× | 1.49× |
| FP32 control, both gradients, 129 × 257 | 0.99× | 1.00× | 1.00× |

Values are median paired speedups over 11 pinned-core trials against
the preceding runtime.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-wsl.csv)

The TezzNative regression checks both adjoints for mixed FP16/BF16
inputs and passed in native and bytecode modes on all three platforms.
Windows ARM64 passed all 116 tensor-core checks. Direct comparisons
against the preceding runtime covered all FP32-family operand pairs,
overlapping and omitted adjoints, extreme inputs, and invalid late rows.
WSL also passed with alternate rounding modes, with address and
undefined-behavior sanitizers, and with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_classification.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-cross-entropy-mixed.log) · [Windows tensor core](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-arm64/tensor-core/results.json) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-cross-entropy-mixed-wsl/portable.log)

### CPU mean-squared-error gradients

The dense dynamic CPU tape reads FP16 and BF16 operands in place
for mean-squared-error backward. It computes residuals and scales
them in FP64, then rounds each contribution before accumulating
into the FP32 input and target adjoints. A reduced-precision input
that overlaps an adjoint still uses a snapshot. Shifted overlaps
between the buffers used by the kernel keep the scalar update order.

The explicit `tensor_mse_grad` kernel and mixed-precision tape
dispatch to AVX2 or NEON for eligible buffers with at least 128
elements. The explicit gradient supports every FP16, BF16, FP32,
and FP64 input and output combination at the C runtime boundary.
Scalar tails and the portable C implementation use the same
arithmetic. FP32-only tape backward keeps its specialized loop.

On WSL ARM64, the 1,048,576-element FP16/BF16 tape kernel used
8,388,798 bytes of temporary heap space before the change and made
zero heap allocations afterward. It also passed with allocations
forced to fail. These measurements cover the backward kernel.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-mse-vjp-wsl/verification.log)

| CPU MSE gradient case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16/BF16 tape, both adjoints | 7.08× | 1.02× | 2.12× |
| FP16/BF16 tape, target only | 7.21× | 1.00× | 1.78× |
| FP32 tape, both adjoints | 1.01× | 1.00× | 1.01× |
| FP32 tape, target only | 1.00× | 1.00× | 0.99× |
| FP16/BF16 explicit gradient, FP32 output | 5.26× | 4.14× | 4.57× |
| FP64 explicit gradient | 5.95× | 7.27× | 3.41× |

Values are median paired speedups over 11 pinned-core trials at 131,073
elements against the preceding runtime. The Windows ARM64 mixed tape
timings were close to baseline, with the temporary heap savings.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-mse-vjp-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mse-vjp-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-mse-vjp-wsl.csv)

Direct comparisons covered dtype combinations, SIMD tails, optional
and overlapping adjoints, subnormals, infinities, NaNs, and signed
zero. The TezzNative fixture checks both adjoints against the
explicit gradient, then verifies a second backward accumulation.
It passed in native and bytecode modes on Intel x64, Windows ARM64,
and WSL ARM64. All 116 Windows ARM64 tensor-core checks passed.
WSL also passed with AddressSanitizer and UndefinedBehaviorSanitizer
and with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_cpu_mixed_tape.tn) · [Intel verification](../build/verification/tensor-nn-phase0/intel-cpu-mse-vjp.log) · [Windows tensor core](../build/verification/tensor-nn-phase0/cpu-mse-vjp-arm64/tensor-core/results.json) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-mse-vjp-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-mse-vjp-wsl/portable.log)

### Bounded mixed-precision CPU Conv2D backward

The dense dynamic CPU tape widens FP16 and BF16 input planes and
filters into at most 20 KiB of fixed scratch arrays. It reuses the
FP32 convolution kernels for packed data. Larger input planes use
row tiles for filter gradients, and oversized filters use typed
reads for input gradients. Bias-only backward sums the upstream
gradient directly. Each adjoint preserves its batch and spatial
accumulation order. Overlapping buffers use the existing staged path.

The WSL allocation trace measured 262,622 bytes of temporary heap
space for an 8 × 8 × 32 × 32 input and 264,390 bytes for a
257 × 257 input plane before the change. Both cases made zero
heap allocations afterward and passed with allocations forced to
fail. These measurements cover the backward kernel on dense buffers.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-mixed-wsl/verification.log)

| CPU Conv2D backward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Mixed padded 3 × 3, all gradients | 1.01× | 1.02× | 1.01× |
| Mixed padded 3 × 3, input only | 1.08× | 1.06× | 1.05× |
| Mixed padded 3 × 3, weights only | 1.01× | 1.02× | 1.03× |
| Mixed padded 3 × 3, bias only | 60.04× | 4.59× | 4.75× |
| Mixed pointwise 1 × 1, all gradients | 1.04× | 1.00× | 0.99× |
| Mixed stride two, all gradients | 0.87× | 0.97× | 1.03× |
| Mixed 67 × 79 input plane, all gradients | 0.72× | 0.99× | 0.95× |
| FP32 padded 3 × 3 control | 0.99× | 1.01× | 1.00× |
| FP32 stride-two control | 1.00× | 1.00× | 0.87× |

Values are median paired speedups over 11 pinned-core trials against
the preceding runtime. Large-plane tiling saves memory at a runtime
cost in some shapes. The FP32 stride-two control also timed slower on
WSL with this build.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-mixed-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-mixed-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-mixed-wsl.csv)

Direct comparisons cover optional and overlapping adjoints,
all FP32-family operand pairs, stride and padding, non-finite
values, and shapes on either side of the workspace limits.
The language fixture verifies the three gradients for a
two-batch, two-channel convolution with padding. It passed in
native and bytecode modes on Intel x64, Windows ARM64, and WSL
ARM64. Both vision and reduced-training fixtures also passed their
CUDA cases on the RTX 3060. The WSL direct checks passed with
AddressSanitizer and UndefinedBehaviorSanitizer and with SIMD disabled.
Windows ARM64 passed all 116 tensor-core and 44 SDK AI checks.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060 verification](../build/verification/tensor-nn-phase0/intel-cpu-conv-mixed.log) · [Windows tensor core](../build/verification/tensor-nn-phase0/cpu-conv-mixed-arm64/tensor-core/results.json) · [Windows SDK AI](../build/verification/tensor-nn-phase0/cpu-conv-mixed-arm64/sdk-ai/results.json) · [WSL sanitizer checks](../build/verification/tensor-nn-phase0/cpu-conv-mixed-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-mixed-wsl/portable.log)

### Packed row strips for large mixed-precision Conv2D weight gradients

Large stride-one input planes pack consecutive rows into the existing
4,096-value input buffer whenever a row fits. Each widened strip feeds
the shared three-tap FP32 weight-gradient loop for every output channel.
The global row offset clips padding and keeps each filter coefficient's
batch and spatial accumulation order across strip boundaries. Wider rows
and larger strides use the existing horizontal tiling path.

| CPU Conv2D backward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16/BF16, 67 × 79 input plane, all gradients | 1.40× | 1.03× | 1.07× |
| FP16/BF16, 67 × 79 input plane, weights only | 1.80× | 1.05× | 1.11× |
| BF16/FP16, 105 × 79 input plane, all gradients | 1.42× | 0.98× | 1.02× |
| BF16/FP16, 105 × 79 input plane, weights only | 1.68× | 1.00× | 1.03× |

These are medians of 11 pinned-core paired trials against the preceding
bounded-memory runtime. A second Intel comparison against the older
full-copy runtime measured 0.99× for all gradients and 1.03× for
weights alone on the 67 × 79 case. The 105 × 79 combined case
measured 0.95× against that older runtime. The WSL mixed stride-two
control measured 0.91× against the preceding bounded-memory build.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-strips-intel.csv) · [Intel full-copy comparison](../build/verification/tensor-nn-phase0/cpu-conv-strips-intel-staged.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-strips-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-strips-wsl.csv)

The 20 KiB scratch limit still applies. WSL allocation tracing
observed zero heap allocations for the 257 × 257 mixed-precision
backward kernel, which also succeeded with allocations forced to fail.
The regression verifies weight gradients and input gradients across
two strip boundaries in a 105 × 79 plane. Direct comparisons also
cover the 4,096-column packing boundary, optional and overlapping
adjoints, padding, and non-finite inputs.
The native and bytecode fixtures passed on Intel x64, Windows ARM64,
and WSL ARM64. The CUDA cases passed on the RTX 3060. Windows ARM64
passed 116 tensor-core and 44 SDK AI checks. WSL passed the direct
comparisons under AddressSanitizer and UndefinedBehaviorSanitizer and
with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060](../build/verification/tensor-nn-phase0/intel-cpu-conv-strips.log) · [WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-strips-wsl/verification.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-strips-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-strips-wsl/portable.log)

### Direct CPU max-pooling and fused explicit gradients

Reduced-precision forward max-pooling compares FP16 or BF16 values
in their stored representation and writes directly to the destination.
It preserves the first winner on ties, including signed zeros. A NaN
in the first slot wins and later NaNs are skipped. Tracked forward
still saves the winning indices for tape backward.

Explicit gradients find each winner and immediately accumulate its
upstream gradient in window order. FP32 and FP64 destinations
accumulate in their own storage. Disjoint windows can write directly
to a reduced destination. Overlapping reduced destinations accumulate
in FP32 and round once per element. They use 16 KiB of stack scratch
for planes up to 4,096 values or one reusable FP32 plane on the heap
for larger planes. CPU strided operands still use the existing
materialization path.

| WSL dense CPU pooling case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| FP16 forward, 63 × 65 planes | 325,758 B | 0 B |
| BF16 tracked forward, 63 × 65 planes | 325,758 B | 0 B |
| FP32 explicit gradient, 63 × 65 planes | 127,166 B | 0 B |
| FP64 explicit gradient, 63 × 65 planes | 190,654 B | 0 B |
| FP16 overlapping gradient, 63 × 65 planes | 1,286,491 B | 0 B |
| BF16 overlapping gradient, 67 × 67 planes | 1,386,267 B | 18,051 B |

Each case used 16 input planes. Counts exclude the result and any
winner mask retained for the tape.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-maxpool-wsl/verification.log)

| CPU pooling case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16 forward | 1.28× | 2.85× | 2.55× |
| BF16 tracked forward | 1.10× | 0.84× | 1.96× |
| FP32 forward control | 0.97× | 0.98× | 1.01× |
| FP32 explicit gradient | 1.84× | 2.67× | 1.61× |
| FP64 explicit gradient | 1.32× | 2.68× | 1.66× |
| FP16/BF16 explicit gradient | 1.66× | 3.59× | 2.00× |
| FP16 disjoint explicit gradient | 2.13× | 2.84× | 2.61× |
| BF16 overlapping explicit gradient | 0.90× | 0.95× | 2.29× |
| FP16 large overlapping explicit gradient | 0.99× | 1.07× | 1.92× |

Values are median speedups across 11 pinned-core paired trials
against the preceding runtime. The first seven cases use 2 × 2
windows at stride two. The last two use 3 × 3 windows at stride one.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-maxpool-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-maxpool-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-maxpool-wsl.csv)

The regression checks accumulation before narrowing and saved winners
after input mutation. Direct comparisons cover all supported dense CPU
precision pairs and both sides of the scratch limit. ARM64 also
verified all 65,536 bit patterns for each reduced dtype in 1 × 1 pooling.
Native and bytecode vision fixtures passed on Intel x64, Windows
ARM64, and WSL ARM64. The three CUDA vision fixtures passed on
the RTX 3060. Windows ARM64 passed all 116 tensor-core and 44 SDK
AI checks. WSL passed with AddressSanitizer and UndefinedBehaviorSanitizer
and with SIMD disabled.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060 verification](../build/verification/tensor-nn-phase0/intel-cpu-maxpool.log) · [Windows ARM64 exact-value sweep](../build/verification/tensor-nn-phase0/cpu-maxpool-arm64/numeric.log) · [WSL exact-value sweep](../build/verification/tensor-nn-phase0/cpu-maxpool-wsl/numeric.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-maxpool-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-maxpool-wsl/portable.log)

### Bounded mixed-precision CPU Conv2D forward

Dynamic Conv2D with FP16 or BF16 storage widens input strips and
filter blocks into fixed scratch arrays, then reuses the existing
FP32 convolution kernels. Wide inputs use column tiles. Shapes
whose filter or minimum input window exceeds the packing limits
use a direct typed loop. Products accumulate in FP32 from the
bias in filter order, with a single final narrowing for reduced
outputs. Padding skips out-of-bounds products, including those
with non-finite coefficients.

The packed path uses up to 24 KiB of scratch arrays. On WSL ARM64
it removed all temporary heap allocations in the three dense
cases below. The returned tensor and its storage remain outside
the temporary figures. CPU strided operands still use their usual
packing before the convolution.

| Dense CPU Conv2D forward case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| FP16 input, weights, and bias, 66 × 67 plane | 850,588 B | 0 B |
| BF16 input and bias, FP16 weights, 66 × 67 plane | 284,477 B | 0 B |
| FP16 input, weights, and bias, 5 × 1,025 plane | 131,636 B | 0 B |

[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-wsl/verification.log)

| CPU Conv2D forward case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Mixed padded 3 × 3 | 0.93× | 1.29× | 1.10× |
| Mixed large strips | 1.04× | 0.95× | 1.06× |
| Mixed stride two | 0.85× | 1.01× | 1.14× |
| Mixed pointwise 1 × 1 | 1.10× | 0.95× | 1.34× |
| FP16 padded 3 × 3 | 1.25× | 1.00× | 1.09× |
| BF16 large strips | 1.27× | 0.98× | 1.11× |
| FP16 wide tiles | 1.19× | 0.82× | 0.80× |
| FP32 control | 0.96× | 0.96× | 1.08× |

Values are median speedups over 11 pinned-core paired trials against
the preceding runtime. The wide FP16 tile case used less temporary
memory on WSL and took longer on both ARM64 builds. Mixed stride-two
convolution also took longer on Intel.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-wsl.csv)

Direct comparisons cover precision triples, stride and padding,
row and column tile boundaries, oversized filters, and non-finite
inputs. The language regression checks outputs at strip boundaries
and in the final column tile of a reduced-precision result. The vision
fixtures passed in native and bytecode modes on all three platforms,
including CUDA cases on the RTX 3060. Windows ARM64 passed 116 tensor-core
and 44 SDK AI checks.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060 verification](../build/verification/tensor-nn-phase0/intel-cpu-conv-forward-mixed.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-forward-mixed-wsl/portable.log)

### Bounded staging for explicit CPU Conv2D gradients

Input gradients read the weights and seed. Weight gradients read the
input and seed. The CPU FP32-family paths use the other operand's shape
and dtype without packing its values, even when it is a strided view.
The bias gradient reads the seed directly and keeps its compensated
sum and final conversion through FP32 for reduced outputs.

Reduced seeds are widened in blocks of up to 8,192 values. Oversized
seed planes use typed reads. Input and weight gradients accumulate in
FP32 in the existing order. Reduced results narrow after all
contributions to each value. The packed path uses two 32 KiB scratch
arrays and can call the existing mixed convolution kernels, which
use up to 20 KiB of their own scratch arrays. A reduced gradient
whose batch or filter group exceeds the stack capacity reuses a
single FP32 heap buffer.

| WSL CPU Conv2D gradient case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| Mixed input gradient with FP32 seed | 73,022 B | 0 B |
| Mixed weight gradient with FP32 seed | 73,022 B | 0 B |
| Mixed input gradient with strided shape operand | 252,412 B | 0 B |
| Mixed weight gradient with strided shape operand | 217,148 B | 0 B |
| FP16 input gradient, 65 × 67 plane | 1,116,412 B | 69,775 B |
| BF16 weight gradient, 65 × 67 input plane | 838,844 B | 0 B |
| BF16 bias gradient, 65 × 67 seed plane | 557,662 B | 0 B |

Temporary figures exclude returned tensors. The results use four
batches, four input channels, eight output channels, and 3 × 3 filters.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-wsl/verification.log)

| CPU Conv2D gradient timing | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| Mixed input, FP32 seed | 1.17× | 1.06× | 1.08× |
| Mixed weight, FP32 seed | 1.01× | 1.01× | 1.02× |
| Mixed input, reduced seed | 1.18× | 1.06× | 1.08× |
| Mixed weight, reduced seed | 1.00× | 0.95× | 0.98× |
| FP16 input, 65 × 67 plane | 1.60× | 1.01× | 1.13× |
| BF16 weight, 65 × 67 input plane | 1.31× | 0.99× | 1.04× |
| BF16 bias, 65 × 67 seed plane | 1.25× | 0.94× | 1.28× |

Values are median speedups across 11 pinned-core paired trials.
The Windows ARM64 bias case and some reduced weight cases took
slightly longer while using less memory.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-wsl.csv)

The regression verifies cancellation across output channels and batches
before narrowing. Direct checks cover dtype combinations, sliced
operands, non-finite values, and buffer limits. Native and bytecode
fixtures passed on Intel x64, Windows ARM64, and WSL ARM64. The CUDA
fixtures passed on the RTX 3060. Windows ARM64 passed all 116 tensor-core
and 44 SDK AI checks. WSL passed AddressSanitizer and
UndefinedBehaviorSanitizer and the SIMD-disabled comparison.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060 verification](../build/verification/tensor-nn-phase0/intel-cpu-conv-explicit-grad.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-explicit-grad-wsl/portable.log)

### Tiled large FP16 and BF16 CPU Conv2D input gradients

When a reduced input-gradient batch exceeds 8,192 elements, the dense
CPU kernel accumulates one tile in FP32 and narrows each value after
its last contribution. Stride-one tiles pack seed rows and filter blocks
for the existing SIMD accumulation kernel. The portable path visits only
the seed and tap ranges that intersect each tile. It also handles wide
rows and larger strides while preserving accumulation order and padding.
The scratch arrays use up to 68 KiB on the stack. Strided operands
that supply values still use the existing materialization path.

| WSL dense input-gradient case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| FP16, 65 × 67 planes | 69,775 B | 0 B |
| BF16, 8,195-column planes | 98,435 B | 0 B |
| BF16, 105 × 101 seed planes | 84,935 B | 0 B |

Temporary heap figures exclude the returned tensor.
[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-wsl/verification.log)

| CPU input-gradient case | Intel x64 | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: | ---: |
| FP16, 65 × 67 planes | 1.06× | 1.17× | 1.07× |
| BF16, 105 × 101 seed planes | 10.95× | 7.35× | 7.29× |
| BF16, 8,195-column planes | 1.42× | 1.17× | 1.47× |
| FP16, 69 × 71 planes, stride two | 1.28× | 1.18× | 0.85× |

Values are medians of 11 pinned-core paired trials against the
preceding runtime. The stride-two case on WSL uses less temporary
heap space and takes longer.
[Intel samples](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-intel.csv) · [Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-wsl.csv)

The regression verifies cancellation across output channels before
narrowing, including values on both sides of a column tile boundary.
Direct comparisons cover padded and strided windows, large seed planes,
and non-finite reduced inputs. The native and bytecode vision fixtures
passed on Intel x64, Windows ARM64, and WSL ARM64, with CUDA cases
on the RTX 3060. Windows ARM64 passed all 116 tensor-core and 44 SDK AI
checks. WSL passed the SIMD-disabled and sanitizer comparisons.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Intel and RTX 3060 verification](../build/verification/tensor-nn-phase0/intel-cpu-conv-input-tiles.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-input-tiles-wsl/portable.log)

### Tiled large FP16 and BF16 CPU Conv2D weight gradients

When one output channel has more than 8,192 filter coefficients, the
dense CPU kernel accumulates groups of input channels into a fixed
FP32 buffer. A single filter larger than the buffer uses coefficient
strips. Each strip packs only its valid input spans and visits seed
coordinates in the existing order. The result narrows after all
batches have contributed. Large seeds can still use the typed path,
and strided operands that supply values can still require materialization.

The weight path uses two 32 KiB scratch arrays and can call the mixed
convolution helper, which uses up to 20 KiB of its own scratch arrays.
The allocation measurements exclude the returned tensor.

| WSL dense weight-gradient case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| FP16, 130 input channels with 8 × 8 filters | 33,375 B | 0 B |
| BF16, 1 × 8,201 filter | 32,899 B | 0 B |
| BF16, 8,201 × 1 filter | 32,899 B | 0 B |

[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-wsl/verification.log)

| CPU weight-gradient case | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: |
| FP16, 130 input channels with 8 × 8 filters | 1.00× | 1.02× |
| BF16, 1 × 8,201 filter | 14.80× | 11.02× |
| FP16, 1 × 8,193 filter, stride two | 1.32× | 0.91× |

These values are median speedups across 11 pinned-core paired
trials against the preceding runtime. The wide stride-two case
took about 9% longer on WSL.
[Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-wsl.csv)

The regression verifies cancellation across batches in both a split
channel group and an oversized filter. Direct comparisons cover
filter axes, padding, stride, and non-finite reduced inputs.
The native and bytecode vision fixtures passed on Windows ARM64 and
WSL ARM64. The mixed vision fixture also passed with a Windows x64
cross-build running under emulation. Windows ARM64 passed all 116
tensor-core and 44 SDK AI checks. WSL passed the sanitizer and
SIMD-disabled comparisons. Physical Intel and RTX 3060 verification
is pending because the Intel host timed out.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Emulated x64 verification](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-x64/verification.log) · [WSL sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-wsl/sanitized.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-weight-tiles-wsl/portable.log)

### Direct strided CPU Conv2D forward

CPU Conv2D forward now reads input, filter, and optional bias views
at their actual storage offsets and strides. FP16, BF16, and FP32
inputs use the existing FP32 accumulation kernels when their windows
fit the fixed tile buffers. FP64 views and oversized FP32-family windows
use scalar stride-aware loops. Each result keeps the existing filter
accumulation order, padding rules, and dtype conversion.

The FP32-family packed path uses up to 24 KiB of stack scratch.
The following WSL heap figures exclude the output tensor and count
the temporary operand copies made during forward execution.

| Strided CPU forward case | Previous temporary heap | Updated temporary heap |
| --- | ---: | ---: |
| FP16, 66 × 67 input planes | 142,381 B | 0 B |
| BF16 input and bias with FP16 filters, 66 × 67 input planes | 142,381 B | 0 B |
| FP16, 1,025-column input planes | 41,313 B | 0 B |
| FP32, 66 × 67 input planes | 284,477 B | 0 B |
| FP64, 31 × 51 input planes | 51,485 B | 0 B |

[WSL allocation trace](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-wsl/verification.log)

| CPU forward timing | Windows ARM64 | WSL ARM64 |
| --- | ---: | ---: |
| Mixed padded 3 × 3 | 1.13× | 1.16× |
| Mixed stride two | 1.11× | 1.15× |
| Mixed pointwise | 2.10× | 1.61× |
| FP16 wide tiles | 2.39× | 1.71× |
| FP32 strided | 1.13× | 1.11× |
| FP64 strided | 1.43× | 0.80× |

Values are median speedups over 11 pinned-core paired trials. Dense
controls were within 2% of baseline. The tested FP64 view took about
26% longer on WSL while eliminating its temporary operand copies.
[Windows ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-arm64.csv) · [WSL ARM64 samples](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-wsl.csv)

The language regression checks a mixed-precision convolution with
simultaneous input, filter, and bias slices. Direct comparisons cover
nonzero view offsets, sliced batch and spatial axes, FP32 and FP64,
padding, larger strides, and non-finite reduced operands.
Windows ARM64 passed all 116 tensor-core and 44 SDK AI checks.
The vision fixture passed in native and bytecode modes on WSL ARM64
and Windows x64 under emulation. WSL passed the SIMD-disabled and
matched sanitizer comparisons. Physical Intel and RTX 3060 checks
remain pending host access.
[Fixture](../TEZZ/tests/regression/tensor_core/dynamic_vision_mixed.tn) · [Emulated Windows x64](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-x64/verification.log) · [WSL portable build](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-wsl/portable.log) · [WSL matched sanitizers](../build/verification/tensor-nn-phase0/cpu-conv-strided-forward-wsl/sanitized-matched.log)

### Dense FP32 training updates and x64 INT8 projections

Dense, disjoint FP32 tensors now use NEON or AVX2 for AdamW and momentum.
The optimizer uses hardware square root and division and preserves the
platform compiler's floating-point contraction policy. Large AdamW updates
can partition their writes across the existing CPU worker budget. Dense
FP32 addition, subtraction, and multiplication use FP32 SIMD lanes.
The INT8 AVX2 kernel shares activation conversions across two adjacent
output columns and selects the kernel once per operation.

| CPU workload | Host | Previous | Updated |
| --- | --- | ---: | ---: |
| AdamW, 1,048,579 FP32 elements, one worker | Windows ARM64 | 4.12 ms | 0.54 ms |
| AdamW, 1,048,579 FP32 elements, up to four workers | Windows ARM64 | 4.12 ms | 0.40 ms |
| AdamW, 1,048,579 FP32 elements, one worker | Intel x64 | 4.09 ms | 0.66 ms |
| AdamW, 1,048,579 FP32 elements, up to four workers | Intel x64 | 4.09 ms | 0.55 ms |
| Momentum, 65,539 FP32 elements | Windows ARM64 | 0.215 ms | 0.011 ms |
| Add, 1,048,595 FP32 elements | WSL ARM64 | 0.954 ms | 0.216 ms |
| INT8 affine, 1 × 896 × 16,001 | Intel x64 | 1.49 ms | 1.24 ms |

These are median per-operation times from paired Release runs. The INT8
timings include activation quantization and output allocation. The measured
Intel AdamW update took 0.72 ms with a two-worker budget. The large Intel
FP32 add, subtract, and multiply cases stayed close to the prior timings.

On Windows ARM64, the single-worker AdamW comparison against the equivalent
raw-buffer C++ and Rust loops measured 0.558 ms for TezzNative, 0.550 ms for
Clang C++, and 0.480 ms for Rust. The parameter and moment buffers matched
bit for bit. The Windows and WSL kernel comparisons also checked odd
lengths, strided optimizer operands, and IEEE FP32 edge values.

The four-step Stories260K CPU run produced byte-identical checkpoints with
held-out cross-entropy of 1.394049. End-to-end training time changed by a few
percent across the measured runs. The ARM64 paired-column experiment slowed
single-token generation on the Qwen2.5 run, so ARM64 continues to use its
existing single-token dispatch.

The Intel Core i5-12400F ran Qwen2.5-0.5B with one CPU worker and generated
32 tokens per request. Every output ID matched the previous build.

| Qwen2.5 INT8 CPU request | First token, previous → updated | Decode, previous → updated |
| --- | ---: | ---: |
| Short prompt | 181 → 171 ms | 18.91 → 19.90 tokens/s |
| Longer prompt | 4,864 → 4,429 ms | 14.86 → 15.31 tokens/s |

The WSL ARM64 short-prompt probe measured 45.18 tokens/s for TezzNative and
70.53 tokens/s for llama.cpp. Both TezzNative builds produced identical
16-token sequences. The llama.cpp GGUF run matched the first 13 output IDs,
so its throughput is an explicitly different quantization comparison.

Windows ARM64 and the CUDA-enabled RTX 3060 each passed 130 tensor-core and
88 SDK AI checks. The SIMD-disabled WSL runtime matched the optimizer,
FP32 arithmetic, and INT8 outputs bit for bit. The focused WSL optimizer
fixture also passed AddressSanitizer and UndefinedBehaviorSanitizer.

[ARM64 measurements](../build/verification/tensor-ai-performance/kernels.json) ·
[Intel measurements](../build/verification/tensor-ai-performance/intel-kernels.json) ·
[Intel model measurements](../build/verification/tensor-ai-performance/intel-models.json) ·
[WSL decoder comparison](../build/verification/tensor-ai-performance/wsl-llama.json) ·
[C++ and Rust comparison](../build/verification/tensor-ai-performance/optimizer-reference.json) ·
[Optimizer regression](../TEZZ/tests/regression/tensor_core/dynamic_optimizer.tn)
