/* Host-only arithmetic oracle shim. This does not emulate a CUDA device. */
#define __host__
#define __device__
#define __global__
#define __forceinline__ inline

// A single logical thread for the host arithmetic oracle.
static const struct { unsigned int x; } blockIdx = {0}, blockDim = {1}, threadIdx = {0};
