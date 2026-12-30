// Full-window variant of gui.optics.raster. This pass resolves the lens
// against a caller-owned XRGB backdrop. No toolkit foreground or controls.
cbuffer Lens : register(b0) { uint width; uint height; uint dark; uint padding; }
StructuredBuffer<uint> backdrop : register(t0);
RWStructuredBuffer<uint> surface : register(u0);

// A group produces 16x16 results with a 7 px apron on each side.
// Preserve unrounded horizontal sums and round exactly once after both axes.
groupshared uint pixels[900];
groupshared uint3 sums[480];

uint3 unpackRgb(uint c) {
    return uint3((c >> 16) & 255u, (c >> 8) & 255u, c & 255u);
}

uint3 mixRgb(uint3 a, uint3 b, uint weight) {
    return (a * (256u - weight) + b * weight + 128u) >> 8;
}

uint sampleAt(int2 p) {
    int2 pos = clamp(p, int2(0, 0), int2(width, height) - 1);
    return backdrop[uint(pos.y) * width + uint(pos.x)];
}

// All possible distances are less than 640. Correct both directions
// around perfect squares to preserve the reference integer floor.
int cornerDistance(int2 v) {
    int n = v.x * v.x + v.y * v.y;
    int d = int(sqrt(float(n)));
    if (d*d > n) --d;
    if ((d+1)*(d+1) <= n) ++d;
    return d;
}

#ifdef KIT_MATERIAL
// The full-window kitglass._pane fixture uses light_x=52, radius=28
// and no control flags. Keep this separate from gui.optics parity.
int smoothWeight(int t) {
    t = clamp(t, 0, 256);
    return (t*t*(768-2*t)+32768) >> 16;
}

uint3 trayFinish(int2 pos, int2 size, int2 d, int depth, uint3 color) {
    if (depth >= 86) return color;
    int tx = pos.x*256/size.x;
    int t = pos.y*256/size.y;
    int spot = tx-52+t/4;
    int bounce = tx+52-267;
    int bright = smoothWeight(256-spot*spot/24);
    int reflected = smoothWeight(256-bounce*bounce/16);
    int shine = (bright*(256-t)+reflected*t)/256;
    int glint = clamp(256-depth*3,0,256);
    int border = clamp(368-depth*15,0,256);
    uint3 hue = mixRgb(unpackRgb(0xe6faff),unpackRgb(0x91dfff),uint(t));
    int reach = glint*7/256;
    int2 ray;
    if (all(d < 448)) ray = (448-d)*reach/(448-depth);
    else ray = d.x < d.y ? int2(reach,0) : int2(0,reach);
    if (tx < 128) ray.x = -ray.x;
    if (t < 128) ray.y = -ray.y;
    color = mixRgb(color,unpackRgb(sampleAt(pos+ray)),uint(glint*3/8));
    color = mixRgb(color,hue,uint(glint*(28+shine/4)/256));
    color = mixRgb(color,unpackRgb(0xffffff),uint(border*(36+shine/2)/256));
    // A TezzKit layer blends coverage over the backdrop in 255ths.
    if (depth < 8) {
        uint coverage = uint((depth+8)*16);
        color = (unpackRgb(sampleAt(pos))*(255u-coverage) + color*coverage + 127u)/255u;
    }
    return color;
}
#endif

uint3 shadeEdge(int2 pos, int2 size, int2 inset, uint3 color) {
    int2 d = inset * 16 + 8;
    int depth = min(d.x, d.y);
    int2 normal;
    if (all(d < 448)) {
        int dist = cornerDistance(448 - d);
        depth = 448 - dist;
        if (depth <= -8) return unpackRgb(sampleAt(pos));
        normal = (448 - d) * 256 / dist;
    } else {
        normal = d.x < d.y ? int2(256, 0) : int2(0, 256);
    }
    if (pos.x * 2 >= size.x) normal.x = -normal.x;
    if (pos.y * 2 >= size.y) normal.y = -normal.y;
    int reach = max(0, 144 - max(0, depth));
    if (reach > 0) {
        int2 displaced = pos + normal * 6 * reach / (144 * 256);
        color = mixRgb(color, unpackRgb(sampleAt(displaced)), uint(120 * reach / 144));
    }
    int light = 136 + (normal.x + normal.y * 2) / 9;
    if (depth < 24)
        color = mixRgb(color, unpackRgb(0xffffff), uint(light * min(16, 24-depth) / 16));
    else if (depth < 64)
        color = mixRgb(color, unpackRgb(0x092450), uint((64-depth) * (256-light) / 280));
#ifdef KIT_MATERIAL
    return trayFinish(pos, size, d, depth, color);
#else
    if (depth < 8)
        color = mixRgb(unpackRgb(sampleAt(pos)), color, uint((depth + 8) * 16));
    return color;
#endif
}

[numthreads(16,16,1)]
void main(uint3 group : SV_GroupID, uint3 id : SV_DispatchThreadID,
          uint3 local : SV_GroupThreadID, uint lane : SV_GroupIndex) {
    int2 origin = int2(group.xy)*16 - 7;
    for (uint k = lane; k < 900u; k += 256u)
        pixels[k] = sampleAt(origin + int2(k%30u, k/30u));
    GroupMemoryBarrierWithGroupSync();
    for (uint row = local.y; row < 30u; row += 16u) {
        uint3 horizontal = 0;
        [unroll] for (uint x = 0; x < 15u; ++x)
            horizontal += unpackRgb(pixels[row*30u + local.x + x]);
        sums[row*16u + local.x] = horizontal;
    }
    GroupMemoryBarrierWithGroupSync();
    // The tail lanes still had to contribute the clamped apron.
    if (id.x >= width || id.y >= height) return;
    uint3 total = 0;
    [unroll] for (uint y = 0; y < 15u; ++y)
        total += sums[lane + 16u*y];
    uint shade = 18u * id.y / height;
    uint3 color = mixRgb((total + 112u) / 225u, unpackRgb(dark ? 0x081425 : 0xf4f9ff),
                         dark ? 169u + shade : 164u - shade);
    int2 pos = int2(id.xy);
    int2 size = int2(width, height);
    int2 inset = min(pos, size - pos - 1);
    if (any(inset < 9) || all(inset < 28))
        color = shadeEdge(pos, size, inset, color);
    surface[id.y * width + id.x] = (color.x << 16) | (color.y << 8) | color.z;
}
