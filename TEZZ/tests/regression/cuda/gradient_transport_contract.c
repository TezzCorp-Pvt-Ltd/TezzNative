/* Exercise the gradient transport dispatcher with two simulated CUDA ordinals.
   This fixture checks device ordering, copies, and failure handling without a GPU. */
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    float* data;
    long long device;
} Storage;

typedef struct {
    Storage* gradient;
    long long count, device, dtype;
} TNDynamicTensor;

#define TN_EXPORT

static long long current = 7;
static int peer_result, peer_copies, host_downloads, uploads, temporaries, reject_host;
static size_t largest_host, largest_device;

static void* tn_tensor_storage_data(void* handle) {
    Storage* storage = handle;
    return storage ? storage->data : NULL;
}

static long long tn_dyn_tensor_device(const TNDynamicTensor* tensor) {
    return tensor ? tensor->device : -1;
}

static int tn_tensor_uses_f32_adjoint(long long dtype) { return dtype == 3; }

static int tn_dyn_same_shape(const TNDynamicTensor* a, const TNDynamicTensor* b) {
    return a->count == b->count;
}

static int tn_dyn_enter_cuda(long long device, int64_t* previous) {
    *previous = current;
    current = device;
    return 1;
}

static int tn_dyn_leave_cuda(long long device, int64_t previous) {
    assert(current == device);
    current = previous;
    return 1;
}

static intptr_t tn_dyn_address(const void* address) { return (intptr_t)address; }

static void* tn_dyn_f32_buffer(long long count, long long device) {
    assert(device < 0 || current == device);
    if (device < 0 && reject_host) return NULL;
    Storage* storage = malloc(sizeof(*storage));
    assert(storage);
    storage->data = malloc((size_t)count * sizeof(float));
    assert(storage->data);
    storage->device = device;
    size_t bytes = (size_t)count * sizeof(float);
    if (device < 0 && bytes > largest_host) largest_host = bytes;
    if (device >= 0 && bytes > largest_device) largest_device = bytes;
    temporaries++;
    return storage;
}

static int tn_dyn_release_storage(void* buffer) {
    Storage* storage = buffer;
    if (storage) {
        free(storage->data);
        free(storage);
        temporaries--;
    }
    return 0;
}

static int tn_native_tz_gpu_copy_f32(intptr_t from, intptr_t to, long long count) {
    assert(current == 0 || current == 1);
    memcpy((void*)to, (const void*)from, (size_t)count * sizeof(float));
    return 0;
}

static int tn_native_tz_gpu_axpy_f32(intptr_t to, intptr_t from, float amount, long long count) {
    assert(current == 0 || current == 1);
    for (long long i = 0; i < count; i++)
        ((float*)to)[i] += ((const float*)from)[i] * amount;
    return 0;
}

static int tn_native_tz_cuda_memcpy(intptr_t to, intptr_t from, long long bytes, int kind) {
    assert(current == 0 || current == 1);
    assert(kind == 1 || kind == 2);
    if (kind == 1) uploads++;
    else host_downloads++;
    memcpy((void*)to, (const void*)from, (size_t)bytes);
    return 0;
}

static int tn_native_tz_cuda_memcpy_on(intptr_t to, intptr_t from, long long bytes, int kind, long long device) {
    int64_t previous;
    assert(tn_dyn_enter_cuda(device, &previous));
    int status = tn_native_tz_cuda_memcpy(to, from, bytes, kind);
    assert(tn_dyn_leave_cuda(device, previous));
    return status;
}

static int tn_native_tz_cuda_memcpy_peer(intptr_t to, long long target, intptr_t from, long long source, long long bytes) {
    assert(source != target && current == target);
    if (peer_result) return peer_result;
    peer_copies++;
    memcpy((void*)to, (const void*)from, (size_t)bytes);
    return 0;
}

#include "../../../../TEZZC/runtime/dynamic_cuda_transfer.h"
#include "../../../../TEZZC/runtime/dynamic_gradient_merge.h"

