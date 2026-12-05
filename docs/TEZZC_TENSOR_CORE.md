# TEZZC tensor intrinsics

Use a fixed array of `f16`, `bf16`, `f32`, or `f64` as a tensor. Nested
array lengths are the dimensions in row-major order. TEZZC checks the
dtype and shape of each operand at compile time, infers the result type,
and calls the C runtime through the same IR in bytecode and native builds.
The intrinsics accept ranks 1–8 with positive dimensions and use the
compiler's fixed-array storage and size limits. Each array result owns
its inline value. Operations leave their inputs intact.

```tezz
fn main() -> int:
  input:[[f16; 2]; 1] = [[1.0, 2.0]]
  weights:[[f32; 2]; 2] = [[1.0, -1.0], [2.0, 1.0]]
  bias:[f32; 2] = [0.0, 0.5]
  logits:[[f32; 2]; 1] = tensor_linear(input, weights, bias)
  probabilities = tensor_softmax(logits)
  say probabilities[0][0]
  ret 0
```

| Operations | Shape and dtype rules |
| --- | --- |
| `tensor_add`, `tensor_sub`, `tensor_mul`, `tensor_div` | Align dimensions from the right. Each pair must match or include a dimension of size one. Implicit leading dimensions are size one. |
| `tensor_matmul(a, b)` | Contracts the last axis of `a` with the penultimate axis of `b`. Leading batch dimensions use the same broadcasting rules. |
| `tensor_linear(x, weights, bias)` | Weights have shape `[input_width, output_width]`, bias has shape `[output_width]`, and the last axis of `x` is replaced by `output_width`. |
| `tensor_cast<T>`, `tensor_flatten`, `tensor_reshape<A>`, `tensor_transpose` | Returns a converted or rearranged array. Reshape preserves dtype and element count. Transpose swaps the final two axes. |
| `tensor_relu`, `tensor_sigmoid`, `tensor_gelu`, `tensor_softmax` | Preserve shape and dtype. Softmax normalizes the last axis. GELU uses the normal CDF. |
| `tensor_rmsnorm(x, weight, epsilon)`, `tensor_layernorm(x, weight, bias, epsilon)` | Normalize the last axis and preserve the input shape. Weight and bias are vectors matching the last axis. |
| `tensor_rmsnorm_grad(x, weight, upstream, epsilon)`, `tensor_layernorm_grad(x, weight, upstream, epsilon)` | Return the input gradient. The upstream gradient has the same shape as the input. |
| `tensor_rmsnorm_weight_grad(x, upstream, epsilon)`, `tensor_layernorm_weight_grad(x, upstream, epsilon)`, `tensor_layernorm_bias_grad(upstream)` | Sum the parameter gradients over the leading dimensions and return a vector. |
| `tensor_rope(x, offset, base)`, `tensor_rope_grad(upstream, offset, base)` | Rotate adjacent pairs on the last axis. Preserve the shape and dtype. The backward operation applies the transpose of the forward rotation. |
| `tensor_sdpa(q, k, v, causal)` | Computes scaled dot-product attention for rank 2–4. Keeps the query axes and uses the value feature width. The causal flag accepts a bool or integer. |
| `tensor_sdpa_q_grad(q, k, v, upstream, causal)`, `tensor_sdpa_k_grad(...)`, `tensor_sdpa_v_grad(...)` | Return explicit gradients with the shape of the selected operand. The upstream gradient must match the attention output shape. |
| `tensor_sum`, `tensor_mean`, `tensor_mse`, `tensor_cross_entropy` | Return f64 scalars. MSE and cross-entropy require equal-shaped operands. |
| `tensor_sum_to<A>(values)` | Sums removed leading axes and axes reduced to size one. The fixed-array type `A` specifies the result shape and dtype. Use this operation to accumulate gradients for a broadcast operand. |
| `tensor_mse_grad`, `tensor_relu_grad`, `tensor_softmax_grad`, `tensor_cross_entropy_grad` | Return an explicit gradient with the shape of the first operand. Softmax backward takes probabilities and the upstream gradient. |
| `tensor_sgd(parameters, gradient, rate)` | Returns updated parameters in their original dtype. The gradient must have the same shape. The learning rate must be finite and nonnegative. |

