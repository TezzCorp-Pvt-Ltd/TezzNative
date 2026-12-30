// Windows benchmark provider only. No software rasterizer or desktop window.
#define WIN32_LEAN_AND_MEAN
#include <d3d11.h>
#include <d3dcompiler.h>
#include <dxgi1_2.h>
#include <wrl/client.h>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <vector>

using Microsoft::WRL::ComPtr;
using Clock = std::chrono::steady_clock;
struct Lens {
    UINT width, height, dark, pad;
};
static_assert(sizeof(Lens) == 16);
struct Rect {
    int left, top, right, bottom;
    UINT color, opacity, pad[2];
};
static_assert(sizeof(Rect) == 32);
constexpr Rect scene[] = {
    {-7, 43, 1073, 851, 0xa8d8ff, 113},
    {791, 11, 1432, 250, 0x1281fd, 172},
    {61, 127, 1062, 130, 0xf0f3ff, 255},
};

constexpr char source[] = R"(
struct Rect { int4 bounds; uint4 paint; };
cbuffer Scene : register(b0) { Rect items[3]; }
RWStructuredBuffer<uint> outputPixels : register(u0);
uint3 rgb(uint c) { return uint3(c >> 16, (c >> 8) & 255, c & 255); }

[numthreads(8, 8, 1)]
void main(uint3 tid : SV_DispatchThreadID) {
    if (tid.x >= 1366 || tid.y >= 768) return;
    uint3 result = rgb(0x142b39);
    int2 pos = int2(tid.xy);
    [unroll] for (int i = 0; i < 3; ++i) {
        Rect r = items[i];
        if (all(pos >= r.bounds.xy) && all(pos < r.bounds.zw)) {
            uint a = r.paint.y;
            result = (result * (255u-a) + rgb(r.paint.x) * a + 127u) / 255u;
        }
    }
    outputPixels[tid.y*1366u+tid.x] = (result.x<<16) | (result.y<<8) | result.z;
}
)";

static void check(HRESULT hr, const char* call) {
    if (FAILED(hr)) {
        std::cerr << call << " failed, HRESULT 0x" << std::hex << hr << "\n";
        throw hr;
    }
}
#define CHECK(expr) check((expr), #expr)