static void two_devices(int route, int out_of_memory, int reverse) {
    long long source = reverse ? 0 : 1;
    long long destination = reverse ? 1 : 0;
    float a[] = {1, 2}, b[] = {3}, x[] = {4, 6}, y[] = {8};
    Storage buffers[] = {{a, destination}, {b, destination}, {x, source}, {y, source}};
    TNDynamicTensor w1 = {&buffers[0], 2, destination, 3}, w2 = {&buffers[1], 1, destination, 3};
    const TNDynamicTensor g1 = {&buffers[2], 2, source, 3}, g2 = {&buffers[3], 1, source, 3};
    TNDynamicGradientPair lanes[] = {{&w1, &g1}, {&w2, &g2}};
    peer_result = route;
    reject_host = out_of_memory;
    int direct_before = peer_copies, down_before = host_downloads, up_before = uploads;
    int error = out_of_memory || route < 0;
    assert(tn_dyn_tensor_merge_grads(lanes, 2) == (error ? -1 : 0));
    assert(temporaries == 0 && current == 7);
    assert(a[0] == (error ? 1 : 5) && a[1] == (error ? 2 : 8) && b[0] == (error ? 3 : 11));
    assert(x[0] == 4 && x[1] == 6 && y[0] == 8);
    assert(peer_copies - direct_before == (route == 0));
    assert(host_downloads - down_before == (route == 1 && !out_of_memory));
    assert(uploads - up_before == (route == 1 && !out_of_memory));
    w2.count++;
    assert(tn_dyn_tensor_merge_grads(lanes, 2) == -1);
    assert(temporaries == 0 && current == 7);
}

static void large_copy(void) {
    const long long bytes = 2 * TN_DYN_TRANSFER_BYTES + 6;
    unsigned char* source = malloc((size_t)bytes);
    unsigned char* output = calloc((size_t)bytes, 1);
    assert(source && output);
    for (long long i = 0; i < bytes; i++) source[i] = (unsigned char)(i % 251);
    current = 1;
    largest_host = 0;
    peer_result = 1;
    reject_host = 0;
    int before_downloads = host_downloads, before_uploads = uploads;
    assert(tn_dyn_copy_cuda_devices((intptr_t)output, 1, (intptr_t)source, 0, bytes) == 0);
    assert(current == 1 && temporaries == 0 && largest_host == TN_DYN_TRANSFER_BYTES);
    assert(host_downloads == before_downloads + 3 && uploads == before_uploads + 3);
    assert(memcmp(source, output, (size_t)bytes) == 0);
    free(source);
    free(output);
    current = 7;
}

static void large_gradient(int route) {
    long long count = TN_DYN_GRADIENT_GROUP + 3;
    float* source = malloc((size_t)count * sizeof(float));
    float* output = calloc((size_t)count, sizeof(float));
    assert(source && output);
    for (long long i = 0; i < count; i++) source[i] = (float)(i % 13);
    Storage source_buffer = {source, 1}, output_buffer = {output, 0};
    TNDynamicTensor from = {&source_buffer, count, 1, 3}, to = {&output_buffer, count, 0, 3};
    TNDynamicGradientPair pair = {&to, &from};
    largest_device = largest_host = 0;
    peer_result = route;
    int before_peer = peer_copies;
    int before_downloads = host_downloads;
    assert(tn_dyn_tensor_merge_grads(&pair, 1) == 0);
    for (long long i = 0; i < count; i++) assert(output[i] == source[i]);
    assert(largest_device == TN_DYN_TRANSFER_BYTES && current == 7 && temporaries == 0);
    assert(peer_copies == before_peer + (route == 0 ? 2 : 0));
    assert(host_downloads == before_downloads + (route == 1 ? 2 : 0));
    assert(largest_host == (route == 1 ? TN_DYN_TRANSFER_BYTES : 0));
    free(source);
    free(output);
}

int main(void) {
    two_devices(0, 0, 0);
    two_devices(0, 0, 1);
    two_devices(1, 0, 0);
    two_devices(1, 0, 1);
    two_devices(1, 1, 0);
    two_devices(-1, 0, 0);
    large_copy();
    large_gradient(0);
    large_gradient(1);
    return 0;
}