Matching operand dtypes preserve their storage type. Mixed operands
produce f64 if any operand is f64 and f32 otherwise. The matrix
kernels accumulate in f64 before converting the output. Cross-entropy
uses shifted logits and averages over rows. It normalizes finite,
nonnegative target weights in each row, and rejects zero target mass
or nonfinite logits. Invalid runtime inputs trap.

Broadcasts reuse input elements through strides, and equal-shaped
operands use the existing contiguous paths. `tensor_sum_to` accumulates
each result in f64 with compensation before converting to the requested
dtype.

For a broadcasted matrix product `y = tensor_matmul(a, b)`, compute the
explicit gradients with `tensor_matmul(gradient, tensor_transpose(b))`
and `tensor_matmul(tensor_transpose(a), gradient)`. Then use
`tensor_sum_to` to reduce each gradient to its operand's shape.

RMSNorm divides by the root mean square with epsilon added to the mean
square. LayerNorm subtracts the row mean and divides by the square root
of the population variance plus epsilon. Both compute statistics in f64
and scale intermediate values to avoid overflow during squaring.
Epsilon must be finite and strictly positive. Nonfinite inputs to the
normalization statistics trap. Epsilon does not participate in dtype
promotion.

Rotary embeddings require rank 2–8 and an even final axis. The
penultimate axis is the sequence. At row `s`, pair `j` is rotated by
`(offset + s) * base^(-2*j/width)`, where `width` is the final axis
length. Leading axes share the same sequence positions. The offset is
a signed integer and the base must be finite and positive. The
operation traps if a position overflows `int` or a rotation angle
overflows `f64`.

Attention accepts `[sequence, features]`, `[batch, sequence, features]`,
or `[batch, heads, sequence, features]`. Query and key feature widths
match, as do the key and value sequence lengths and head counts. All
batch dimensions match. In rank 4, the query head count may be a
multiple of the key head count. Each consecutive group of query heads
uses one key/value head, and its key/value gradients accumulate across
the group. Causal mode aligns query and key positions at zero, so
query row `i` only uses key rows through `i`.

The CPU kernel computes each probability row in f64 with shifted
softmax. It uses scratch space proportional to the key sequence length.
The result and explicit gradients follow the operand dtype promotion
rules, including the upstream dtype for gradients.

## Runtime dimensions with `Tensor<dtype, rank>`

`Tensor<f32, 2>` carries a known dtype and rank through assignments,
parameters, and returns. Each extent can come from a runtime expression.
Use one zero-based coordinate per axis to read or write an element.

Use a shape list when a signature needs fixed axes. In
`Tensor<f32, [?, 3]>`, the batch size can vary and the second axis must
contain three elements. Each `?` accepts any supported extent independently.
`Tensor<f32, 2>` leaves both extents unconstrained.

```tezz
fn first(matrix:Tensor<f32, [?, 2]>) -> f32:
  ret matrix[0, 0]

fn main() -> int:
  rows:int = 3
  matrix = tensor_new<f32>(rows, 2)
  defer tensor_free(matrix)
  matrix[0, 0] = 4.5
  say first(matrix)
  say tensor_shape(matrix, 0)
  ret 0
```

TEZZC checks fixed axes when passing arguments, returning values,
assigning variables, and initializing struct fields. Known mismatches
fail at compile time. Converting from a less specific type checks the
required extents at runtime. Literal dimensions and fixed-array
conversions give the compiler known axes, and operations such as
transpose and matmul propagate the extents they can determine. To
reassign a variable to tensors of different shapes, declare that
variable with a rank-only type or mark the changing axes with `?`.

- `tensor_new<T>(d0, ...)` allocates a zero-filled tensor with up to
  eight nonnegative dimensions. `tensor_rank`, `tensor_shape(t, axis)`,
  and `tensor_numel` report its rank, axis length, and element count.
  `Tensor<T, []>` and `Tensor<T, 0>` represent a scalar with one element
  and no axes. Use `tensor_scalar(value)` to construct one and
  `tensor_item(t)` to read it on the host.
- An axis of length zero gives the tensor zero elements, while preserving
  rank and the other axes. Empty sums are zero and empty means and MSE
  return NaN. Cross-entropy requires a nonempty batch and class axis.
  Matrix multiplication with a zero-width contraction produces zeros,
  or the broadcast bias for a linear layer. Broadcasting a singleton
  against a zero extent yields a zero extent.
