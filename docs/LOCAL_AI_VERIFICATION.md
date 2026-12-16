# Local AI verification

## CUDA prompt attention and Q8 replay

December 16, 2026. The RTX 3060 rerun matched all 32 greedy llama.cpp
output IDs in **16 of 16** cases. On Qwen3 Observatory, output 2 is now
1249, and the remaining 30 tokens match. The other four Qwen3 cases
retained their continuations. We tested the same model hashes and prompt
IDs as the [previous round](#arm64-q8-generation-and-wide-cuda-projections).

The unchanged Snapdragon X Elite package reproduced all 22 original
continuations and 12 previous holdouts. That gives **38/38 exact** on
the original set. Combining the previous ARM64 timings with the new CUDA
timings gives 34 higher decode medians in 38 cases. The CPU replay checked
IDs only. The closest GPU win was 307.1 versus 306.7 tokens/s, within
ordinary timing variation.

### RTX 3060 results

Four timed rounds followed warm-up, using six host threads and a 1024-token
context. First-token time measures generation after loading the model and
includes loopback for llama.cpp. Decode measures the remaining 31 intervals.
The previous column comes from a separate run. Model-specific profiles
apply across all prompts for that model.

| Model and input tokens | Previous first token (ms) | Current first token (ms) | llama.cpp first token (ms) | Current decode (tokens/s) | llama.cpp decode (tokens/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5, 766 | 134.6 | 130.9 | 59.5 | 285.0 | 282.2 |
| Qwen3, 438 Observatory | 116.1 | 94.5 | 42.9 | 206.8 | 184.9 |
| Qwen3, 766 | 212.3 | 165.2 | 69.9 | 185.0 | 138.7 |
| TinyLlama, 768 | 263.6 | 202.5 | 86.1 | 174.6 | 191.8 |

TezzNative decoded faster in both TinyMoE cases and all ten Qwen cases.
TinyLlama improved from 198.9, 195.4, 198.1 and 173.1 to 201.3, 200.8,
200.1 and 174.6 tokens/s. llama.cpp reached 214.2, 214.7, 214.5 and
191.8 tokens/s. All 16 first-token medians favored llama.cpp. On the long
Qwen3 case, decode fell from 190.5 to 185.0 tokens/s as first-token time
improved. These results do not establish an overall speed advantage.

### Profiles and memory

- Qwen3 uses `--cuda-q8-profile adaptive-mma`. CUDA graph capture selects
  integer Q8 projections for initial prefixes of at least 128 tokens and
  mixed arithmetic for shorter ones. A graph retains that choice for its
  lifetime. The selection uses the initial position only.
- TinyLlama uses `--cuda-q8-profile warp-mma`. A warp shares one wide
  feed-forward dot product. Each lane combines two four-byte products
  before applying the block scale.
- Both profiles opt in to `TEZZ_CUDA_PROMPT_MMA=1`. A warp computes 16
  causal queries per tile using FP16 operands and FP32 accumulation.
  The softmax denominator uses the same rounded probabilities as the
  value multiplication. Oversized inputs retry with the existing kernel.
  This path requires fast attention, FP16 support on SM80 or later, head
  width 64 or 128, at least 128 rows and a single page spanning at most
  1024 active positions. Other shapes retain the existing dispatch.
- Qwen2.5 retains `--cuda-q8-profile compact`. Enabling the new attention
  path changed its long continuation during development.
- Projections with at least 512 outputs can reuse quantized activations
  when workspace is available. Long-prompt peak generation tensor memory
  rose from 105.1 to 109.1 MiB for Qwen2.5 and 263.3 to 267.5 MiB for
  Qwen3. TinyLlama stayed at 174.7 MiB. These counters exclude model
  weights. The 95 percent VRAM setting is a ceiling.

### Additional ARM64 cases

We tested three new prompts on Stories15M, Stories42M and Qwen2.5 using
the previous CPU profile and four measured rounds. Eight of nine matched
all 32 IDs and decoded faster. On the duck-counting prompt, Qwen2.5
generated ID 20 at position 3 while llama.cpp generated 15. The report
retains the rankings and excludes that run from speed wins. Agreement with
the reference measures reproducibility and does not establish answer quality.
A separate single-row prefill trial matched the counting case but lost six
other Qwen2.5 continuations across the 15 prompts, so the CPU profile
remains unchanged.

Download the [Windows x64 CUDA decoder](https://tezznative.org/download/language-stability/q8-prompt-20261216/tezznative-q8-win-x64.zip),
[Windows ARM64 CPU decoder](https://tezznative.org/download/language-stability/q8-prompt-20261216/tezznative-q8-win-arm64.zip)
and [SHA-256 manifest](https://tezznative.org/download/language-stability/q8-prompt-20261216/release.json).
Each package includes commands and runtime requirements. Supply your own
GGUF files. Run `python benchmarks/references/check_cuda_q8.py` to verify
the [saved samples](../benchmarks/references/results/q8-prompt.json).
The ARM64 replay arrays follow the preceding report in this order, using
the two pinned groups, six CPU groups and three holdouts.

## ARM64 Q8 generation and wide CUDA projections

December 15, 2026. We repeated the 38 cases from the [grouped attention
comparison](#grouped-cuda-attention) with the same prompt IDs and reference
continuations. An exact match requires all 32 greedy output IDs. The speed
comparison counts only exact matches.

| Windows device | Exact matches | Higher median decode rate than llama.cpp |
| --- | ---: | ---: |
| Snapdragon X Elite | 22/22 | 22/22 |
| RTX 3060 12 GB | 15/16 | 11/15 |
| Combined | 37/38 | 33/37 |

All ten earlier CPU mismatches now match. We also ran four new prompts
each on Stories15M, Stories42M and Qwen2.5 on ARM64. All 12 matched and
decoded faster in two-round tests. These are separate from the main table.

### Reproduce the profiles

Download the standalone [Windows ARM64 CPU](https://tezznative.org/download/language-stability/q8-execution-20261215/tezznative-q8-win-arm64.zip)
or [Windows x64 CUDA](https://tezznative.org/download/language-stability/q8-execution-20261215/tezznative-q8-win-x64.zip)
decoder and [checksums](https://tezznative.org/download/language-stability/q8-execution-20261215/release.json).
Each archive includes instructions. Supply the matching GGUF and Visual C++
runtime. CUDA also needs CUDA 13 cuBLAS. The [raw results](../benchmarks/references/results/q8-execution.json)
record the model hashes, input and output IDs, configurations and timings.
Run `python benchmarks/references/check_cuda_q8.py` from the repository root
to check the saved comparisons offline.

- On ARM64 with dot-product support, enable `TEZZ_CPU_Q8_DOT=1`,
  `TEZZ_CPU_GENERATION_RMS_F32=1` and `TEZZ_CPU_GENERATION_Q8=1`.
  Use `--weight-int8 1` for dense Q8_0 weights. TinyMoE uses raw expert
  weights. The new profile rounds activation scales to half precision and
  aligns dot-product accumulation with the single-row and paired-row
  paths in the Windows reference build. It also adjusts rotary phases,
  attention accumulation and SwiGLU evaluation during generation. The
  profile is opt-in because arithmetic changes can change continuations.
- In `benchmarks/references/compare_moe.py`, use the compact profile for
  Qwen2.5, mixed MMA for Qwen3, and `--cuda-q8-profile wide-mma` for
  TinyLlama. The latter enables `TEZZ_CUDA_Q8_WIDE_FFN=1`. Sixteen lanes
  share a wide feed-forward dot product, changing its reduction order.
  The device test checks partial output blocks and compares results to an
  independent scalar calculation.

### RTX 3060 long prompts

Each pair gives TezzNative followed by llama.cpp at revision `4c0ad42`.
The main comparisons use six host threads and four measured rounds after
warm-up. First-token time includes loopback for llama.cpp. Decode measures
the remaining 31 intervals. A higher median alone does not establish a
repeatable lead. For example, the 438-token Qwen2.5 run differed by only
0.5 tokens/s.

| Model | Input tokens | First token (ms) | Decode (tokens/s) | Matching IDs |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 | 766 | 134.6 / 68.1 | 286.3 / 280.7 | 32/32 |
| Qwen3 | 766 | 212.3 / 65.5 | 190.5 / 139.1 | 32/32 |
| TinyLlama | 768 | 263.6 / 78.0 | 173.1 / 192.0 | 32/32 |

TinyLlama's first token improved from 366.0 ms in the earlier mixed run.
With MMA enabled, the previous executable took 264.0 ms on the same
prompt. The wide kernel therefore explains little of the latency change.
Against that paired executable, the four decode rates changed from
195.9 to 198.9, 195.5 to 195.4, 194.9 to 198.1 and 171.0 to 173.1
tokens/s. All four still trail llama.cpp.

On the 438-token Qwen3 Observatory prompt, CUDA produced ID 334 at
output position 2 where llama.cpp produced 1249. The report includes
the reference rankings. This divergent case is excluded from speed wins.
The data do not establish a consistent advantage across models or devices.

## Grouped CUDA attention

December 15, 2026. On the RTX 3060, TezzNative now processes four adjacent
causal queries per block. Each group reads the same keys and values once
and masks future positions for each query. The kernel preserves the
single-row dot products and reduction order. Partial groups and groups
with non-finite results retry rows independently. The fast path applies
to FP16 or FP32 caches, head widths 64 or 128, at least 128 prompt rows,
and up to 1,024 active tokens within one page.

The CUDA tests compare every output bit against the single-row kernel.
They cover partial groups, nonzero offsets, shared heads, score overflow
and a sentinel just beyond the output. All 19 dense cases across the five
previous CUDA profiles reproduced their previous output IDs. This includes
the mixed and integer profiles that still differ from llama.cpp.

### Paired measurements

The control is the [previous package](#q8-prefill-and-continuations).
Each row uses alternating order over four measured rounds after warmup,
six CPU threads, a 1,024-token context, 1,024-row prompt chunks, a 95%
VRAM ceiling, CUDA Graph replay and greedy generation. The ID column
compares the shared TezzNative output with llama.cpp revision `4c0ad42`.
The timing columns give median first-token milliseconds after model load
and decode tokens per second across the remaining 31 intervals. The
llama.cpp first-token clock includes a loopback server request.

| Model | Prompt | Input IDs | Matching prefix | Previous ms | Current ms | llama.cpp ms | Previous tok/s | Current tok/s | llama.cpp tok/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 | Repeated | 766 | 32/32 | 153.1 | 143.0 | 53.4 | 276.9 | 276.7 | 273.9 |
| Qwen2.5 | Observatory | 438 | 32/32 | 79.7 | 75.9 | 35.9 | 296.7 | 295.8 | 291.4 |
| Qwen3 | Repeated | 766 | 32/32 | 265.0 | 226.0 | 74.6 | 189.4 | 187.7 | 132.1 |
| Qwen3 | Observatory | 438 | 1/32 | 127.4 | 117.4 | 41.9 | 209.7 | 209.9 | 174.6 |
| TinyLlama | Once | 5 | 32/32 | 29.5 | 31.1 | 11.4 | 190.4 | 190.2 | 209.4 |
| TinyLlama | Dragon | 9 | 32/32 | 38.0 | 41.2 | 12.8 | 190.6 | 190.4 | 210.5 |
| TinyLlama | Japan | 6 | 32/32 | 32.3 | 33.5 | 9.3 | 190.3 | 190.2 | 209.8 |
| TinyLlama | Repeated | 768 | 32/32 | 395.4 | 366.0 | 84.0 | 169.7 | 169.7 | 187.0 |

The expanded comparison counts each device, checkpoint and prompt once.
It combines the previous 22 ARM64 cases with 13 rerun GPU cases and three
new GPU inputs (both Observatory rows and the long TinyLlama row).
**27 of 38** matched all 32 IDs. TezzNative decoded faster in **22 of
those 27**. The ten ARM64 differences remain. On Qwen3 Observatory both
TezzNative builds selected ID 334 at output two. An untimed llama.cpp
replay ranked it second, 0.05846 natural log units behind ID 1249.
The paired runs agree on all TezzNative IDs, including this mismatch.

Grouped attention reduced first-token time on the three repeated inputs
by 6.6%, 14.7% and 7.4% respectively. All eight first-token medians
still trail llama.cpp. The three short TinyLlama inputs bypass grouping
and took longer to start in this run. TinyLlama decode also remains
slower on all four prompts.

The repeated prompt uses 761 copies of ` blue` followed by
` The capital of France is`. The observatory prompt contains 18 numbered
weather measurements. The [raw report](../benchmarks/references/results/q8-attention.json)
includes the exact text, token IDs and timing samples. Use
`benchmarks/references/compare_moe.py` with `--against-generate`,
`--require-cuda-graph --reference-flash-attention --stream --runs 4`,
`--context 1024 --tokens 32 --threads 6 --prefill-rows 1024` and
`--report-reference-divergence`. The respective `--cuda-q8-profile`
values are `compact` for Qwen2.5, `mixed-mma` for Qwen3 and `mixed`
for TinyLlama. The compact profile uses FP16 KV. The reference uses
FP32 KV for all three.

### ARM64 first differences

The ARM64 package is unchanged. Replaying the ten divergent prompts
from the [35-case comparison](#q8-prefill-and-continuations) with the
same reference binary reproduced every reference continuation. At the
first disagreement TezzNative chose the reference runner-up nine times
and the third-ranked token once. This measures how close the alternatives
were in llama.cpp. It does not identify which operation caused the drift.

| Model | Prompt | First differing output | Reference rank of TezzNative token | Natural log probability gap |
| --- | --- | ---: | ---: | ---: |
| Stories15M | Once upon a time a little rabbit found a golden key | 14 | 2 | 0.07269 |
| Stories15M | Lily looked out of the window and saw a little bird | 18 | 2 | 0.05503 |
| Stories15M | It was raining outside, so | 16 | 2 | 0.01733 |
| Stories15M | When the sun rose over the hill, | 15 | 3 | 0.09087 |
| Stories15M | The first thing I learned about | 12 | 2 | 0.01791 |
| Stories42M | The first thing I learned about | 31 | 2 | 0.02846 |
| Qwen2.5 | The capital of Japan is | 8 | 2 | 0.02354 |
| Qwen2.5 | In a small village surrounded by mountains, there lived | 6 | 2 | 0.00685 |
| Qwen2.5 | It was raining outside, so | 13 | 2 | 0.03624 |
| Qwen2.5 | The first thing I learned about | 24 | 2 | 0.00041 |

To inspect a mismatch, pass `--report-reference-divergence --diagnose-divergence`
to `compare_moe.py`. It makes a separate untimed request for the top eight
reference candidates. The replay must reproduce the original reference
IDs. No replay is made on an exact match. Run
`python benchmarks/references/check_cuda_q8.py` to check the recorded
samples and rankings offline.

## Q8 prefill and continuations

December 15, 2026. With the optional CPU rounding profile and the compact
Qwen2.5 CUDA profile, **22 of 26** cases matched all 32 llama.cpp output
IDs on the original suite. TezzNative decoded faster in **19** of those
22. Nine additional ARM64 cases brought the total to **25 of 35** exact
matches and **21** faster matched decodes. The other ten outputs diverged.
These results do not establish consistent superiority across models.

### Time to first token on RTX 3060

Each pair used the [previous package](#q8-runtime-comparison) and the
candidate in alternating order, with four measured rounds after warmup.
Both returned the same 32 IDs as llama.cpp on the 766-token prompts.
The TezzNative clock starts after loading the model. The llama.cpp clock
includes the loopback server request. Neither measures cold startup.

| Model | Previous ms | Current ms | Reduction | llama.cpp ms | Peak generation tensors, previous to current MB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 | 180.1 | 153.8 | 14.6% | 52.6 | 108.8 to 110.2 |
| Qwen3 | 321.2 | 267.0 | 16.9% | 77.4 | 274.7 to 276.1 |

The CUDA forward pass computes one pair of rotary coefficients for up
to eight heads on long FP32 inputs. Generation with both the prompt
and chunk size above 256 tokens can retain up to 160 MiB of released
buffers, up from 32 MiB. This is a reuse limit. The allocator still
charges retained buffers to the request and can reclaim them under
memory pressure. The 95% VRAM cap remains in force.

### Paired decode throughput

| Model and prompt | Previous tok/s | Current tok/s | llama.cpp tok/s |
| --- | ---: | ---: | ---: |
| ARM64 Qwen2.5 Sky | 95.6 | 97.6 | 89.2 |
| ARM64 Stories42M Dragon | 732.4 | 758.0 | 681.6 |
| RTX 3060 TinyLlama Once | 188.7 | 190.2 | 210.0 |
| RTX 3060 TinyLlama Dragon | 188.6 | 189.9 | 210.1 |
| RTX 3060 TinyLlama Japan | 188.9 | 189.9 | 209.4 |
| RTX 3060 Qwen2.5 766 | 277.5 | 274.9 | 274.1 |
| RTX 3060 Qwen3 766 | 188.0 | 187.7 | 132.0 |

Smaller CUDA blocks distribute wide gate/up projections across more
blocks. Wide paired down projections read common activations directly.
The TinyLlama difference from the previous build is under 1% and may be
within run-to-run variation. The long-prompt changes improved first-token
time while the paired Qwen decode rates dipped slightly.

### ARM64 rounding and new prompts

Set `TEZZ_CPU_GENERATION_RMS_F32=1` for the CPU results in this section.
The setting applies inside the generation workspace. It rounds each
square, reciprocal RMS and normalized value to FP32, sums in FP64 and
retries the general path if the denominator falls outside normal FP32
range. Leaving it unset reproduced all 11 original dense continuations
from the previous package. The opt-in profile recovered Rabbit and Lily
on Stories42M. Village diverged at output 6 instead of 18.

The additional prompts used 128 context slots and the same three models
with and without the option. Entries show the number of consecutive
matching IDs before the first difference, default / opt-in, out of 32.

| Prompt | Stories15M | Stories42M | Qwen2.5 |
| --- | ---: | ---: | ---: |
| It was raining outside, so | 15 / 15 | 32 / 32 | 31 / 12 |
| When the sun rose over the hill, | 32 / 14 | 32 / 32 | 11 / 32 |
| The first thing I learned about | 11 / 11 | 30 / 30 | 23 / 23 |

Each profile matched three of nine new cases. The opt-in profile
matched Qwen2.5 on the hill prompt but lost that match on Stories15M.
Only the opt-in runs count toward the expanded total, using one setting
for every ARM64 case.

### Original suite rerun

Separate from the paired tests, these medians cover four runs after
warmup. Rates count 31 intervals after the first token. Follow the
[previous setup](#reproduction-and-limits) with the CPU option above.
The compact profile uses FP16 KV on CUDA and FP32 KV on llama.cpp.
Mixed Qwen2.5 still diverges at output 28 on the long input. The integer
FP32 KV profile diverges on two shorter prompts. The alternate CUDA
profiles are recorded separately and excluded from the totals.

| Device | Model | Prompt | Matching prefix | TezzNative tok/s | llama.cpp tok/s | First token ms, TezzNative / llama.cpp |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| X Elite | Qwen2.5 | France | 32/32 | 98.3 | 87.3 | 30.7 / 53.0 |
| X Elite | Qwen2.5 | Sky | 32/32 | 97.9 | 87.1 | 41.5 / 44.3 |
| X Elite | Qwen2.5 | Japan | 7/32 | 96.2 | 88.7 | 31.0 / 56.0 |
| X Elite | Qwen2.5 | Circle | 32/32 | 96.5 | 88.2 | 43.5 / 80.4 |
| X Elite | Qwen2.5 | Village | 5/32 | 96.7 | 88.7 | 49.1 / 43.6 |
| X Elite | TinyMoE | Rabbit | 32/32 | 699.7 | 641.6 | 14.5 / 29.0 |
| X Elite | TinyMoE | Lily | 32/32 | 703.9 | 634.0 | 13.2 / 15.0 |
| X Elite | Stories15M | Rabbit | 13/32 | 2211.0 | 1190.5 | 4.4 / 10.3 |
| X Elite | Stories15M | Lily | 17/32 | 2207.4 | 1215.8 | 4.8 / 12.1 |
| X Elite | Stories15M | Dragon | 32/32 | 2224.8 | 1201.9 | 3.9 / 16.3 |
| X Elite | Stories42M | Rabbit | 32/32 | 747.5 | 681.6 | 8.9 / 18.3 |
| X Elite | Stories42M | Lily | 32/32 | 756.1 | 685.8 | 10.5 / 11.6 |
| X Elite | Stories42M | Dragon | 32/32 | 741.2 | 656.8 | 7.2 / 16.3 |
| RTX 3060 | TinyMoE | Rabbit | 32/32 | 1080.5 | 450.5 | 35.5 / 28.3 |
| RTX 3060 | TinyMoE | Lily | 32/32 | 1046.0 | 448.9 | 34.1 / 33.1 |
| RTX 3060 | Qwen2.5 | France | 32/32 | 336.3 | 303.4 | 21.7 / 21.5 |
| RTX 3060 | Qwen2.5 | Sky | 32/32 | 335.4 | 302.7 | 25.2 / 14.0 |
| RTX 3060 | Qwen2.5 | 250 | 32/32 | 308.9 | 286.3 | 55.3 / 29.7 |
| RTX 3060 | Qwen2.5 | 766 | 32/32 | 275.4 | 266.5 | 151.2 / 61.9 |
| RTX 3060 | Qwen3 | France | 32/32 | 258.4 | 212.6 | 25.7 / 11.2 |
| RTX 3060 | Qwen3 | Sky | 32/32 | 256.9 | 213.2 | 34.5 / 21.0 |
| RTX 3060 | Qwen3 | 250 | 32/32 | 223.9 | 178.2 | 84.0 / 25.7 |
| RTX 3060 | Qwen3 | 766 | 32/32 | 188.8 | 132.1 | 265.2 / 70.3 |
| RTX 3060 | TinyLlama | Once | 32/32 | 190.1 | 209.1 | 32.0 / 11.4 |
| RTX 3060 | TinyLlama | Dragon | 32/32 | 189.7 | 209.3 | 38.9 / 14.0 |
| RTX 3060 | TinyLlama | Japan | 32/32 | 190.1 | 209.6 | 31.3 / 10.6 |

The [raw runs](../benchmarks/references/results/q8-prefill.json) include
token IDs, settings, model hashes, binary hashes and timing samples.
Run `python benchmarks/references/check_cuda_q8.py` to verify the report
offline and `python benchmarks/references/test_pinned_decode.py` to
test that altered results are rejected.

## Q8 runtime comparison

Windows, December 15, 2026. Across six checkpoints, 20 of 26 cases matched all 32 output IDs. TezzNative decoded faster in 16 of those 20 cases.
A difference at any output excludes that case from speed wins. The
new Stories checkpoints and prompt sets expose additional disagreements.
The results do not establish an overall lead across models.

### What changed

- The CPU loader prepares independent eight-column groups in parallel
  using the requested thread budget. If a scale would lose precision, the
  workers finish before the loader retries with the canonical weights.
  On ARM64, small single-token projections avoid waking the worker pool.
- CUDA quantizes each prompt block once for wide integer Tensor Core
  projections with at least 64 rows and 2,048 outputs. The optional buffer
  uses 36 bytes per 32 activations in the existing generation workspace.
  A full workspace, a tight VRAM budget or an older GPU library can use
  the inline path. The 95% setting is a limit on allocation.
- A CUDA warp copies each contiguous strip of a four-dimensional head
  view. Generic strided views remain supported.

### Paired checks against the previous package

Both versions used identical token IDs for each of these prompts. The
control was the [previous decoder](#extended-q8-verification). Each pair
alternated execution order after a warmup. The CPU wall times include
starting a new process, loading the archive and generating 32 tokens.
GPU times start inside generation after loading the model.

| CPU case | Wall time before / after, ms | Decode before / after, tok/s | llama.cpp tok/s |
| --- | ---: | ---: | ---: |
| Qwen2.5 Sky | 1833.3 / 1748.3 | 94.3 / 95.1 | 89.3 |
| Stories42M Dragon | 212.5 / 196.8 | 566.7 / 687.0 | 667.7 |

| GPU case | First token before / after, ms | llama.cpp loopback, ms | Generation tensors before / after, MB |
| --- | ---: | ---: | ---: |
| Qwen2.5 766 | 195.2 / 177.4 | 53.6 | 108.0 / 108.8 |
| Qwen3 766 | 342.7 / 322.1 | 66.7 | 273.8 / 274.7 |

### Model and prompt results

These independent runs used four measured rounds after a warmup. The
table reports medians. Decode throughput covers the 31 intervals after
the first token. The final column compares TezzNative generation time
to first token with llama.cpp server time to first token over loopback.
The clocks cover different work. Neither measures full cold startup.
Small rate differences can reverse on a repeat run.

| Device | Model | Prompt | Matching prefix | TezzNative tok/s | llama.cpp tok/s | First token ms, TezzNative / llama.cpp |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| X Elite | Qwen2.5 | France | 32/32 | 91.8 | 88.2 | 31.5 / 40.5 |
| X Elite | Qwen2.5 | Sky | 32/32 | 91.7 | 89.3 | 42.0 / 35.3 |
| X Elite | Qwen2.5 | Japan | 7/32 | 92.8 | 88.7 | 31.6 / 42.2 |
| X Elite | Qwen2.5 | Circle | 32/32 | 91.9 | 88.9 | 45.1 / 66.1 |
| X Elite | Qwen2.5 | Village | 17/32 | 92.8 | 88.4 | 50.0 / 47.0 |
| X Elite | TinyMoE | Rabbit | 32/32 | 629.2 | 615.3 | 15.0 / 18.1 |
| X Elite | TinyMoE | Lily | 32/32 | 654.0 | 634.4 | 13.7 / 9.7 |
| X Elite | Stories15M | Rabbit | 13/32 | 1857.3 | 1284.2 | 4.5 / 4.7 |
| X Elite | Stories15M | Lily | 17/32 | 1948.7 | 1310.4 | 4.3 / 10.8 |
| X Elite | Stories15M | Dragon | 32/32 | 1950.4 | 1310.3 | 3.7 / 11.2 |
| X Elite | Stories42M | Rabbit | 16/32 | 685.6 | 684.3 | 9.3 / 18.3 |
| X Elite | Stories42M | Lily | 26/32 | 683.2 | 677.0 | 9.5 / 17.6 |
| X Elite | Stories42M | Dragon | 32/32 | 685.0 | 686.6 | 7.5 / 15.2 |
| RTX 3060 | TinyMoE | Rabbit | 32/32 | 1073.9 | 499.6 | 34.1 / 15.7 |
| RTX 3060 | TinyMoE | Lily | 32/32 | 1053.8 | 501.9 | 32.8 / 14.5 |
| RTX 3060 | Qwen2.5 | France | 32/32 | 335.8 | 304.4 | 24.7 / 19.5 |
| RTX 3060 | Qwen2.5 | Sky | 32/32 | 335.5 | 305.0 | 23.9 / 10.9 |
| RTX 3060 | Qwen2.5 | 250 | 32/32 | 307.9 | 286.8 | 61.1 / 21.2 |
| RTX 3060 | Qwen2.5 | 766 | 32/32 | 277.7 | 276.3 | 181.7 / 52.4 |
| RTX 3060 | Qwen3 | France | 32/32 | 258.3 | 212.8 | 26.8 / 22.6 |
| RTX 3060 | Qwen3 | Sky | 32/32 | 255.9 | 213.8 | 29.8 / 10.0 |
| RTX 3060 | Qwen3 | 250 | 32/32 | 223.9 | 179.4 | 91.5 / 32.8 |
| RTX 3060 | Qwen3 | 766 | 32/32 | 188.4 | 132.1 | 319.1 / 68.7 |
| RTX 3060 | TinyLlama | Once | 32/32 | 189.3 | 209.9 | 36.0 / 11.0 |
| RTX 3060 | TinyLlama | Dragon | 32/32 | 188.7 | 209.5 | 38.7 / 9.9 |
| RTX 3060 | TinyLlama | Japan | 32/32 | 188.2 | 209.9 | 33.4 / 13.3 |

### Reproduction and limits

Use llama.cpp revision `4c0ad42`, greedy generation, six CPU threads,
32 output tokens and a 1,024-token context except for Stories15M and
Stories42M, which both use 128 slots. The new Stories checkpoints were
quantized to Q8_0 using the reference quantizer and imported with
`import_decoder.exe --import-llama-preserve-q8`. For all dense ARM64
trials use `--weight-int8 1` and set `TEZZ_CPU_Q8_DOT=1`. The Stories
rows reuse the TinyMoE Rabbit and Lily prompts and the TinyLlama Dragon
prompt. Each model uses the same settings on all its prompts.

For CUDA, use the [precision settings below](#extended-q8-verification)
and require graph replay. The compact profile uses half-scale activations
and FP16 KV while the reference uses FP32 KV. Original mixed Qwen2.5
still differs at output 28 on the 766-token input. Full integer FP32 KV
also diverges on two shorter inputs. The CPU Japan and Village continuations
still diverge. A floating activation run matched both but changed Circle.
TinyLlama decode and long GPU prompt latency remain open.

For the two new Stories checkpoints, verify these source GGUF SHA-256
hashes before quantizing with `llama-quantize INPUT.gguf OUTPUT.gguf Q8_0 4`.

| Input | SHA-256 |
| --- | --- |
| Stories15M | `61b50d457809a5194818fd22e6724b456cd7bb9a6264c52c8110684c53f3704a` |
| Stories42M v3 | `8fefb9ff39ec7549e66dd2e2122a2830e7a5744123f4232d1d5136fbf7c8707e` |

The [raw measurements](../benchmarks/references/results/q8-runtime.json)
include model hashes, prompts, generated token IDs, control runs, cache
counters and runtime hashes. To audit the measurements offline run
`python benchmarks/references/check_cuda_q8.py`.

## Extended Q8 verification

Windows, December 15, 2026. 18 of 20 cases matched all 32 generated token IDs. TezzNative decoded faster in 15 of those 18 cases.
The table uses one configuration for all prompts of each model and device.
The first 17 are regression cases used in development. The last three are
additional ARM64 prompts measured after the kernel changes. Japan and
Village diverged at outputs 8 and 18. We exclude both from speed wins.
These results do not establish a general speed or accuracy lead.

- On Snapdragon X Elite, the Sky prompt reached 90.83 tokens/s
  versus 83.32 for llama.cpp. The new NEON dot-product path processes
  eight output columns together and retains FP64 accumulation. It uses
  canonical weights if the CPU lacks dot products or a conversion would lose precision.
- The compact Qwen2.5 profile matched output 28 and the entire continuation
  on the 766-token input. Its median first token took 193.4 ms,
  compared with 235.7 ms for the previous mixed build and
  37.6 ms for llama.cpp. With FP32 KV in both engines, integer
  prefill and decode also matched this input but diverged on two others.
  Compact KV occupied 9,793,536 bytes instead of 19,587,072 on this prompt.
  Peak generation tensor storage rose from 84.9 MB to 108.0 MB as the chunk size grew.
- Qwen3 used integer prefill and mixed decoding. First-token latency on the
  long prompt went from 419.0 to 336.8 ms. The longer
  prompt fits in one chunk when the row limit is 1,024. This trades higher
  temporary memory for fewer passes through the model.
- TinyLlama-1.1B adds three prompts from a fourth checkpoint. See the rates
  below. llama.cpp decoded faster on all three.

| Device | Model | Prompt | TezzNative tok/s | llama.cpp tok/s | Matching prefix | First token ms, TezzNative / llama.cpp |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| X Elite | Qwen2.5 | France | 91.7 | 80.8 | 32/32 | 33.8 / 54.1 |
| X Elite | Qwen2.5 | Sky | 90.8 | 83.3 | 32/32 | 46.2 / 30.7 |
| X Elite | TinyMoE | Rabbit | 644.8 | 604.9 | 32/32 | 15.0 / 24.3 |
| X Elite | TinyMoE | Lily | 651.7 | 610.1 | 32/32 | 13.9 / 15.2 |
| RTX 3060 | TinyMoE | Rabbit | 1006.0 | 449.8 | 32/32 | 35.5 / 34.4 |
| RTX 3060 | TinyMoE | Lily | 982.6 | 459.5 | 32/32 | 33.7 / 15.6 |
| RTX 3060 | Qwen2.5 | France | 334.2 | 300.6 | 32/32 | 25.8 / 17.9 |
| RTX 3060 | Qwen2.5 | Sky | 329.4 | 304.6 | 32/32 | 27.4 / 27.1 |
| RTX 3060 | Qwen2.5 | 250 | 310.2 | 284.6 | 32/32 | 59.2 / 36.1 |
| RTX 3060 | Qwen2.5 | 766 | 279.7 | 274.2 | 32/32 | 193.4 / 37.6 |
| RTX 3060 | Qwen3 | France | 260.3 | 216.9 | 32/32 | 27.8 / 18.0 |
| RTX 3060 | Qwen3 | Sky | 259.7 | 215.8 | 32/32 | 32.6 / 21.2 |
| RTX 3060 | Qwen3 | 250 | 226.0 | 182.9 | 32/32 | 97.8 / 27.1 |
| RTX 3060 | Qwen3 | 766 | 189.6 | 135.5 | 32/32 | 336.8 / 68.7 |
| RTX 3060 | TinyLlama | Once | 185.7 | 208.2 | 32/32 | 34.6 / 29.4 |
| RTX 3060 | TinyLlama | Dragon | 186.2 | 209.2 | 32/32 | 39.8 / 10.1 |
| RTX 3060 | TinyLlama | Japan | 188.2 | 210.6 | 32/32 | 37.5 / 23.8 |
| X Elite | Qwen2.5 | Japan | 91.1 | 84.1 | 7/32 | 35.5 / 45.3 |
| X Elite | Qwen2.5 | Circle | 92.6 | 85.4 | 32/32 | 50.5 / 67.8 |
| X Elite | Qwen2.5 | Village | 92.5 | 84.4 | 17/32 | 56.8 / 44.1 |

### Additional ARM64 checks

The Japan, Circle and Village prompts use the same INT8 settings as France
and Sky. With both `TEZZ_CPU_Q8_DOT=0` and `--weight-int8 0`, floating-point
activations matched Japan and Village but differed on Circle at token 20.
The three floating-point trials measured about 29 to 30 tokens/s. Both versions
are recorded. The table counts only the INT8 runs, with the same configuration
across all five prompts.

### Qwen2.5 precision comparison on RTX 3060

The original mixed configuration still diverges on the long prompt.
All three trials use the same source weights, prompt IDs and llama.cpp
continuations. Each cell shows the number of matching IDs before the first
difference, out of 32. The reference keeps FP32 keys and values throughout.

| TezzNative profile | KV | France | Sky | 250 | 766 | 766 first token ms | 766 tokens/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mixed | f32 | 32 | 32 | 32 | 27 | 221.7 | 287.4 |
| integer | f32 | 13 | 32 | 10 | 32 | 190.7 | 280.7 |
| compact | f16 | 32 | 32 | 32 | 32 | 193.4 | 279.7 |

### How to reproduce

Compare Qwen2.5-0.5B-Instruct, Qwen3-0.6B, TinyMoE-100M and TinyLlama-1.1B
Q8_0 with llama.cpp `4c0ad42`. Use the [precision settings](BENCHMARKS.md#q8-integer-prefill-on-cuda)
with `benchmarks/references/compare_moe.py`. The compact GPU profile uses
`--kv-fp16` and half activation scales. The integer profile uses FP32 scales
and FP32 KV. TinyLlama uses mixed decoding and TinyMoE uses the resident
expert cache. All dense Qwen runs set `--prefill-rows 1024`.
The pinned GPU checks separately repeat the two short Qwen2.5 prompts
with the original mixed profile. On ARM64, use `--weight-int8 1` for dense
Qwen and set `TEZZ_CPU_Q8_DOT=1` for direct Q8 weights.

The table reports medians of four alternating runs after warmup, greedy
generation, 1,024 context slots, six CPU threads, CUDA Graph replay for all
31 decode steps on GPU and Flash Attention in the GPU reference. Decode rates
exclude the first token and include TezzNative graph setup. TezzNative times
generation internally. The llama.cpp first token includes local HTTP streaming.
Neither timer includes model load. The repeated word ` blue` before the France
question creates the two long prompts. Natural text and longer outputs still
need independent testing.

[Windows ARM64 CPU](https://tezznative.org/download/language-stability/decoder-20261215/tezznative-q8-win-arm64.zip)
and [Windows x64 CUDA](https://tezznative.org/download/language-stability/decoder-20261215/tezznative-q8-win-x64.zip)
are standalone decoders. Supply the models and dependencies described in
each archive. Check the [manifest](https://tezznative.org/download/language-stability/decoder-20261215/release.json)
and [raw results](../benchmarks/references/results/q8-extended.json).
Run `python benchmarks/references/check_cuda_q8.py` to recompute rates,
verify token prefixes and check profiles against the recorded binaries.

## Mixed Q8 verification

Windows, December 14, 2026. 13 of 14 cases matched all 32 generated token IDs. TezzNative decoded faster in 12 of those 13 cases.
The two previous Qwen2.5 differences on the RTX 3060 (France and the
250-token prompt) both cleared. Extending the prompt to 766 tokens exposed
another difference at output token 28. We exclude that case from speed wins.
On the GPU the first token still arrives later in most cases.

| Device | Model | Prompt | TezzNative tok/s | llama.cpp tok/s | Matching prefix | First token ms, TezzNative / llama.cpp |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| X Elite | Qwen2.5 | France | 87.1 | 85.1 | 32/32 | 45.4 / 53.5 |
| X Elite | Qwen2.5 | Sky | 85.2 | 85.7 | 32/32 | 58.7 / 45.2 |
| X Elite | TinyMoE | Rabbit | 660.6 | 614.0 | 32/32 | 14.9 / 17.6 |
| X Elite | TinyMoE | Lily | 633.4 | 623.5 | 32/32 | 14.3 / 14.7 |
| RTX 3060 | TinyMoE | Rabbit | 1075.8 | 478.8 | 32/32 | 33.8 / 34.6 |
| RTX 3060 | TinyMoE | Lily | 1046.1 | 478.1 | 32/32 | 33.4 / 23.9 |
| RTX 3060 | Qwen2.5 | France | 349.8 | 314.9 | 32/32 | 18.6 / 14.6 |
| RTX 3060 | Qwen2.5 | Sky | 350.2 | 314.5 | 32/32 | 21.5 / 21.1 |
| RTX 3060 | Qwen2.5 | 250 | 320.5 | 298.3 | 32/32 | 63.8 / 20.2 |
| RTX 3060 | Qwen2.5 | 766 | 291.4 | 283.9 | 27/32 | 235.7 / 42.6 |
| RTX 3060 | Qwen3 | France | 264.3 | 222.0 | 32/32 | 24.0 / 18.2 |
| RTX 3060 | Qwen3 | Sky | 265.1 | 223.1 | 32/32 | 28.4 / 18.7 |
| RTX 3060 | Qwen3 | 250 | 229.4 | 187.1 | 32/32 | 115.9 / 27.1 |
| RTX 3060 | Qwen3 | 766 | 192.5 | 138.9 | 32/32 | 419.0 / 74.3 |

Each row uses four alternating runs, greedy decoding, six CPU threads,
1,024 context slots and the same source Q8_0 checkpoint as llama.cpp
`4c0ad42`. The models are TinyMoE-100M, Qwen2.5-0.5B-Instruct and Qwen3-0.6B.
The longer prompts repeat the word ` blue` before the France question.
For the two short CUDA Qwen2.5 prompts the table uses the dense sweep.
The separate pinned run repeats those prompts and also checks the tokenizer,
archive, malformed files, context bounds and memory fallback.

The decode rates use 31 tokens after the first output. TezzNative includes
graph setup after the first token. The baseline uses the server's predicted
time. First-token measurements start inside the TezzNative generator and
include loopback HTTP for llama.cpp. Neither number measures cold model load.
This is a narrow greedy comparison. Other prompts, devices and longer output
sequences can diverge with reduced precision.

- ARM64 uses the existing INT8 weight conversion for dense Qwen2.5. A new
  strided attention path avoids copying partially filled cache rows. Packed
  TinyMoE uses `TEZZ_CPU_Q8_DOT=1` to quantize activations once per row on
  ARM dot-product hardware with an uncapped host tensor budget. Leave the
  flag unset for the original precision.
- On CUDA the decoder initializes FP32 cache pages on the device and can
  process dense prompts in chunks of 256 rows. Specify `--prefill-rows 128`
  to reduce temporary storage. Fast attention splits longer score calculations
  into strips. The mixed profile quantizes short prompt activations and
  feed-forward projections while retaining floating-point inputs to the
  decode attention projections and output head.
- The CUDA graph can route two experts per layer on device when the packed
  bank fits without eviction. It supports up to 16 experts with widths and
  hidden sizes divisible by 64. The test bank occupies 75,202,560 bytes.
  A smaller cache uses eager execution with the selected admission policy.
  With a 1,880,064-byte cache, automatic and eager execution matched eight
  IDs despite evictions. Explicit `--cuda-graph 1` stopped with status -5
  after emitting the prefill token because replay could not start. The VRAM
  percentage is an upper bound. The decoder leaves unused memory free.

Download the standalone decoder for
[Windows ARM64](https://tezznative.org/download/language-stability/mixed-q8-20261214/tezznative-q8-win-arm64.zip)
or [Windows x64 CUDA](https://tezznative.org/download/language-stability/mixed-q8-20261214/tezznative-q8-win-x64.zip)
and check the [SHA-256 manifest](https://tezznative.org/download/language-stability/mixed-q8-20261214/release.json).
The ZIP files include commands and exclude model weights. Source builds need
the matching TEZZC runtime and CUDA library. For the [pinned commands](#reproduce-the-pinned-runs),
add `--cpu-q8-dot --require-parity` on ARM64 or `--cuda-mixed --require-parity`
on CUDA. For the dense CUDA sweep set `TEZZ_CUDA_Q8_MIXED=1`,
`TEZZ_CUDA_Q8_FP16=1`, `TEZZ_CUDA_FAST_ATTENTION=1`, `TEZZ_CUDA_Q8_INT8=0`
and `NVIDIA_TF32_OVERRIDE=0`. Set `TEZZ_CUDA_Q8_MIXED=0` for TinyMoE.

[Recorded IDs, samples and binary hashes](../benchmarks/references/results/q8-mixed.json)
can be checked offline with `python benchmarks/references/check_cuda_q8.py`.
The checks below describe earlier builds.

## ARM64 and CUDA decoder update

On 14 December 2026 we compared the new Windows decoders to the previous
TezzNative packages and llama.cpp `4c0ad42`. Ten of twelve cases matched
llama.cpp on every generated ID. TezzNative decoded faster in five of those
ten. Both TezzNative versions produced identical sequences in all twelve.

Download the [Snapdragon ARM64 CPU decoder](https://tezznative.org/download/language-stability/decode6-20261214/tezznative-q8-win-arm64.zip)
or the [RTX 3060 Windows x64 decoder](https://tezznative.org/download/language-stability/decode6-20261214/tezznative-q8-win-x64.zip).
Check the [SHA-256 manifest](https://tezznative.org/download/language-stability/decode6-20261214/release.json).
These are standalone importers and generators. Each ZIP has a README with
the exact flags. Supply the model separately.

| Device and model | Prompt | Previous tok/s | Current tok/s | llama.cpp tok/s | Matching prefix | First token ms, previous / current / llama.cpp |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| X Elite Qwen2.5 | France | 75.2 | 86.3 | 84.4 | 32/32 | 47.5 / 39.5 / 51.6 |
| X Elite Qwen2.5 | Sky | 73.3 | 85.2 | 85.9 | 32/32 | 69.3 / 54.2 / 37.0 |
| X Elite TinyMoE | Rabbit | 109.9 | 202.9 | 611.6 | 32/32 | 55.8 / 26.5 / 16.3 |
| X Elite TinyMoE | Lily | 110.1 | 197.4 | 624.5 | 32/32 | 53.1 / 25.8 / 10.1 |
| RTX 3060 Qwen2.5 | France | 350.5 | 350.6 | 312.6 | 13/32 | 31.1 / 25.5 / 22.9 |
| RTX 3060 Qwen2.5 | Sky | 348.3 | 348.7 | 314.9 | 32/32 | 32.7 / 24.6 / 17.5 |
| RTX 3060 Qwen2.5 | 250 tokens | 296.4 | 297.7 | 294.9 | 10/32 | 106.2 / 106.2 / 21.6 |
| RTX 3060 Qwen3 | France | 263.8 | 264.3 | 223.2 | 32/32 | 39.6 / 38.6 / 11.8 |
| RTX 3060 Qwen3 | Sky | 264.2 | 264.1 | 223.3 | 32/32 | 41.2 / 35.9 / 12.6 |
| RTX 3060 Qwen3 | 250 tokens | 215.1 | 215.1 | 188.2 | 32/32 | 171.6 / 185.1 / 29.1 |
| RTX 3060 TinyMoE | Rabbit | 196.8 | 223.6 | 448.0 | 32/32 | 35.3 / 34.9 / 26.4 |
| RTX 3060 TinyMoE | Lily | 207.3 | 213.7 | 435.0 | 32/32 | 32.9 / 32.4 / 25.0 |

The [raw paired trials and separate pinned checks](../benchmarks/references/results/q8-decoder-update.json)
use six CPU threads, 1,024 context slots, greedy generation, one warmup and
four timed rounds per prompt (three for CUDA Qwen). The harness alternated
run order. The previous packages are the Phase 5 ARM64 decoder and the
earlier RTX 3060 package below. Rates are medians for the 31 tokens after
the first. Timings exclude loading. TezzNative measures the first token
inside the generator. The llama.cpp first-token time includes HTTP loopback.
Small differences vary between runs. The separate ARM64 check measured
82.2 tok/s on Sky and 85.2 on France. The 250-token Qwen3 prompt was slower
to start in this comparison. Long prompt processing and TinyMoE remain open.

The [runtime change](https://github.com/TezzCorp-Pvt-Ltd/TEZZC/commit/600a2f4b21fd7c237038e80d7fe8a2a1989eaf12)
uses NEON for contiguous 32-value activation blocks, keeps double scaling
and rounds ties away from zero. Smaller Q8 and INT8 projections can use the
existing CPU thread budget. The opt-in CUDA Q8 prefill path reuses a warp's
weights over up to eight prompt rows for eligible 5?16 row projections.
This changes FP32 reduction order, so other prompts can change token choices.
The single-token expert path reuses its private output and scales CUDA rows
in place. The CUDA expert cache cap was 270 MiB. The VRAM limit was 95%.
Run `python benchmarks/references/check_cuda_q8.py` to verify the stored
IDs, matching prefixes and medians without hardware or model downloads.

## RTX 3060 Q8 decoder update

On 14 December 2026 the [updated CUDA runtime](https://github.com/TezzCorp-Pvt-Ltd/TEZZC/commit/f08848d49bdc6598340d457dfbf068c6692bc904)
decoded the Qwen2.5 Sky continuation at **346.7 tokens/s** versus **322.2**
for llama.cpp, with all 128 IDs equal. The previous TezzNative runtime
reached 290.8 tokens/s. The first token still took 33.9 ms versus 16.4 ms.
The clocks below exclude model loading and differ in how they include
transport. These results establish a decode advantage for specific prompts.
Applications with short answers or long prompts may still finish sooner on llama.cpp.

| Model and prompt | Output tokens | Previous Tezz | Updated Tezz | llama.cpp | Matching prefix |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-0.5B, Sky | 128 | 290.8 | 346.7 | 322.2 | 128 |
| Qwen2.5-0.5B, France | 128 | 291.3 | 348.1 | 323.4 | 13 |
| Qwen2.5-0.5B, Sky | 32 | 290.4 | 344.6 | 303.6 | 32 |
| Qwen2.5-0.5B, France | 32 | 285.9 | 349.6 | 315.8 | 13 |
| Qwen2.5-0.5B, 250-token input | 32 | 251.9 | 297.5 | 300.1 | 10 |
| Qwen3-0.6B, Sky | 32 | 229.6 | 264.7 | 222.8 | 32 |
| Qwen3-0.6B, France | 32 | 231.0 | 265.3 | 224.7 | 32 |
| Qwen3-0.6B, 250-token input | 32 | 190.3 | 214.4 | 188.4 | 32 |

Each speed is the median decode rate in tokens/s. We used an RTX 3060
12 GB on Windows x64, six host threads, the same Q8_0 source weights,
prompt IDs, greedy decoding, FP32 KV, 1,024 context slots and llama.cpp
`4c0ad42` with Flash Attention enabled. The harness reversed execution order
on alternate rounds. It checked every output ID against the previous
TezzNative build. All eight runs preserved those sequences. Only rows with
a full matching prefix establish a speed win on identical llama.cpp output.
The 250-token prompt repeats ` blue` 245 times before ` The capital of France is`
to exercise the transition from shared to global score storage.

- [128-token trials](../benchmarks/references/results/cuda-q8-128.json) use five
  timed rounds per prompt after one warmup. [32-token trials](../benchmarks/references/results/cuda-q8-paired.json)
  use three. Both compare the updated runtime with the earlier pinned CUDA DLL.
- [Six-round verification](../benchmarks/references/results/cuda-q8-pinned.json)
  repeated the two short Qwen2.5 checks and both TinyMoE cases. Qwen2.5
  reached 348.1 and 349.2 tokens/s. TinyMoE still trails llama.cpp at
  197.9 to 200.2 versus 445.0 to 447.3 tokens/s. Both TinyMoE sequences matched.
- The [alternate integer profile](../benchmarks/references/results/cuda-q8-integer.json)
  matched France at 274.3 versus 313.3 tokens/s. Its Sky sequence still
  diverged at token 20. We used the same fast attention profile across the
  main table.
- Graph capture groups compatible Q8 query, key and value projections in
  one launch and gate and up projections in another. The same lane groups
  reduce each column. Long projections issue multiple loads before using
  them. RMSNorm retains FP64 accumulation. Matching layers share rotary
  coefficients computed once per token, using up to 2 KiB of extra graph
  workspace. The fast attention path uses 2 KiB of shared score storage
  per head for up to 256 tokens. Longer inputs use the existing global buffer.
- Run `python benchmarks/references/check_cuda_q8.py` to verify the records.
  The earlier [Phase 5 results](#pinned-decoder-checks) below remain available
  for comparison. The [CUDA regression](https://github.com/TezzCorp-Pvt-Ltd/TEZZC/blob/f08848d49bdc6598340d457dfbf068c6692bc904/tests/decoder_q8.cu)
  checks individual projection and normalization outputs bit for bit.

### Run the CUDA decoder

The [Windows x64 CUDA package](https://tezznative.org/download/language-stability/cuda-q8-20261214/tezznative-q8-win-x64.zip)
contains the importer, generator and TezzNative runtime DLLs. We tested it on
an RTX 3060 with CUDA 13.5 and the x64 Visual C++ runtime. The NVIDIA driver
and CUDA libraries are external. Make sure `cublas64_13.dll` and
`cublasLt64_13.dll` are on PATH. Extract the package to its own directory,
open PowerShell there and supply your Q8_0 GGUF as `qwen.gguf`.
Set these variables in the current PowerShell session before running either
the generator or the benchmark. The faster attention calculation is opt-in.
It can change token choices. The 95% VRAM setting is a limit.

```powershell
$env:TEZZ_CUDA_FAST_ATTENTION = "1"
$env:TEZZ_CUDA_Q8_INT8 = "0"
$env:TEZZ_CUDA_Q8_FP16 = "1"
$env:NVIDIA_TF32_OVERRIDE = "0"
.\import_decoder.exe --import-qwen2-preserve-q8 qwen.gguf qwen.tnmodel
.\generate.exe qwen.tnmodel cuda 128 "The main reason the sky looks blue is" --context 1024 --cpu-threads 6 --cuda-vram-percent 95 --stats 1 --ids 1
```

Use `--import-qwen3-preserve-q8` for Qwen3. To repeat the paired test,
keep the previous generator and DLLs in a separate directory. Run this
command from the repository root with the indicated paths adjusted.

```powershell
python benchmarks/references/compare_moe.py --generate new/generate.exe --against-generate old/generate.exe --require-cuda-graph --llama-server reference/llama-server.exe --model qwen.gguf --archive qwen.tnmodel --device cuda --reference-flash-attention --threads 6 --context 1024 --tokens 128 --runs 5 --stream --report-reference-divergence --prompt "The capital of France is" --prompt "The main reason the sky looks blue is"
```

## Pinned decoder checks

On 14 December 2026 the ARM64 CPU matched all four 32-token llama.cpp
sequences. The RTX 3060 matched both TinyMoE sequences and one Qwen sequence
in each CUDA configuration. Changing the Qwen arithmetic changed **which**
sequence matched. Neither CUDA configuration led llama.cpp on decode speed.

| Windows device and model | Prompt | Matching prefix / 32 | First token, ms (Tezz / llama) | Decode, tokens/s (Tezz / llama) | Peak process memory, MiB (Tezz / llama) |
| --- | --- | ---: | ---: | ---: | ---: |
| Snapdragon X Elite, Qwen2.5 | France | 32 | 47.7 / 48.8 | 72.2 / 86.9 | 888 / 614 |
| Snapdragon X Elite, Qwen2.5 | Sky | 32 | 71.6 / 36.2 | 70.6 / 87.1 | 888 / 614 |
| Snapdragon X Elite, TinyMoE | Rabbit | 32 | 55.5 / 11.4 | 125.1 / 575.9 | 128 / 128 |
| Snapdragon X Elite, TinyMoE | Bird | 32 | 48.7 / 9.2 | 129.7 / 608.1 | 128 / 128 |
| RTX 3060, Qwen2.5 fast attention | France | 13 | 31.7 / 11.1 | 290.8 / 310.2 | 969 / 979 |
| RTX 3060, Qwen2.5 fast attention | Sky | 32 | 33.4 / 8.6 | 290.3 / 315.3 | 969 / 979 |
| RTX 3060, Qwen2.5 integer products | France | 32 | 31.3 / 14.5 | 259.1 / 312.8 | 969 / 979 |
| RTX 3060, Qwen2.5 integer products | Sky | 19 | 33.4 / 16.1 | 256.7 / 313.7 | 969 / 979 |
| RTX 3060, TinyMoE | Rabbit | 32 | 34.9 / 23.0 | 194.3 / 474.4 | 372 / 622 |
| RTX 3060, TinyMoE | Bird | 32 | 34.0 / 23.0 | 188.0 / 457.6 | 372 / 622 |

Read the [ARM64 CPU](../benchmarks/references/results/pinned-gguf-arm64.json),
[RTX 3060](../benchmarks/references/results/pinned-gguf-x64.json) and
[alternate CUDA](../benchmarks/references/results/pinned-gguf-integer.json)
records for individual samples, IDs and runtime hashes. The alternate run
repeated TinyMoE with unchanged settings. The table shows its first run only.

### What the numbers measure

- Both engines used the same Q8_0 source files, prompt IDs, six CPU threads,
  1,024-token context, FP32 KV storage, greedy sampling and 32 output tokens.
  We alternated order after one warmup and report medians of four runs.
  The previous harness sent the context limit to llama.cpp alone.
- TezzNative measures the first token inside generation after loading the
  model and encoding the prompt. The llama.cpp time starts at a local HTTP
  request to a loaded server and ends at the first streamed token ID. These
  clocks differ by transport and scheduling. Neither includes model startup.
  Decode rate divides 31 subsequent tokens by TezzNative's remaining
  generation time or llama.cpp's reported prediction time.
- Memory is the median generator process peak working set and the server
  process peak across both prompts for each model. These include different
  runtime costs. Neither measures dedicated VRAM. The CUDA run used a
  separate CUDA-enabled runtime on the Intel i5-12400F host. A 95% device
  budget is a ceiling. The Windows SDK alone does not supply this CUDA build.
- Every dense CUDA sample replayed the decoder graph 31 times. The FP32 KV
  caches used exactly one row per prompt token and subsequent decode step.
  TinyMoE reused experts without CPU fallback and kept peak expert storage
  below 69 MiB of its 270 MiB allowance.
- The reference itself differs across devices on France. At token 14
  llama.cpp on ARM64 chose ID 304 and on CUDA chose 3283. TezzNative fast
  attention matched the ARM64 sequence. Enabling integer Q8 products with
  default attention matched CUDA on France but chose 1741 instead of 429
  at token 20 on Sky. The runner checks each complete sequence independently.
  Agreement on these prompts does not establish general model accuracy.

### Reproduce the pinned runs

The [input and binary pins](../benchmarks/references/gguf-pins.json) identify
the Qwen2.5-0.5B-Instruct and TinyMoE-100M files, Qwen archive, metadata,
prompts and IDs. Both Windows llama.cpp binaries use `4c0ad42`. ARM64
reports build 187 and x64 reports build 1. The default
expected sequences are shared. `expected_cuda` records the one distinct CUDA
reference and `tezz_integer` preserves the alternate Sky result from this run.
Use Python 3.11 or newer. Verify the saved reports offline with the first
command. For a fresh run, supply the pinned files and put the matching
runtime DLLs beside the generated executables.

```powershell
python benchmarks/references/verify_pinned_decode.py --check-records
tezzc buildexe benchmarks/references/train_stories260k.tn import_decoder.exe --verify
.\import_decoder.exe --import-qwen2-preserve-q8 qwen.gguf qwen.tnmodel
tezzc buildexe TEZZ/examples/generate.tn generate.exe --verify
.\generate.exe --inspect-gguf qwen2 qwen.gguf
.\generate.exe qwen.tnmodel cpu 4 "The capital of France is" --context 9 --stats 1 --ids 1
python benchmarks/references/verify_pinned_decode.py --generate generate.exe --llama-server llama-server.exe --qwen2 qwen.gguf --archive qwen.tnmodel --tinymoe tinymoe.gguf --device cpu --output arm64.json
```

The CPU profile requires an ARM64 system without CUDA. On the x64 CUDA host
use `--device cuda --output x64.json`. Add `--cuda-integer` and choose a
different output file for the alternate run. The runner rejects unexpected
binaries, metadata, output changes, truncated responses, partial graph
replay and budget violations. It also exercises the explicit failure and
automatic CPU paths before measuring speed.

The offline check compares each record to its own pinned sequences, runtime
hashes, metadata and tokenizer outputs. It checks individual cache and
fallback probes and recomputes medians from the samples. A successful
reproduction can include a known token difference. Add `--require-parity`
to either command to require exact agreement with llama.cpp. The following
strict check exits 1 on the published CUDA results after reporting both
differences. The regression tests also exercise deliberately altered records.

```powershell
python benchmarks/references/verify_pinned_decode.py --check-records --require-parity
python benchmarks/references/test_pinned_decode.py
```

### Context and failure handling

`generate --inspect-gguf llama|qwen2|qwen3 FILE` reads decoder metadata.
A successful inspection says nothing about the tensor payload. A rejected
header exits 2. The automated [small header fixture](../TEZZ/tests/regression/sdk_ai/nn_gguf_metadata.tn)
needs no model files. Its 20 cases cover omitted and explicit KV head
counts, zero dimensions, incorrect field types, impossible expert counts,
duplicate and conflicting keys, invalid flags and token IDs, and truncation.
Both real model prefixes also pass inspection before seven malformed variants
per model are rejected.

Omit `--context` to retain the model limit. Specify it once to cap prompt
plus requested output. A value above the model or draft limit exits 3.
With five input IDs and four requested IDs, a nine-token context succeeded
using 196,608 KV bytes on CPU and CUDA. CUDA replayed all three decode
steps without recovery. Eight returned status -2 before allocating the KV
cache or emitting any IDs. A one-byte
host budget and an explicit one-byte CUDA budget returned -3 without output.
Both generation errors exit 4.

With `--stats 1`, `fallback` is 0 for the requested path, 1 for unavailable
CUDA, 2 for model placement fallback and 3 for a generation budget retry.
The ARM64 host exercised 1 and the RTX 3060 exercised 3. Both automatic
runs emitted the same four CPU IDs. The test did not force placement failure.
A budget retry runs only before the first token and only on eligible dense
automatic runs. Explicit CUDA never silently changes to CPU.

## Shared weights and routed experts

The trained TinyMoE-100M checkpoint has ten decoder blocks, eight experts per
block, and a top-two router. Tests use the same checkpoint, two TinyStories
prompts of 12 and 13 input tokens, a 1,024-token context, four CPU threads,
greedy decoding, and 32 output tokens per prompt. Each packed-versus-expanded
trial discards one warmup pair and records five timed pairs. Both TezzNative
profiles generated the same 64 token IDs on each listed machine. [Checkpoint revision](https://huggingface.co/FlameF0X/TinyMoE-100m-2x8-retrained/tree/0c1d097c964b949bc0092fa8e99c88c325421167)

| Device and expert cache cap | Expanded Q8 decode, tokens/s | Resident Q8 decode, tokens/s | Expanded → resident peak process RAM |
| --- | ---: | ---: | ---: |
| Snapdragon X Elite, ARM64 WSL CPU | 55–56 | 130 | 410 → 119 MiB |
| Intel Core i5-12400F, Windows x64 CPU | 64 | 151–154 | 409 → 118 MiB |
| GTX 1650 4 GiB, 33.75 MiB cap, reuse policy | 34–37 | 88–90 | 556–557 → 356 MiB |
| RTX 3060, 33.75 MiB cap, reuse policy | 82–83 | 149–157 | 570 → 372 MiB |
| RTX 3060, 270 MiB cap, reuse policy | 177–179 | 194–210 | 570 → 371 MiB |

On the RTX 3060 under the 33.75 MiB cap, resident Q8 brought first-token latency
from 77–82 ms to 41–42 ms. With the larger cap, peak expert residency was
67–68 MiB for resident Q8 and 253–257 MiB for expanded Q8. These residency
counters cover cached expert matrices. They exclude shared decoder weights,
the KV cache, CUDA driver allocations, and display memory.

The GTX 1650 produced the same 64 output IDs as the ARM64 CPU and RTX 3060.
First-token latency fell from 122–128 ms to 56–58 ms on that 4 GiB card.
Its paired runs compare both TezzNative layouts. The llama.cpp comparison
ran on ARM64, Intel, and the RTX 3060.

On ARM64 CPU, a separate 367-token prompt matched all 24 output IDs between
the two TezzNative profiles and llama.cpp. Resident Q8 brought first-token
latency from 2.47 to 1.65 seconds and decode from 45 to 72 tokens/s over three
measured pairs.

The 33.75 MiB cap fits ten expanded experts. Under that cap, admitting all
misses with LRU uploaded 2,305–2,319 MiB across prefill and decode. Reuse-based
admission uploaded 162–196 MiB and increased decode from 40 to 72–82 tokens/s
with the same token IDs. First-token latency increased from 52–62 ms to
81–93 ms in that expanded-weight comparison. The policy stays opt-in.
Resident Q8 with the reuse policy further reduced uploads to 88–107 MiB.
[Cache implementation](../TEZZ/lib/nn/moe.tn) · [Benchmark data](../benchmarks/references/results/local-ai-verification.json)

The FP32 checkpoint produced 64 out of 64 matching greedy token IDs against
llama.cpp on ARM64 WSL. The Q8 checkpoint's reference conversations diverged
on some prompts. Full reference and target token IDs are in the benchmark
record. llama.cpp reached 586–679 tokens/s in the paired ARM64 resident-Q8
tests and 1,098–1,114 on the RTX 3060 with all reference weights on GPU.
The RTX reference used full residency, so those figures are an engine
baseline. The equal-cache-budget comparison is between TezzNative profiles.
[llama.cpp expert-cache controls](https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md)

## Shared base and trained adapters

The stories260K adapter experiment trains rank four across 35 projections
for 16 updates, with a batch of four and a learning rate of 0.001. It uses
64 training rows and 64 separate validation rows from TinyStories. Each
validation pass covers 4,096 target tokens. The 70 trainable tensors occupy
92,480 bytes. The exported model merges the adapters into the inference
graph, and a fresh process reloads it and independently scores the same split.
[Pinned dataset](https://huggingface.co/datasets/roneneldan/TinyStories/tree/f54c09fd23315a6f9c86f9dc80f725de7d8f9c64) · [Reference trainer](../benchmarks/references/train_stories260k.tn)

| Profile | Initial held-out cross-entropy | Reloaded held-out cross-entropy |
| --- | ---: | ---: |
| Frozen FP32 base | 1.066193 | 1.066193 |
| FP32 base plus LoRA | 1.066193 | 1.062239 |
| NF4 base plus QLoRA | 1.226840 | 1.193490 |

This is a measured adaptation result on short stories. Coding and math
quality, delivery of independent adapter files, and hot switching among
domains still need their own end-to-end checks. LoRA can specialize a
shared base. Its quality benefit and the decoder's throughput are separate
measurements. [LoRA paper](https://arxiv.org/abs/2106.09685)

## General-purpose model check

Qwen2.5-0.5B-Instruct Q8_0 ran two 32-token continuations on the i5-12400F
and RTX 3060. TezzNative reached 19.4 tokens/s on CPU and 234–236 on CUDA.
llama.cpp reached 56 on CPU and 306–313 on CUDA. TezzNative's peak process
working set was 787 MiB on CPU and 969 MiB with CUDA. One prompt matched all
32 reference token IDs and the other shared a 13-token prefix on both devices.
These figures establish local execution of a small instruction model. They
leave code and math accuracy and low-memory support across laptop models
open. [Model publisher](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [Raw samples and token IDs](../benchmarks/references/results/local-ai-verification.json)

### Qwen CPU decoder optimization

CPU tensor kernels now reuse the workers for the lifetime of an execution
budget. The x86 INT8 path uses AVX-VNNI where available and AVX2 otherwise.
It groups four output columns and prepares 32 activation values together,
preserving the scalar quantizer's ties-away rounding and double-precision
accumulation. The Q8 path benefits from worker reuse even when INT8
activation quantization is disabled. [CPU workers](../TEZZC/runtime/tensor_cpu_parallel.h) · [x86 kernels](../TEZZC/runtime/dynamic_int8_impl.h) · [Intel AVX2 VNNI specification](https://edc.intel.com/content/www/us/en/design/ipla/software-development-platforms/client/platforms/alder-lake-desktop/12th-generation-intel-core-processors-datasheet-volume-1-of-2/intel-avx2-vector-neural-network-instructions-avx2-vnni/)

| Intel i5-12400F profile | Previous TezzNative | Updated TezzNative | llama.cpp |
| --- | ---: | ---: | ---: |
| Source Q8, four threads | 19.5–19.6 tok/s | 22.4–22.6 tok/s | 55.2–56.6 tok/s |
| INT8 activations, six threads | 26.8–27.1 tok/s | 38.4–39.1 tok/s | 55.3–55.8 tok/s |

Each range covers two prompts on the same pinned Qwen2.5-0.5B-Instruct Q8_0
weights and identical generation settings. The packed-Q8 comparison records
three measured pairs and the final INT8 comparison records five. Decode
timing begins after the first token. The final INT8 profile reduced
first-token latency from 105–146 ms to 58–74 ms. Before and after builds
emitted identical 32-token continuations for both prompts. llama.cpp
matched all 32 IDs on one prompt and the first 13 on the other. The raw record
includes both continuations and every timed sample.

Twelve CPU threads reached 20.9–22.3 tok/s on the same Intel host. Six was
the faster setting for these prompts. The final runtime matched all bytes
in 216 x64 INT8 affine cases covering signed half ties, ReLU, and incomplete
block and column tiles. The signed-half-tie regression also passed on
the RTX 3060.

A separate RTX 3060 CUDA Graph trial batched eight token readbacks per host
synchronization. It produced identical output IDs and measured 232–234
tok/s compared with 234–237 for ordinary graph replay. The eight-token
readback trial was removed after measurement. llama.cpp reached 311–312
tok/s in that comparison. [Paired decoder timing records](../benchmarks/references/results/qwen-decoder-speed.json)

To reproduce the INT8 comparison, build `generate.tn` with each native
runtime and keep the matching runtime libraries beside each executable.
Use a TezzNative archive imported from the same Q8_0 source checkpoint shown
in the timing record.

```text
python benchmarks/references/compare_moe.py --generate UPDATED_GENERATOR --against-generate CONTROL_GENERATOR --llama-server LLAMA_SERVER --model QWEN.gguf --archive QWEN.tnmodel --device cpu --context 1024 --threads 6 --runs 5 --tokens 32 --weight-int8 --report-reference-divergence --prompt "The capital of France is" --prompt "The main reason the sky looks blue is"
```

### Compact INT8 weights and paired projection rows

On CPUs with AVX-VNNI and F16C, the dense Q8_0-to-INT8 loader can store eight
projection outputs together and keep their scales as FP16 when the conversion
is exact. An incompatible weight matrix uses the canonical layout. Prompt and
speculative verification batches reuse each weight tile and scale across two
rows. Both kernels keep FP64 accumulation in the same block order. The Qwen
model's tensor storage fell from 702,349,312 to 671,476,736 bytes (29.44 MiB).
[Tiled kernels](../TEZZC/runtime/dynamic_int8_tiles.h)

| Intel i5-12400F workload | Prior TezzNative decode | Compact TezzNative decode | llama.cpp decode | IDs matching llama.cpp |
| --- | ---: | ---: | ---: | ---: |
| Capital of France, 5 prompt tokens | 38.88 tok/s | 43.74 tok/s | 55.63 tok/s | 13 of 32 |
| Sky color, 8 prompt tokens | 38.61 tok/s | 43.45 tok/s | 55.63 tok/s | 32 of 32 |
| Repeated dialogue, 162 prompt tokens, lookup on | 63.05 tok/s | 86.16 tok/s | 160.59 tok/s | 24 of 24 |
| Repeated logs, 242 prompt tokens, lookup on | 54.94 tok/s | 71.49 tok/s | 138.04 tok/s | 24 of 24 |

The runs used the same Qwen2.5-0.5B-Instruct Q8_0 checkpoint, six threads, a
1,024-token llama.cpp context, and llama.cpp `4c0ad42`. The benchmark used five measured
pairs for ordinary decode and three per prompt with lookup. The lookup runs
enabled speculation in both engines with a maximum draft length of 15.
TezzNative accepted all 20 drafted tokens in each repeated workload. Both
TezzNative builds produced identical continuations on all four prompts.
Short-prompt first-token time fell from 54.85 to 40.86 ms and from 74.50 to
58.26 ms. llama.cpp led decode on all four workloads.
[Timing samples and token IDs](../benchmarks/references/results/qwen-int8-weight-layout.json)

The layout fixture checked byte-exact conversion to canonical INT8 weights and
byte-exact affine output. It exercised AVX-VNNI dispatch on Intel x64, native
CPU-to-CUDA placement on the RTX 3060, and the portable bytecode path. The
Windows ARM64 and ARM64 WSL NN suites each passed 24 checks. Final focused
native and bytecode layout checks also passed on both ARM64 systems.
[Layout regression](../TEZZ/tests/regression/sdk_ai/nn_model_inference.tn)

Use the paired command above with the compact and prior INT8 builds. For the
lookup measurements, use `--lookup 15 --runs 3 --tokens 24` and pass the exact
prompts from the timing record.

### Aligned Q8 CUDA projection

The single-token CUDA projection loads two adjacent Q8_0 blocks as 17 aligned
32-bit words. A byte permutation extracts the first block's coefficients.
The second block is already aligned. The kernel preserves the FP32 multiply-add
order and applies no new quantization. It uses the existing kernel for odd
block counts, small output widths, and unaligned inputs or weights.
[Kernel](../TEZZC/lib/tzgpu/q8.cuh)

| RTX 3060 workload | Prior TezzNative | Aligned TezzNative | llama.cpp with Flash Attention | IDs matching llama.cpp |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-0.6B, France | 203.75 tok/s | **228.38 tok/s** | 225.11 tok/s | 32 of 32 |
| Qwen3-0.6B, sky color | 202.43 tok/s | **226.46 tok/s** | 221.48 tok/s | 32 of 32 |
| Qwen2.5-0.5B-Instruct, France | 263.86 tok/s | 287.80 tok/s | **312.29 tok/s** | 13 of 32 |
| Qwen2.5-0.5B-Instruct, sky color | 262.47 tok/s | 288.61 tok/s | **312.10 tok/s** | 32 of 32 |

Each row is the median of five measured pairs after one warmup. Each pair used
the same Q8_0 checkpoint and prompt tokens, greedy decoding, FP32 KV storage,
and full GPU offload. The llama.cpp `4c0ad42` server used a 1,024-token context.
TezzNative used CUDA Graph replay for all 31 steps after the first token, with
`TEZZ_CUDA_FAST_ATTENTION=1` and `TEZZ_CUDA_Q8_FP16=1` for both builds. The
decode projection uses FP32 activations. Both TezzNative builds generated
identical continuations on all four prompts. TezzNative led in nine of ten
Qwen3 pairs. The Qwen3 result covers decode throughput on these short prompts.
[Timing samples and token IDs](../benchmarks/references/results/qwen-cuda-aligned-projection.json)

Nine projection cases produced byte-identical FP32 results on each GPU,
including odd widths and unaligned inputs. The RTX 3060 and GTX 1650 each
passed 22 native and bytecode NN regression checks. The Windows ARM64 CPU
suite passed 24 checks. The smaller Stories15M replay timings on the GTX 1650
were roughly even between builds. Grouping Q/K/V and gate/up launches reduced
throughput in the separate CUDA trial, so those kernels were dropped.

The paired harness records whether Flash Attention is enabled in the reference
and can require graph replay in TezzNative. Build the same generator for both
runs and place each CUDA runtime next to its executable.

```text
python benchmarks/references/compare_moe.py --generate ALIGNED_GENERATOR --against-generate CONTROL_GENERATOR --llama-server LLAMA_SERVER --model QWEN.gguf --archive QWEN.tnmodel --device cuda --context 1024 --threads 4 --runs 5 --tokens 32 --reference-flash-attention --require-cuda-graph --report-reference-divergence --prompt "The capital of France is" --prompt "The main reason the sky looks blue is"
```

### CUDA readback and VRAM ceiling

CUDA Graph replay can publish each token to a page-locked host slot. The
runtime reads the slot after stream synchronization. Contexts without host
mapping use the stream-copy path. The opt-in Q8 INT8 activation profile uses
paired aligned weight loads and preserves the existing DP4A accumulation order.
[Replay implementation](../TEZZC/lib/tzgpu/decoder_graph.cuh) · [Integer kernel](../TEZZC/lib/tzgpu/int8_affine.cuh)

The generation CLI defaults to a 95% CUDA memory ceiling. It applies the
available headroom to model placement and checks it again for KV storage and
generation workspaces. An explicit `--cuda-vram-percent 0` disables the ceiling.
On a 12 GiB RTX 3060, 95% is about 11.4 GiB before subtracting memory already
in use. The ceiling is a budget for needed allocations. A smaller model leaves
the rest of the VRAM free. Dense `auto` mode can keep a loaded model in RAM
when CUDA placement fails, or retry on CPU when a generation allocation fails
before the first token. MoE inference can keep shared weights on CUDA and run
uncached experts from RAM. [Model placement](../TEZZ/lib/nn/model.tn) · [CLI](../TEZZ/examples/generate.tn)

The CUDA sources for llama.cpp use integer dot products for quantized decoding
and offer managed allocation as an explicit mode. TezzNative retains FP32
activations by default. A separate experiment that kept a repacked output
matrix in spare VRAM slowed both measured Qwen2.5 prompts and was dropped.
[llama.cpp quantized dot products](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cuda/vecdotq.cuh) · [llama.cpp allocation](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cuda/ggml-cuda.cu)

| RTX 3060 Q8_0 decode | Previous TezzNative | Updated TezzNative | llama.cpp with Flash Attention | IDs matching llama.cpp |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-0.6B, France | 226.05 tok/s | 230.58 tok/s | 225.11 tok/s | 32 of 32 |
| Qwen3-0.6B, sky color | 228.25 tok/s | 228.75 tok/s | 228.53 tok/s | 32 of 32 |
| Qwen2.5-0.5B-Instruct, France | 287.68 tok/s | 290.11 tok/s | 318.64 tok/s | 13 of 32 |
| Qwen2.5-0.5B-Instruct, sky color | 288.18 tok/s | 292.26 tok/s | 315.59 tok/s | 32 of 32 |

Five measured pairs per prompt used `llama.cpp` revision `4c0ad42`, FP32
KV caches, and the same Q8_0 checkpoint and prompt IDs. Both TezzNative
builds produced identical continuations throughout. On the GTX 1650,
Stories15M improved from 917–944 to 948–975 tok/s in two TezzNative-only
comparisons. In the separate opt-in integer profile on the RTX 3060, the
paired weight loads raised Qwen2.5 from 274–276 to 287–288 tok/s and Qwen3
from 216 to 225–226 tok/s. Their continuations matched the previous
TezzNative integer profile. [Raw timings, token IDs and allocator checks](../benchmarks/references/results/cuda-readback-vram-policy.json)

The CLI now selects batched CUDA attention for dense prompts of 128 tokens
or more. `--cuda-prefill-attention 0` restores the previous selection. On the
766-token Qwen2.5 prompt, median time to first token fell from 1,602 to
1,446 ms with the default environment. With the existing fast CUDA attention
and Tensor Core prefill settings enabled on both sides, median time fell from
1,539 to 328 ms. Both comparisons matched every generated token with
llama.cpp. The latter reference reported 39 ms of prompt processing and
282 tokens/s in decode, compared with 203 tokens/s for TezzNative.
[Long-prompt samples](../benchmarks/references/results/cuda-readback-vram-policy.json)

On both NVIDIA cards, the CLI rejected CUDA placement under the 1% ceiling
used for the pressure test. Dense `auto` generated the same 32 IDs as a CPU
run both when placement was rejected and when a one-byte CUDA request budget
forced a retry before the first token. The RTX 3060 reported 12,288 MiB of
dedicated capacity and NVML sampled up to 1,464 MiB during the Qwen2.5 test.
The 95% ceiling left enough headroom for the model and its working storage.
Each of Windows ARM64, Linux ARM64 WSL, Linux x64 WSL, Windows x64 with the
RTX 3060, and Windows x64 with the GTX 1650 passed 24 NN checks in native and
bytecode modes. [Allocator and platform checks](../benchmarks/references/results/cuda-readback-vram-policy.json)

### Parallel token selection and replay recovery

CPU greedy selection uses AVX2 or NEON when available. The scalar and SIMD
paths reject nonfinite logits and choose the lowest ID when scores tie. For a
151,936-entry vocabulary, selection fell from 78.83 to 12.69 microseconds on
Windows x64, from 140.05 to 20.29 microseconds on Linux x64 WSL, and from
46.15 to 25.45 microseconds on Linux ARM64 WSL. These are operator timings.
Each platform also passed 131 direct correctness cases.
[CPU implementation](../TEZZC/lib/tzcpu/transformer.h)

CUDA Graph greedy selection reduces vocabulary tiles independently and reuses
the attention workspace for the tile winners. The last kernel writes the
token and advances the cache position. For compatible long-context heads,
the default FP64 attention path reads keys in tiles and combines compensated
value sums across several threads. Explicit fast-attention profiles continue
to select their existing kernels. Adjacent lanes read contiguous keys from
device memory, and the padded on-chip tile avoids bank conflicts in the
subsequent score calculation. [CUDA decoder](../TEZZC/lib/tzgpu/decoder_graph.cuh) · [CUDA memory access guidance](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/#shared-memory-in-matrix-multiplication-c-ab)

The GTX 1650 fault-injection test returned a failure after a graph replay had
written its KV row. Preferred replay recomputed the row and produced all 32
control tokens. Explicit graph mode returned the backend error after the two
tokens it had already emitted. The test provider also passed 40 token-selection
cases and matched all 36 FP32 and FP16 cache attention outputs byte for byte.
[Recovery implementation](../TEZZ/lib/nn/generation.tn)

| RTX 3060, default FP64 attention | Previous TezzNative | Updated TezzNative | llama.cpp with Flash Attention |
| --- | ---: | ---: | ---: |
| Qwen2.5-0.5B-Instruct, 766 prompt tokens | 67.59 tok/s | 113.51 tok/s | 280.55 tok/s |
| Qwen2.5-0.5B-Instruct, two short prompts | 256.22–256.79 tok/s | 258.83–261.75 tok/s | 314.24–319.70 tok/s |
| Qwen3-0.6B, two short prompts | 194.91–197.14 tok/s | 196.36–199.05 tok/s | 224.27–225.97 tok/s |
| TinyLlama-1.1B, short prompt | 154.18 tok/s | 156.58 tok/s | 216.43 tok/s |

The paired Q8_0 runs used four measured rounds after warmup. Both TezzNative
builds emitted the same IDs in every measured request. The long Qwen2.5 run,
both Qwen3 runs, and the TinyLlama run also matched all output IDs from the
llama.cpp reference. The short-prompt rates are separate from the opt-in
fast CUDA attention measurements above.

With the same 33.75 MiB expert cache on both TezzNative builds, TinyMoE-100M
changed from 137 to 138 tok/s on one prompt and from 164 to 161 tok/s on the
other. Stories15M on the GTX 1650 stayed within 1% of its control on both
prompts. Token IDs matched between the TezzNative builds in these runs too.

The native and bytecode NN suites passed 24 checks each on the RTX 3060 and
GTX 1650 under Windows x64, Windows ARM64, and Linux x64 and ARM64 under WSL.
[Paired timings, token IDs, and regression results](../benchmarks/references/results/parallel-token-selection.json)

## Reproduce the paired comparison

Convert the pinned TinyMoE-100M safetensors through llama.cpp revision
`0c8a972` using `convert_hf_to_gguf.py MODEL_DIR --outtype q8_0`. The tested
Q8_0 file is 106,894,432 bytes with SHA-256
`3d0545317e385c7e83a3e3afacf38bf9574cb1c61fcfb958ac25d01aeba81fbf`.

```text
tezzc buildexe TEZZ/examples/generate.tn generate.exe --verify
python benchmarks/references/compare_moe.py --generate generate.exe --llama-server LLAMA_SERVER --model MODEL.gguf --device cpu --context 1024 --threads 4 --runs 5 --tokens 32 --moe-source-q8 --against-expanded-q8 --report-reference-divergence --prompt "Once upon a time a little rabbit found a golden key" --prompt "Lily looked out of the window and saw a little bird"
```

The comparison fails if the TezzNative profiles produce different token IDs
or a cache exceeds its cap. In-engine decode excludes the first token and
model loading. Recorded process wall time includes model loading, and peak
process RAM comes from the operating system. Scope and version differences
between the two engines are retained in the report.

`nn_model` regressions passed in native and bytecode on Windows ARM64 and
ARM64 WSL. The packed expert correctness fixture also passed on both CUDA
cards, including a cache miss routed to the CPU. [Regression fixture](../TEZZ/tests/regression/sdk_ai/nn_model_moe.tn)
