// Independent, windowless Windows hardware fixture. Only HARDWARE devices
// qualify. Results are read back through a bounded event query per operation.
#include <d3d11.h>
#include <d3dcompiler.h>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

using Clock = std::chrono::steady_clock;
using Pixel = uint32_t;
constexpr UINT W = 128, H = 96;

#define CHECK(expr) do { HRESULT hr_ = (expr); if (FAILED(hr_)) { \
    std::fprintf(stderr, "D3D failure line %d, HRESULT %lx\n", __LINE__, hr_); \
    std::exit(2); } } while (0)

template<class T> struct Object {
    T* p = nullptr;
    Object() = default;
    Object(const Object&) = delete;
    Object& operator=(const Object&) = delete;
    ~Object() { if (p) p->Release(); }
    T* operator->() const { return p; }
};

static const char shader[] = R"shader(
Texture2D<uint> inputImage : register(t0);
RWTexture2D<uint> target : register(u0);
[numthreads(8,8,1)]
void overlay(uint3 tid : SV_DispatchThreadID) {
    uint2 xy = tid.xy + uint2(21,43);
    uint s = inputImage[tid.xy], d = target[xy];
    uint alpha = s >> 24;
    uint3 shifts = uint3(16,8,0);
    uint3 rgb = (((s >> shifts) & 255) * alpha +
                 ((d >> shifts) & 255) * (255-alpha) + 127) / 255;
    target[xy] = (rgb.r << 16) | (rgb.g << 8) | rgb.b;
}
int sample8(uint n) {
    return int(inputImage[uint2(n%128,n/128)]);
}
[numthreads(8,8,1)]
void convert(uint3 tid : SV_DispatchThreadID) {
    uint index = 12288 + (tid.y/2)*64 + tid.x/2;
    int c = 298*(sample8(tid.y*128+tid.x)-16)+128;
    int d = sample8(index)-128, e = sample8(index+3072)-128;
    int3 rgb = clamp(int3(c+409*e,c-100*d-208*e,c+516*d)>>8,0,255);
    target[tid.xy] = (rgb.r << 16) | (rgb.g << 8) | rgb.b;
}
struct Vertex { float4 pos : SV_POSITION; nointerpolation uint rgb : COLOR; };
Vertex vertex(uint i : SV_VertexID) {
    const float2 points[6] = {float2(9,5),float2(101,83),float2(11,80),
                              float2(23,91),float2(39,10),float2(124,32)};
    Vertex v;
    v.pos = float4(points[i]*float2(2.0/128,-2.0/96)+float2(-1,1),i<3?0.25:0.5,1);
    v.rgb = i<3 ? 0x37EABC : 0xD47809;
    return v;
}
uint pixel(Vertex v) : SV_TARGET { return v.rgb; }
)shader";

static void compile(Object<ID3DBlob>& out, const char* entry, const char* stage) {
    Object<ID3DBlob> errors;
    HRESULT hr = D3DCompile(shader,sizeof(shader)-1,"t8",nullptr,nullptr,entry,stage,
                            D3DCOMPILE_ENABLE_STRICTNESS,0,&out.p,&errors.p);
    if (errors.p) std::fwrite(errors->GetBufferPointer(),1,errors->GetBufferSize(),stderr);
    CHECK(hr);
}