- `tensor_from_array(array)` and `tensor_to_array<A>(t)` copy values.
  The conversion back to an array checks the complete target shape.
- `tensor_slice(t, axis, start, stop, step)` returns a CPU or CUDA view.
  It takes a zero-based axis, a half-open range within that axis, and a
  positive step. Equal start and stop give an empty view. Backward
  accumulates into the selected positions of the parent tensor.
- `tensor_reshape(t, d0, ...)` and `tensor_flatten(t)` preserve the
  element count. They share contiguous storage and pack strided
  operands. `tensor_retain(t)` shares storage and preserves the layout.
  Each returned handle has its own lifetime.
- `tensor_transpose_view(t)` swaps the last two axes and shares the
  source allocation. `tensor_reshape_view(t, d0, ...)` shares storage
  when the new dimensions preserve the logical traversal of the
  original layout, including stepped slices that can be reshaped
  without crossing a stride gap. An incompatible layout traps. Use
  `tensor_transpose(t)` to create an independent result.
- Arithmetic broadcasts, matmul broadcasts batch axes, and linear
  projections check the contraction and bias dimensions at runtime.
  Cast, transpose, ReLU, GELU, sigmoid, softmax, sum, mean, MSE,
  cross-entropy, and the elementwise explicit gradients use the same
  dtype and numerical rules as the fixed-array intrinsics.

Dynamic tensors also support `i32`, `i64`, and `bool`. These dtypes
support array and scalar conversion, element reads and writes on the
host, views, and device transfers. Integer and boolean storage preserves
its exact representation. Tensor math and floating promotion apply
to the floating-point dtypes. Indices and masks carry no adjoints.

- `tensor_gather(t, axis, indices)` selects positions from one axis.
  `indices` is a rank-one `i32` or `i64` tensor. Its length replaces
  the selected extent. Negative and out-of-range indices trap.
  Backward accumulates every contribution to a repeated position.
- `tensor_scatter(t, axis, indices, updates)` returns a copy of `t`
  with replacements in the selected positions. Updates have the
  gather result's shape and the same dtype as `t`. The last update
  wins when an index repeats. Only winning updates receive upstream
  gradients, and untouched positions contribute to the base gradient.
- `tensor_mask_select(t, mask)` takes a same-shape `bool` tensor and
  returns a rank-one tensor in row-major order. An all-false mask gives
  an empty result. Backward maps the selected gradients to their
  original positions. The tape saves the index or mask values used
  during forward, so later edits do not change the gradient.

TEZZC rejects incompatible
dtypes, ranks, and coordinate counts at compile time. Invalid runtime
dimensions, bounds, broadcasts, contractions, and reshapes trap. Each
allocation is limited to 1 GiB of element storage.

Release each owning handle once with `tensor_free`. Assignment and function
arguments copy the handle, and use the same owning reference. Use
`tensor_retain` if both variables need independent lifetimes. Slices,
reshape views, transpose views, and retained handles observe writes to shared storage.
Numerical operations produce newly allocated results.

The hosted CPU supports all four dtypes. Windows x86 supports the CPU
intrinsics in bytecode and IR mode.

### CUDA dispatch for typed tensors

`tensor_cuda_count()` reports available CUDA devices. Use
`tensor_cuda(t)` for the current CUDA device or `tensor_cuda(t, ordinal)`
to select one explicitly. `tensor_cpu(t)` returns a host tensor.
`tensor_device_index(t)` reports `-1` for CPU and the device ordinal for
CUDA. Transfers return independently owned handles. A same-device
transfer retains data and any gradient identity. A cross-device transfer
copies untracked values. Use `tensor_detach` to transfer the values of
a tracked tensor. To move between CUDA devices, transfer through CPU.

