#include "records.h"
#include <stddef.h>
#include <stdio.h>

_Static_assert(sizeof(Point) == 8, "Point size");
_Static_assert(offsetof(Packet, data) == sizeof(void *), "natural pointer alignment");
_Static_assert(offsetof(Packet, length) == 2 * sizeof(void *), "host pointer width");
_Static_assert(offsetof(Packet, coords) == 2 * sizeof(void *) + 4, "nested record offset");

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "line %d: %s\n", __LINE__, #expr); return 1; } } while (0)

int main(void) {
    uint8_t bytes[] = {1, 0, 254};
    Packet p = {255, bytes, 3, {{1, -2}, {-7, 4}}, {0, 42, 65535}, -1.25, true};
    Point delta = {4, -3};
    Point q = move_point(p.coords[0], 5);
    CHECK(q.x == 6 && q.y == -7);
    Packet r = transform_packet(p, delta, -2.0);
    CHECK(p.coords[0].x == 1 && p.coords[1].y == 4);
    CHECK(p.samples[1] == 42 && p.enabled && p.gain == -1.25);
    CHECK(r.tag == 255 && r.data == bytes && r.length == 3);
    CHECK(r.coords[0].x == 5 && r.coords[0].y == -6);
    CHECK(r.coords[1].x == -10 && r.coords[1].y == 7);
    CHECK(r.samples[0] == 0 && r.samples[1] == 65535 && r.samples[2] == 65535);
    CHECK(r.gain == 2.5 && !r.enabled);
    CHECK(read_last(r) == 254 && packet_pointer(r) == bytes);
    r.data = NULL;
    CHECK(read_last(r) == -1 && packet_pointer(r) == NULL);
    r = transform_packet(r, delta, 0.5);
    CHECK(r.data == NULL && r.gain == 1.25 && r.enabled);
    printf("PASS by value, %zu-bit pointers, Packet size %zu\n", 8 * sizeof(void *), sizeof(Packet));
    return 0;
}