int main() {
    Object<ID3D11Device> device;
    Object<ID3D11DeviceContext> ctx;
    D3D_FEATURE_LEVEL level{};
    HRESULT init = D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,
        nullptr,0,D3D11_SDK_VERSION,&device.p,&level,&ctx.p);
    if (FAILED(init) || level < D3D_FEATURE_LEVEL_11_0) {
        std::printf("unavailable %lx %x\n",init,level);
        return 77;
    }
    Object<IDXGIDevice> dxgi;
    Object<IDXGIAdapter> adapter;
    CHECK(device->QueryInterface(__uuidof(IDXGIDevice),reinterpret_cast<void**>(&dxgi.p)));
    CHECK(dxgi->GetAdapter(&adapter.p));
    DXGI_ADAPTER_DESC desc{};
    CHECK(adapter->GetDesc(&desc));
    std::printf("adapter %04x %04x %x\n",desc.VendorId,desc.DeviceId,level);

    D3D11_TEXTURE2D_DESC spec{};
    spec.Width = W; spec.Height = H; spec.MipLevels = 1; spec.ArraySize = 1;
    spec.Format = DXGI_FORMAT_R32_UINT; spec.SampleDesc.Count = 1;
    spec.BindFlags = D3D11_BIND_UNORDERED_ACCESS | D3D11_BIND_RENDER_TARGET;
    Object<ID3D11Texture2D> out, readback, depth;
    CHECK(device->CreateTexture2D(&spec,nullptr,&out.p));
    Object<ID3D11UnorderedAccessView> uav;
    Object<ID3D11RenderTargetView> rtv;
    CHECK(device->CreateUnorderedAccessView(out.p,nullptr,&uav.p));
    CHECK(device->CreateRenderTargetView(out.p,nullptr,&rtv.p));
    auto z = spec;
    z.BindFlags = D3D11_BIND_DEPTH_STENCIL; z.Format = DXGI_FORMAT_D32_FLOAT;
    CHECK(device->CreateTexture2D(&z,nullptr,&depth.p));
    Object<ID3D11DepthStencilView> dsv;
    CHECK(device->CreateDepthStencilView(depth.p,nullptr,&dsv.p));
    auto staging = spec;
    staging.Usage = D3D11_USAGE_STAGING; staging.BindFlags = 0;
    staging.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    CHECK(device->CreateTexture2D(&staging,nullptr,&readback.p));
    Object<ID3D11Query> fence;
    D3D11_QUERY_DESC query{D3D11_QUERY_EVENT,0};
    CHECK(device->CreateQuery(&query,&fence.p));

    const char* names[] = {"copy","cursor","triangles","video"};
    const std::vector<Pixel> background(W*H,0x173451);
    for (int i=0;i<4;i++) {
        ctx->ClearState();
        ctx->UpdateSubresource(out.p,0,nullptr,background.data(),4*W,0);
        Object<ID3D11Texture2D> src;
        Object<ID3D11ShaderResourceView> srv;
        Object<ID3D11ComputeShader> cs;
        if (i!=2) {
            auto shape = spec;
            shape.Width = i==1 ? 16 : W;
            shape.Height = i==1 ? 16 : i==3 ? H*3/2 : H;
            shape.BindFlags = D3D11_BIND_SHADER_RESOURCE;
            std::vector<Pixel> data(shape.Width*shape.Height);
            for (UINT k=0;k<data.size();k++) {
                if (i==0) data[k]=(0x654321+k*13579)&0xffffff;
                if (i==1) data[k]=(k<<24)|((k*9867)&0xffffff);
                if (i==3) data[k]=(k*53+k/127+7)&255;
            }
            D3D11_SUBRESOURCE_DATA upload{data.data(),shape.Width*4,0};
            CHECK(device->CreateTexture2D(&shape,&upload,&src.p));
            if (i!=0) {
                Object<ID3DBlob> blob;
                compile(blob,i==1 ? "overlay" : "convert","cs_5_0");
                CHECK(device->CreateComputeShader(blob->GetBufferPointer(),blob->GetBufferSize(),nullptr,&cs.p));
                CHECK(device->CreateShaderResourceView(src.p,nullptr,&srv.p));
                ctx->CSSetShader(cs.p,nullptr,0);
                ctx->CSSetShaderResources(0,1,&srv.p);
                ctx->CSSetUnorderedAccessViews(0,1,&uav.p,nullptr);
            }
        } else {
            Object<ID3DBlob> v, p;
            compile(v,"vertex","vs_5_0"); compile(p,"pixel","ps_5_0");
            Object<ID3D11VertexShader> vs;
            Object<ID3D11PixelShader> ps;
            CHECK(device->CreateVertexShader(v->GetBufferPointer(),v->GetBufferSize(),nullptr,&vs.p));
            CHECK(device->CreatePixelShader(p->GetBufferPointer(),p->GetBufferSize(),nullptr,&ps.p));
            ctx->VSSetShader(vs.p,nullptr,0);
            ctx->PSSetShader(ps.p,nullptr,0);
            ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            D3D11_VIEWPORT vp{0,0,float(W),float(H),0,1};
            ctx->RSSetViewports(1,&vp);
            ctx->OMSetRenderTargets(1,&rtv.p,dsv.p);
            ctx->ClearDepthStencilView(dsv.p,D3D11_CLEAR_DEPTH,1,0);
        }
        const auto start = Clock::now();
        if (i==0) {
            D3D11_BOX region{3,4,0,115,77,1};
            ctx->CopySubresourceRegion(out.p,0,12,9,0,src.p,0,&region);
        } else if (i==1) ctx->Dispatch(2,2,1);
        else if (i==2) ctx->Draw(6,0);
        else ctx->Dispatch(W/8,H/8,1);
        ctx->ClearState();
        ctx->CopyResource(readback.p,out.p);
        ctx->End(fence.p);
        ctx->Flush();
        for (;;) {
            HRESULT hr = ctx->GetData(fence.p,nullptr,0,D3D11_ASYNC_GETDATA_DONOTFLUSH);
            CHECK(hr);
            if (hr==S_OK) break;
            if (Clock::now()-start > std::chrono::seconds(3)) return 3;
            SwitchToThread();
        }
        D3D11_MAPPED_SUBRESOURCE map{};
        CHECK(ctx->Map(readback.p,0,D3D11_MAP_READ,D3D11_MAP_FLAG_DO_NOT_WAIT,&map));
        const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        std::printf("%s %lld\n",names[i],static_cast<long long>(ns));
        char file[48];
        std::snprintf(file,sizeof(file),"%s.gpu",names[i]);
        auto* stream = std::fopen(file,"wb");
        if (!stream) return 4;
        for (UINT y=0;y<H;y++) {
            auto* row = static_cast<unsigned char*>(map.pData)+y*map.RowPitch;
            if (std::fwrite(row,4,W,stream)!=W) return 5;
        }
        if (std::fclose(stream)) return 6;
        ctx->Unmap(readback.p,0);
    }
    return 0;
}