CUDA supports f16, bf16, f32, and f64 broadcast arithmetic, batched matmul, linear layers,
transpose, ReLU, GELU, sigmoid, softmax, RMSNorm, LayerNorm, rotary embedding,
scaled dot-product attention, casts, reshape, slices, flatten, retain,
and tensor-valued sum, mean, mean-squared error, and
cross-entropy. Convolution and max pooling accept all four tensor dtypes.
Elementwise arithmetic, transpose, activations, batched matmul, and linear
layers read CUDA strides directly during forward and backward. Convolution
and pooling also read strided operands directly for all four dtypes. Other
kernels gather strided data on the GPU when they require dense storage.
Slice backward scatters adjoints on the same device.
These operations preserve device placement. Inputs
to a numerical operation must be on the same device. Download a tensor
before element indexing, fixed-array conversion, or a CPU-only operation.
Scalar `tensor_sum`, `tensor_mean`, `tensor_mse`, and
`tensor_cross_entropy` return an f64 value to the host after reducing
on the GPU. `tensor_cross_entropy_grad`, `tensor_mse_grad`,
`tensor_relu_grad`, and `tensor_softmax_grad` return explicit
gradients on the input device.
An unavailable transfer or unsupported device operation traps.

### Reduced-precision training

The `tztensor` tape tracks `f16`, `bf16`, and `f32` values on CPU
and CUDA. `tensor_adjoint` returns a tensor with `f32` elements and the
same shape, including for parameters stored in a reduced-precision dtype.
Casts among these three dtypes propagate the upstream gradient in f32.
Reshape, flatten, transpose, slices, broadcast arithmetic, matrix
multiplication, linear layers, and ReLU, GELU, sigmoid, and softmax
participate in the same tape.