int main(int argc, char** argv) try {
    const bool save = argc == 3 && !std::strcmp(argv[1], "--glass-readback");
    const bool glass = save || (argc == 3 && !std::strcmp(argv[1], "--glass"));
    if (argc != 1 && (!glass || (std::strcmp(argv[2],"1366") && std::strcmp(argv[2],"1920"))))
        return 1;
    const bool hd = glass && !std::strcmp(argv[2],"1920");
    const UINT width = hd ? 1920 : 1366, height = hd ? 1080 : 768;
    const UINT bytes = width * height * sizeof(uint32_t);
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
        &level, 1, D3D11_SDK_VERSION, &device, nullptr, &context);
    if (hr == DXGI_ERROR_UNSUPPORTED || hr == DXGI_ERROR_NOT_FOUND) return 77;
    CHECK(hr);
    ComPtr<IDXGIDevice> dx;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIAdapter1> adapter1;
    DXGI_ADAPTER_DESC1 desc{};
    CHECK(device.As(&dx));
    CHECK(dx->GetAdapter(&adapter));
    CHECK(adapter.As(&adapter1));
    CHECK(adapter1->GetDesc1(&desc));
    if (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) return 77;
    char name[512]{};
    if (!WideCharToMultiByte(CP_UTF8, 0, desc.Description, -1, name, sizeof(name),
                             nullptr, nullptr)) return 1;

    ComPtr<ID3DBlob> bytecode, error;
    hr = glass
        ? D3DCompileFromFile(L"glass.hlsl", nullptr, nullptr, "main", "cs_5_0",
                             D3DCOMPILE_ENABLE_STRICTNESS, 0, &bytecode, &error)
        : D3DCompile(source, sizeof(source)-1, nullptr, nullptr, nullptr, "main",
                     "cs_5_0", D3DCOMPILE_ENABLE_STRICTNESS, 0, &bytecode, &error);
    if (FAILED(hr) && error) std::cerr << static_cast<char*>(error->GetBufferPointer());
    CHECK(hr);
    ComPtr<ID3D11ComputeShader> shader;
    CHECK(device->CreateComputeShader(bytecode->GetBufferPointer(),
                                     bytecode->GetBufferSize(), nullptr, &shader));
    ComPtr<ID3D11Buffer> params, pixels, staging;
    D3D11_BUFFER_DESC buffer{};
    const UINT paramBytes = glass ? sizeof(Lens) : sizeof(scene);
    buffer.ByteWidth = paramBytes;
    buffer.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    CHECK(device->CreateBuffer(&buffer, nullptr, &params));
    buffer.ByteWidth = bytes;
    buffer.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    buffer.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;
    buffer.StructureByteStride = sizeof(uint32_t);
    CHECK(device->CreateBuffer(&buffer, nullptr, &pixels));
    D3D11_UNORDERED_ACCESS_VIEW_DESC view{};
    view.ViewDimension = D3D11_UAV_DIMENSION_BUFFER;
    view.Buffer.NumElements = width*height;
    ComPtr<ID3D11UnorderedAccessView> uav;
    CHECK(device->CreateUnorderedAccessView(pixels.Get(), &view, &uav));
    ComPtr<ID3D11Buffer> input;
    ComPtr<ID3D11ShaderResourceView> srv;
    std::vector<uint32_t> sources;
    const UINT frames = glass ? 2 : 1;
    const UINT count = width * height;
    if (glass) {
        buffer.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        CHECK(device->CreateBuffer(&buffer, nullptr, &input));
        D3D11_SHADER_RESOURCE_VIEW_DESC v{};
        v.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
        v.Buffer.NumElements = count;
        CHECK(device->CreateShaderResourceView(input.Get(), &v, &srv));
        context->CSSetShaderResources(0, 1, srv.GetAddressOf());
        std::ifstream f("sources.xrgb", std::ios::binary);
        sources.resize(frames * count);
        if (!f.read(reinterpret_cast<char*>(sources.data()), frames*bytes) || f.peek() != EOF) {
            std::cerr << "Wrong backdrop size\n";
            return 1;
        }
    }
    buffer = {};
    buffer.ByteWidth = bytes;
    buffer.Usage = D3D11_USAGE_STAGING;
    buffer.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    CHECK(device->CreateBuffer(&buffer, nullptr, &staging));
    context->CSSetShader(shader.Get(), nullptr, 0);
    context->CSSetConstantBuffers(0, 1, params.GetAddressOf());
    context->CSSetUnorderedAccessViews(0, 1, uav.GetAddressOf(), nullptr);

    std::ifstream file(glass ? "expected.xrgb" : "frame.xrgb", std::ios::binary);
    std::vector<uint32_t> cpu(frames*count);
    if (!file.read(reinterpret_cast<char*>(cpu.data()), frames*bytes) || file.peek() != EOF) {
        std::cerr << "Wrong reference size\n";
        return 1;
    }
    std::cout << name << '\n' << desc.VendorId << ' ' << desc.DeviceId << ' '
              << desc.DedicatedVideoMemory << ' ' << desc.SharedSystemMemory << ' '
              << (glass ? 3 : 2)*bytes+paramBytes << '\n';
    const UINT group = glass ? 16 : 8;
    std::ofstream readback;
    if (save) readback.open("gpu.xrgb", std::ios::binary);
    for (UINT trial=0; trial<12+frames; ++trial) {
        const UINT offset = (trial % frames) * count;
        const Lens lens{width, height, offset ? 0u : 1u, 0};
        const auto begin = Clock::now();
        if (glass) {
            context->UpdateSubresource(input.Get(), 0, nullptr, sources.data()+offset, 0, 0);
            context->UpdateSubresource(params.Get(), 0, nullptr, &lens, 0, 0);
        } else {
            context->UpdateSubresource(params.Get(), 0, nullptr, scene, 0, 0);
        }
        context->Dispatch((width+group-1)/group, (height+group-1)/group, 1);
        context->CopyResource(staging.Get(), pixels.Get());
        D3D11_MAPPED_SUBRESOURCE map{};
        CHECK(context->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &map));
        const auto ready = Clock::now();
        auto gpu = static_cast<const uint32_t*>(map.pData);
        bool equal = std::memcmp(gpu, cpu.data()+offset, bytes) == 0;
        if (!equal) {
            for (UINT i=0; i<count; ++i) {
                if (gpu[i] == cpu[offset+i]) continue;
                std::cerr << "Trial " << trial << " mismatch at " << i%width << ","
                          << i/width << " CPU " << cpu[offset+i] << " GPU " << gpu[i] << '\n';
                break;
            }
        }
        // Persist only the two validated warmup surfaces, outside timing.
        if (save && trial < frames && equal)
            readback.write(reinterpret_cast<const char*>(map.pData), bytes);
        context->Unmap(staging.Get(), 0);
        if (!equal) return 2;
        if (save && !readback) return 1;
        if (trial >= frames) std::cout << std::chrono::duration_cast<std::chrono::nanoseconds>(
            ready-begin).count() << '\n';
    }
    if (save) {
        readback.close();
        if (!readback) return 1;
    }
    return 0;
} catch (HRESULT) {
    return 1;
}
