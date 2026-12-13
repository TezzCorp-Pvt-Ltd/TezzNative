#include "tn_values.h"
#include <stdlib.h>

// The hosted C backend uses the Windows x64 convention for its internal
// function pointers, even when the host platform uses System V for C calls.
#if defined(__x86_64__)
typedef int64_t (__attribute__((ms_abi)) *Callback)(int64_t);
#else
typedef int64_t (*Callback)(int64_t);
#endif

static uint8_t *owned;

int64_t bridge_apply(void *address, int64_t value) {
    Callback callback = (Callback)address;
    if (!callback || call_helper(40) != 42 || toggle(true)) return -1;
    if (scale_double(1.25, 2.0) != 2.5 || echo_u64(UINT64_MAX) != UINT64_MAX) return -2;
    return callback(value);
}

void *bridge_bytes(void *out) {
    if (!out || owned) return NULL;
    owned = malloc(3);
    if (!owned) return NULL;
    owned[0] = 'T';
    owned[1] = 0;
    owned[2] = 'n';
    if (exchange(owned, 3, 'N') != 'n') {
        free(owned);
        owned = NULL;
        return NULL;
    }
    *(int64_t *)out = 3;
    return owned;
}

int64_t bridge_release(void *data) {
    if (!owned || data != owned) return -1;
    free(owned);
    owned = NULL;
    return 0;
}