CUDA stores reduced-precision tensors in 16 bits per element. The matrix
kernels load f16 and bf16 directly, accumulate in f32, and round to the
output dtype after adding any bias. Forward GEMM uses Tensor Cores for
matching f16 or bf16 inputs on compatible CUDA devices when each matrix
dimension is at least 16. Aligned dense inputs with dimensions divisible
by 16 can load directly. Strided inputs and partial tiles use aligned
shared memory with zeros in the unused cells. The tiled CUDA kernel handles
smaller dimensions and mixed dtypes. Matrix
backward reads the 16-bit storage directly and updates f32 adjoints.
Matrix and linear kernels load strided operands directly from each batch's
physical layout. The backward pass accumulates gradients for shared
batches before slice backward scatters them to the parent tensors.
[CUDA warp matrix functions](https://docs.nvidia.com/cuda/archive/13.4.2/cuda-programming-guide/05-appendices/cpp-language-extensions.html#warp-matrix-functions)

Broadcast arithmetic, transpose, ReLU, GELU, sigmoid, and softmax also
read reduced-precision storage directly. Rotary embedding reads f16 or
bf16 directly and rounds the rotation to the input dtype. Its backward
accumulates f32 adjoints. CUDA attention, normalization, convolution, max
pooling, losses, and SGD accept reduced-precision operands and use f32
work buffers when a kernel needs them. Strided convolution and pooling
load the 16-bit inputs directly and compute in f32. The same operations record on
the f32 tape on CPU. Tensor-valued losses and adjoints use f32 for this
dtype family. SGD preserves the parameter dtype.

### Shared f32 autograd on CPU and CUDA

Import `tztensor` to train with compiler-typed f32 tensors.
`tensor_track(t)` enables tracking on the existing handle. Call it
on the device where training will run.
`tensor_backprop(root)` seeds the root with ones and accumulates into leaf
gradients. Standalone f32 backward consumes its tape. `tensor_adjoint(t)` returns
a separately owned view on the same device. Use `tensor_cpu` on that
view to inspect a CUDA gradient.

The compiler records broadcast arithmetic, batched matmul, linear layers
with bias, transpose, ReLU, exact GELU, sigmoid, softmax, f32 cast,
reshape, and flatten. `tensor_loss_sum`, `tensor_loss_mean`,
`tensor_loss_mse`, and `tensor_loss_cross_entropy` return a tracked
tensor of shape `[1]` when an input is tracked. Scalar reductions
require detached input or disabled gradient
recording. CUDA sum and mean use a compensated double-precision reduction.
CUDA broadcast gradients can vary slightly in rounding because they
accumulate contributions with atomic additions.

`tensor_rmsnorm(x, weight, epsilon)` and
`tensor_layernorm(x, weight, bias, epsilon)` normalize the final axis and
preserve the input shape. Weight and bias are rank-one tensors matching
that axis. Epsilon must be positive and finite, and the input must be
finite. Explicit input, weight, and bias gradients use the same intrinsic
names as fixed arrays. When recording is enabled, pass untracked inputs
to the explicit gradient intrinsics. Weight and bias gradients reduce
across the leading axes. The f32 tape accumulates all tracked gradients
on the tensor's device. CUDA reads a validity flag before writing results.
CPU forward and explicit gradients support the four tensor dtypes.

`tensor_loss_cross_entropy(logits, targets)` requires equal shapes and
treats the last axis as classes. The loss averages over
the leading dimensions after normalizing the nonnegative weights in each
row. Logits and target weights must be finite, and each target row must
have positive total weight. Backward differentiates both the logits and
the target weights when tracked, including the target normalization.
CUDA checks input validity on the device and reads a status flag before
returning the loss or updating gradients.

`tensor_sgd(params, gradient, learning_rate)` returns updated, untracked
parameters on the same device. Pass detached parameters and an adjoint view,
then track the returned handle for the next step. The learning rate must be
finite and nonnegative.

`tensor_import_f32<Tensor<f32, rank>>(handle)` and `tensor_export_f32(t)`
share values and existing gradient storage with `tztensor` for ranks one
through eight. Typed operations and their gradients support those ranks where
the operation permits. Each side owns its descriptor independently. The f32
bridges preserve offsets and strides on both devices. Use
`tztensor.tensor_dim(handle, axis)` to read any axis of an exported descriptor.
`tztensor.tensor_slice_view` creates a shared view, and `tztensor.tensor_fill`
writes through the view. `tztensor.tensor_data` exposes the address of dense
SDK tensors through rank four. Strided views, views with nonzero offsets, and
higher-rank descriptors use the compiler tensor layout and return zero here.
`tztensor.tensor_contiguous`
provides a dense handle and records the copy when tracking is enabled.
Legacy SDK math accepts view inputs through rank four and uses dense buffers
for explicit outputs. Import higher-rank descriptors for compiler tensor math.
Release a typed handle with `tensor_free` and an exported SDK handle with
`tztensor.tensor_free`. Keep values used by the tape intact until backward.

The `tzoptim` SDK supports Adam and momentum SGD on dense and strided f32
CPU and CUDA tensors. The first update allocates the optimizer state on the parameter's
device and binds subsequent updates to that device. Use a separate optimizer
handle for each device. Adam optionally clips gradients by their L2 norm
before updating the parameter.

### Typed optimizers

`tensor_adamw_step(p, g, first, second, step, rate, beta1, beta2, epsilon, decay)`
updates `p` and both moments in place with decoupled weight decay.
`tensor_momentum_step(p, g, velocity, rate, momentum, decay)` updates `p`
and its velocity in place with coupled weight decay. Both return `0` on
success and a negative status for an invalid runtime configuration.

Pass an untracked parameter handle and its gradient on the same device.
Use zero-initialized, untracked state tensors and reuse them across steps.
AdamW counts steps from one. The gradient must match the parameter shape.
State tensors can use the parameter shape or be flat with the same element
count. Use f64 gradients and state for f64 parameters and f32 gradients
and state for f16, bf16, and f32 parameters. The operands must have
disjoint memory spans. Typed optimizers update the selected elements of
views on CPU and CUDA and preserve the surrounding storage.

### Vision tensors

`tensor_conv2d(x, weight, bias, pad, stride)` takes NCHW input and
`[output_channels, input_channels, kernel_height, kernel_width]`
weights. Omit the bias argument for an unbiased convolution. The bias
is a vector with one element per output channel. Padding is symmetric
and the stride applies to both spatial axes.

`tensor_maxpool2d(x, kernel_height, kernel_width, stride)` pools NCHW
input with unpadded windows. Ties select the first element in row-major
order. The tape saves those indices during forward execution. Backward
adds contributions from overlapping windows.

Both operations accept typed f16, bf16, f32, and f64 tensors on CPU and CUDA.
Use `tztensor` to train with f16, bf16, and f32 tensors. Reduced-precision
inputs use f32 computation and gradients. Import `tensor` to train with f64
tensors and retain f64 computation and gradients. Every floating-point
operand in an f64 vision operation must use f64. The explicit gradient
functions accept untracked inputs or can be used with recording disabled.

| Function | Result shape |
| --- | --- |
| `tensor_conv2d_input_grad(x, weight, upstream, pad, stride)` | `x` |
| `tensor_conv2d_weight_grad(x, weight, upstream, pad, stride)` | `weight` |
| `tensor_conv2d_bias_grad(upstream)` | `[output_channels]` |
| `tensor_maxpool2d_grad(x, upstream, kernel_height, kernel_width, stride)` | `x` |

### Attention and rotary embedding

`tensor_sdpa(q, k, v, causal)` accepts typed tensors of rank two
`[sequence, feature]`, rank three `[batch, sequence, feature]`, or rank
four `[batch, heads, sequence, feature]`. Query and key feature widths
must match. Key and value sequence lengths must match. Query sequence
length and value feature width determine the output. For grouped-query
attention, the query head count must be divisible by the shared key and
value head count. Causal attention lets query row `i` see key rows
`0` through `i`, including when the sequence lengths differ.

`tensor_sdpa_q_grad`, `tensor_sdpa_k_grad`, and `tensor_sdpa_v_grad`
accept an upstream tensor with the forward output shape. Autograd
accumulates each input's gradient, including when one tensor supplies
more than one of Q, K, and V. CUDA f32 attention keeps values and
gradients on the device and uses double-precision working accumulators.
CUDA key and value gradients can vary in the last bits because parallel
query rows accumulate with atomic additions.

`tensor_rope(x, offset, base)` applies rotary embedding to adjacent
feature pairs. The position starts at the signed offset on the
penultimate axis. `tensor_rope_grad` applies the transposed rotation.
The result preserves shape and dtype. The final axis must have even
extent, and the base must be positive and finite.

Typed attention and rotary embedding support forward, explicit gradients,
and automatic differentiation for all four tensor dtypes on CPU and CUDA.

### Shared f64 autograd

Import `tensor` for compiler-typed f64 autograd. `tensor_track(t)` enables
tracking on the existing handle. CPU f64 uses the SDK `tensor` tape. On
CUDA it shares the `tztensor` tape with f16, bf16 and f32. On both devices,
casts between these dtypes propagate the backward gradient in the input's
adjoint dtype. An f64 adjoint holds double-precision values on its device.

`tensor_import_f64<Tensor<f64, rank>>(value)` and `tensor_export_f64(t)`
create independently releasable descriptors that share the values and
any current gradient identity. These bridges preserve offsets, strides,
and device placement on CPU and CUDA. Legacy descriptors for CUDA storage
expose a null host data pointer. The `tensor` module can retain, slice,
fill, and backpropagate through these CUDA descriptors. Use
`tensor_device_index_f64` to inspect placement. `tensor_to_cpu_f64` and
`tensor_to_cuda_f64` copy values when crossing devices. Use an explicit
download for CPU-only legacy operations. Reshape and flatten preserve
contiguous storage and materialize a contiguous result for strided input.
Release a typed handle with `tensor_free` and an exported SDK descriptor
with `tensor.tensor_free_tensor`.

Typed addition, subtraction, multiplication, division, matmul, ReLU,
sigmoid, softmax, RMSNorm, LayerNorm, rotary embedding, attention, convolution,
max pooling, reshape, slices, flatten, and tensor-valued losses record on
both CPU and CUDA. The CUDA
path also records biased linear layers, GELU, and transpose. Use
`tensor_sgd` to update detached f64 parameters from an adjoint on CPU or CUDA.
`tensor_backprop(root)` uses an
all-ones seed and follows the SDK tape's gradient accumulation and reset
rules. `tensor_adjoint(t)` returns a separately owned view of the existing
gradient storage. The view can outlive the source and a tape reset.

Other numerical intrinsics on tracked inputs require `tensor_detach` or
disabled recording. Detaching shares values and drops gradient identity
on the new handle. Element indexing and fixed-array conversion read or
write values outside the tape.

### CPU mixed-precision graphs

Import `tensor` to record casts between f64 and the f32, f16, and bf16
family on CPU. Both SDK recording modes must be enabled. A backward call
from either SDK follows the reachable operations across both tapes in
reverse recording order. SDK handles retain their gradient identity,
including when a branch crosses precision more than once.
Successful mixed CPU backward retains the graph for replay and accumulates
into the leaf gradients. `tensor.tape_reset()` and
`tzautodiff.autodiff_reset()` release the records owned by their SDK tapes.

Run the regression suite with
`python TEZZ/tests/run.py --compiler PATH --suite regression --filter tensor_core --backend both`.
Use `--backend ir` to exercise the IR interpreter and `--backend bc`
to verify the Windows x86 compiler.
