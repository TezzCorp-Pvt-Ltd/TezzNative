#include "link.h"
#include <stdio.h>

static double (*saved)(double);
static unsigned calls;
static LinkPacket (*transform)(LinkPacket);
int64_t link_install(LinkPacket (*callback)(LinkPacket)) {
    transform = callback;
    return 37;
}

LinkPacket link_modify(LinkPacket packet, double factor, double (*callback)(double)) {
    saved = callback;
    packet.score = callback(packet.score * factor);
    packet.counts[1] += 5;
    packet.tag++;
    if (packet.bytes) packet.bytes[0]++;
    calls++;
    return packet;
}

float link_next(float value) { return value + 1.0f; }
uint64_t link_bits(uint64_t value) { return value ^ UINT64_C(0x8000000000000000); }
void link_store(int32_t *value, int32_t number) { *value = number; }

int main(void) {
    uint8_t byte = 9;
    LinkPacket input = { 7, &byte, { 1, -2, 3 }, 1.25 };
    LinkPacket output = link_roundtrip(input);
    if (output.tag != 9 || output.counts[1] != 8 || output.score != 3.75) return 1;
    if (output.bytes != &byte || byte != 11 || output.counts[0] != 1 || output.counts[2] != 3) return 2;
    if (input.tag != 7 || input.counts[1] != -2 || input.score != 1.25) return 3;
    if (calls != 2 || !saved || saved(-3.25) != -6.5) return 4;
    if (link_scalars(UINT64_MAX) != INT64_MAX || link_scalars(0) != (UINT64_C(1) << 63)) return 5;
    if (link_register() != 37 || !transform) return 7;
    LinkPacket transformed = transform(input);
    if (transformed.counts[2] != 12 || transformed.score != 1.5 ||
        transformed.bytes != &byte || input.counts[2] != 3) return 8;
    input.bytes = NULL;
    if (transform(input).bytes != NULL) return 9;
    output = link_roundtrip(input);
    if (output.bytes || calls != 4 || saved(21.0) != 42.0) return 6;
    puts("PASS C to TezzNative to C records, scalar conversions and retained scalar and record callbacks");
    return 0;
}
