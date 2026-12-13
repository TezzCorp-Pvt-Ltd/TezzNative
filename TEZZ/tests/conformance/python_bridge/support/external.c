#include <stdint.h>

#ifdef _WIN32
#define EXPORTED __declspec(dllexport)
#else
#define EXPORTED __attribute__((visibility("default")))
#endif

EXPORTED double tn_fixture_scale(double x, double factor) {
    return x * factor;
}

EXPORTED int64_t tn_fixture_exchange(uint8_t *data, int64_t size, uint8_t byte) {
    if (!data || size <= 0) return -1;
    uint8_t previous = data[size - 1];
    data[size - 1] = byte;
    return previous;
}
