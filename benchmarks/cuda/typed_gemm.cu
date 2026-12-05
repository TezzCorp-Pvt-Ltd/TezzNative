#include <windows.h>
#include <cuda_bf16.h>
#include <cuda_fp16.h>
#include <cuda_runtime_api.h>
#include <cublas_v2.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "tensor_core.h"

using Gemm = int64_t (*)(int64_t,int64_t,int64_t,int64_t,int64_t,int64_t,
                         int64_t,int64_t,int64_t,int64_t,int64_t,int64_t);
using StridedGemm = int64_t (*)(int64_t,int64_t,int64_t,int64_t,int64_t);
using F32Gemm = int64_t (*)(int64_t,int64_t,int64_t,int64_t,int64_t,int64_t,double,double);

static void gpu(cudaError_t status) {
    if (status != cudaSuccess) {
        std::fprintf(stderr, "CUDA: %s\n", cudaGetErrorString(status));
        std::exit(1);
    }
}

static void blas(cublasStatus_t status) {
    if (status != CUBLAS_STATUS_SUCCESS) {
        std::fprintf(stderr, "cuBLAS status %d\n", int(status));
        std::exit(1);
    }
}

struct Measurement {
    double wall_ms;
    double stream_ms;
};

template<class Operation>
static Measurement measure(Operation run, int repetitions, cudaEvent_t start, cudaEvent_t stop) {
    gpu(cudaDeviceSynchronize());
    auto begin = std::chrono::steady_clock::now();
    gpu(cudaEventRecord(start));
    for (int iteration = 0; iteration < repetitions; ++iteration) run();
    gpu(cudaEventRecord(stop));
    gpu(cudaEventSynchronize(stop));
    auto end = std::chrono::steady_clock::now();
    float stream_time;
    gpu(cudaEventElapsedTime(&stream_time, start, stop));
    return {std::chrono::duration<double, std::milli>(end - begin).count()/repetitions,
            double(stream_time)/repetitions};
}

static double median(std::vector<double> values) {
    std::sort(values.begin(), values.end());
    return values[values.size()/2];
}

static void compare_transposed(HMODULE baseline, HMODULE optimized, cublasHandle_t handle,
                               int m, int k, int n, int mode) {
    const bool ta = mode == TN_TENSOR_GEMM_WEIGHT_GRAD, tb = mode == TN_TENSOR_GEMM_INPUT_GRAD;
    const char* symbol = ta ? "tz_gpu_gemm_tn_f32" : tb ? "tz_gpu_gemm_nt_f32" : "tz_gpu_gemm_f32";
    const char* orientation = ta ? "TN" : tb ? "NT" : "NN";
    F32Gemm entry[] = {reinterpret_cast<F32Gemm>(GetProcAddress(baseline,symbol)),
                       reinterpret_cast<F32Gemm>(GetProcAddress(optimized,symbol))};
    if (!entry[0] || !entry[1]) std::exit(7);
    const size_t count_a = size_t(m)*k, count_b = size_t(k)*n, count_c = size_t(m)*n;
    std::vector<float> host_a(count_a), host_b(count_b), seed(count_c), values(count_c);
    for (size_t i = 0; i < count_a; ++i) host_a[i] = float(int((i*17+i/11)%31)-15)/32;
    for (size_t i = 0; i < count_b; ++i) host_b[i] = float(int((i*13+i/17)%29)-14)/32;
    for (size_t i = 0; i < count_c; ++i) seed[i] = float(int(i%13)-6)/16;
    float *a, *b, *output[3];
    gpu(cudaMalloc(&a,count_a*sizeof(float)));
    gpu(cudaMalloc(&b,count_b*sizeof(float)));
    gpu(cudaMemcpy(a,host_a.data(),count_a*sizeof(float),cudaMemcpyHostToDevice));
    gpu(cudaMemcpy(b,host_b.data(),count_b*sizeof(float),cudaMemcpyHostToDevice));
    for (float*& ptr : output) {
        gpu(cudaMalloc(&ptr,count_c*sizeof(float)));
        gpu(cudaMemcpy(ptr,seed.data(),count_c*sizeof(float),cudaMemcpyHostToDevice));
    }
    const float alpha=0.75f, beta=0.5f;
    auto run = [&](int lane) {
        if (lane < 2) {
            if (entry[lane](intptr_t(a),intptr_t(b),intptr_t(output[lane]),m,k,n,alpha,beta)!=0)
                std::exit(2);
        } else {
            // cuBLAS sees C as column-major C^T, so swap the operands.
            blas(cublasGemmEx(handle,tb ? CUBLAS_OP_T : CUBLAS_OP_N,ta ? CUBLAS_OP_T : CUBLAS_OP_N,
                n,m,k,&alpha,b,CUDA_R_32F,tb ? k : n,a,CUDA_R_32F,ta ? m : k,&beta,
                output[lane],CUDA_R_32F,n,CUBLAS_COMPUTE_32F,CUBLAS_GEMM_DEFAULT));
        }
    };
    std::vector<float> reference(count_c);
    for (int lane : {2,0,1}) {
        run(lane);
        gpu(cudaMemcpy(values.data(),output[lane],count_c*sizeof(float),cudaMemcpyDeviceToHost));
        if (lane == 2) reference = values;
        for (size_t i=0; i<count_c; ++i) {
            if (!std::isfinite(values[i]) || std::abs(values[i]-reference[i])>0.00002f) std::exit(3);
        }
        for (int row : {0,m/3,m-1}) {
            for (int col : {0,n/3,n-1}) {
                double expected=0;
                for (int inner=0; inner<k; ++inner) {
                    expected+=double(host_a[ta ? inner*m+row : row*k+inner])*
                        host_b[tb ? col*k+inner : inner*n+col];
                }
                if (std::abs(values[row*n+col]-alpha*expected-beta*seed[row*n+col])>0.00002)
                    std::exit(4);
            }
        }
        for(int warm=0;warm<8;warm++) run(lane);
    }
    cudaEvent_t start, stop;
    gpu(cudaEventCreate(&start));
    gpu(cudaEventCreate(&stop));
    const int repetitions=m>=512 ? 48 : 128;
    const char* names[]={"baseline","optimized","cublas"};
    std::vector<double> wall[3], stream[3];
    for (int trial=0;trial<9;++trial) {
        for (int index=0;index<3;++index) {
            int lane=(trial+index)%3;
            const Measurement sample=measure([&] {run(lane);},repetitions,start,stop);
            wall[lane].push_back(sample.wall_ms*1000);
            stream[lane].push_back(sample.stream_ms*1000);
            std::printf("sample,%s,%d,%d,%d,%s,%d,%.3f,%.3f\n",
                orientation,m,k,n,names[lane],trial+1,sample.wall_ms*1000,sample.stream_ms*1000);
        }
    }
    for(int lane=0;lane<3;++lane)
        std::printf("median,%s,%d,%d,%d,%s,0,%.3f,%.3f\n",
            orientation,m,k,n,names[lane],median(wall[lane]),median(stream[lane]));
    gpu(cudaEventDestroy(start));
    gpu(cudaEventDestroy(stop));
    for (float* ptr : output) gpu(cudaFree(ptr));
    gpu(cudaFree(a));
    gpu(cudaFree(b));
}

static void compare(Gemm tezz, cublasHandle_t handle, int n, int repetitions) {
    const size_t count = n*n;
    std::vector<__half> a_host(count), b_host(count);
    for (size_t i = 0; i < count; ++i) {
        a_host[i] = __float2half(float(int((i*17 + i/n*11)%31)-15)/16.0f);
        b_host[i] = __float2half(float(int((i*11 + i/n*7)%29)-14)/16.0f);
    }
    __half *a, *b;
    float *tezz_result, *blas_result;
    gpu(cudaMalloc(&a, count*sizeof(*a)));
    gpu(cudaMalloc(&b, count*sizeof(*b)));
    gpu(cudaMalloc(&tezz_result, count*sizeof(*tezz_result)));
    gpu(cudaMalloc(&blas_result, count*sizeof(*blas_result)));
    gpu(cudaMemcpy(a, a_host.data(), count*sizeof(*a), cudaMemcpyHostToDevice));
    gpu(cudaMemcpy(b, b_host.data(), count*sizeof(*b), cudaMemcpyHostToDevice));

    auto run_tezz = [&] {
        if (tezz(intptr_t(a), intptr_t(b), intptr_t(tezz_result), 0, n,n,n,
                 TN_TENSOR_F16,TN_TENSOR_F16,TN_TENSOR_F32,0,TN_TENSOR_GEMM_FORWARD) != 0) {
            std::fprintf(stderr, "TezzNative GEMM failed\n");
            std::exit(2);
        }
    };
    auto run_blas = [&] {
        const float alpha = 1.0f, beta = 0.0f;
        blas(cublasGemmEx(handle, CUBLAS_OP_N, CUBLAS_OP_N, n,n,n,
              &alpha, b, CUDA_R_16F,n, a, CUDA_R_16F,n, &beta,
              blas_result, CUDA_R_32F,n, CUBLAS_COMPUTE_32F, CUBLAS_GEMM_DEFAULT));
    };
    for (int i = 0; i < 12; ++i) { run_tezz(); run_blas(); }
    gpu(cudaDeviceSynchronize());

    std::vector<float> left(count), right(count);
    gpu(cudaMemcpy(left.data(), tezz_result, count*sizeof(float), cudaMemcpyDeviceToHost));
    gpu(cudaMemcpy(right.data(), blas_result, count*sizeof(float), cudaMemcpyDeviceToHost));
    double max_difference = 0;
    for (size_t i = 0; i < count; ++i) {
        if (!std::isfinite(left[i]) || !std::isfinite(right[i])) std::exit(3);
        max_difference = std::max(max_difference, std::abs(double(left[i])-right[i]));
    }
    double max_reference_error = 0;
    for (int row : {0,n/3,n-1}) {
        for (int col : {0,n/3,n-1}) {
            double expected = 0;
            for (int k = 0; k < n; ++k)
                expected += double(__half2float(a_host[row*n+k]))*__half2float(b_host[k*n+col]);
            max_reference_error = std::max(max_reference_error, std::abs(expected-left[row*n+col]));
            max_reference_error = std::max(max_reference_error, std::abs(expected-right[row*n+col]));
        }
    }
    if (max_difference > 0.001 || max_reference_error > 0.001) std::exit(4);

    cudaEvent_t start, stop;
    gpu(cudaEventCreate(&start));
    gpu(cudaEventCreate(&stop));
    std::vector<double> tezz_wall, blas_wall, tezz_stream, blas_stream;
    for (int sample = 0; sample < 7; ++sample) {
        Measurement left_time, right_time;
        if (sample%2 == 0) {
            left_time = measure(run_tezz, repetitions, start, stop);
            right_time = measure(run_blas, repetitions, start, stop);
        } else {
            right_time = measure(run_blas, repetitions, start, stop);
            left_time = measure(run_tezz, repetitions, start, stop);
        }
        tezz_wall.push_back(left_time.wall_ms);
        blas_wall.push_back(right_time.wall_ms);
        tezz_stream.push_back(left_time.stream_ms);
        blas_stream.push_back(right_time.stream_ms);
    }
    std::printf("%d,%d,%.6f,%.6f,%.6f,%.6f,%.9g,%.9g\n", n,repetitions,
        median(tezz_wall),median(blas_wall),median(tezz_stream),median(blas_stream),
        max_difference,max_reference_error);
    gpu(cudaEventDestroy(start));
    gpu(cudaEventDestroy(stop));
    gpu(cudaFree(a)); gpu(cudaFree(b));
    gpu(cudaFree(tezz_result)); gpu(cudaFree(blas_result));
}

static void verify_bfloat16_rectangle(Gemm tezz, StridedGemm strided) {
    const int rows=512, inner=640, cols=768;
    std::vector<__nv_bfloat16> host_a(rows*inner), host_b(inner*cols);
    for(size_t i=0;i<host_a.size();i++) host_a[i]=__float2bfloat16(float(int(i%17)-8)/16.0f);
    for(size_t i=0;i<host_b.size();i++) host_b[i]=__float2bfloat16(float(int(i%19)-9)/16.0f);
    const int padded_inner = inner + 16;
    std::vector<__nv_bfloat16> padded_a(rows*padded_inner);
    for(int row=0;row<rows;++row)
        std::copy_n(host_a.data()+row*inner,inner,padded_a.data()+row*padded_inner);
    __nv_bfloat16 *a,*b,*padded;
    float *out;
    gpu(cudaMalloc(&a,host_a.size()*sizeof(*a)));
    gpu(cudaMalloc(&b,host_b.size()*sizeof(*b)));
    gpu(cudaMalloc(&padded,padded_a.size()*sizeof(*padded)));
    gpu(cudaMalloc(&out,rows*cols*sizeof(*out)));
    gpu(cudaMemcpy(a,host_a.data(),host_a.size()*sizeof(*a),cudaMemcpyHostToDevice));
    gpu(cudaMemcpy(b,host_b.data(),host_b.size()*sizeof(*b),cudaMemcpyHostToDevice));
    gpu(cudaMemcpy(padded,padded_a.data(),padded_a.size()*sizeof(*padded),cudaMemcpyHostToDevice));
    if(tezz(intptr_t(a),intptr_t(b),intptr_t(out),0,rows,inner,cols,
            TN_TENSOR_BF16,TN_TENSOR_BF16,TN_TENSOR_F32,0,TN_TENSOR_GEMM_FORWARD)!=0) std::exit(8);
    std::vector<float> values(rows*cols);
    gpu(cudaMemcpy(values.data(),out,values.size()*sizeof(*out),cudaMemcpyDeviceToHost));
    for(int row : {0,rows/3,rows-1}){
        for(int col : {0,cols/3,cols-1}){
            double expected=0;
            for(int i=0;i<inner;i++){
                expected+=double(__bfloat162float(host_a[row*inner+i]))*__bfloat162float(host_b[i*cols+col]);
            }
            if(!std::isfinite(values[row*cols+col]) || std::abs(expected-values[row*cols+col])>0.001) std::exit(9);
        }
    }
    long long plan[TN_GEMM_PLAN_SIZE] = {
        rows,inner,cols,TN_TENSOR_BF16,TN_TENSOR_BF16,TN_TENSOR_F32,0,
        TN_TENSOR_GEMM_FORWARD,inner,1,cols,1,1
    };
    std::vector<float> strided_values(values.size());
    for(int stride : {inner,padded_inner}) {
        plan[TN_GEMM_A_ROW] = stride;
        gpu(cudaMemset(out,0,values.size()*sizeof(*out)));
        if(strided(intptr_t(stride==inner ? a : padded),intptr_t(b),intptr_t(out),0,intptr_t(plan))!=0)
            std::exit(10);
        gpu(cudaMemcpy(strided_values.data(),out,values.size()*sizeof(*out),cudaMemcpyDeviceToHost));
        if(values!=strided_values) std::exit(11);
    }
    gpu(cudaFree(a)); gpu(cudaFree(b)); gpu(cudaFree(padded)); gpu(cudaFree(out));
    std::puts("BF16 rectangular, contiguous-stride, and padded-stride reference checks passed");
}

int main(int argc, char** argv) {
    const bool backward = argc == 4 && std::strcmp(argv[1],"--backward") == 0;
    if (!backward && argc != 2) return 5;
    constexpr DWORD load_flags=LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS;
    HMODULE module = LoadLibraryExA(argv[backward ? 2 : 1], nullptr, load_flags);
    if (!module) return 6;
    gpu(cudaSetDevice(0));
    cudaDeviceProp properties;
    gpu(cudaGetDeviceProperties(&properties, 0));
    cublasHandle_t handle;
    blas(cublasCreate(&handle));
    int cublas_version;
    blas(cublasGetVersion(handle, &cublas_version));
    std::printf("GPU=%s, SM=%d.%d, cuBLAS=%d\n", properties.name, properties.major, properties.minor, cublas_version);
    if (backward) {
        HMODULE optimized=LoadLibraryExA(argv[3],nullptr,load_flags);
        if (!optimized || optimized==module) return 6;
        std::puts("stat,orientation,m,k,n,lane,trial,wall_us,event_us");
        compare_transposed(module,optimized,handle,384,512,512,TN_TENSOR_GEMM_FORWARD);
        for (int mode : {TN_TENSOR_GEMM_INPUT_GRAD,TN_TENSOR_GEMM_WEIGHT_GRAD}) {
            compare_transposed(module,optimized,handle,9,27,67,mode);
            compare_transposed(module,optimized,handle,33,64,131,mode);
            compare_transposed(module,optimized,handle,128,128,256,mode);
            compare_transposed(module,optimized,handle,384,64,512,mode);
            compare_transposed(module,optimized,handle,384,512,512,mode);
            compare_transposed(module,optimized,handle,1024,1024,1024,mode);
        }
        blas(cublasDestroy(handle));
        return 0;
    }
    Gemm tezz = reinterpret_cast<Gemm>(GetProcAddress(module, "tz_gpu_typed_gemm_f32_family"));
    StridedGemm strided = reinterpret_cast<StridedGemm>(GetProcAddress(module, "tz_gpu_typed_gemm_strided"));
    if (!tezz || !strided) return 7;
    std::puts("n,repetitions,tezz_wall_ms,cublas_wall_ms,tezz_stream_ms,cublas_stream_ms,max_output_difference,max_sample_reference_error");
    compare(tezz,handle,256,128);
    compare(tezz,handle,512,80);
    compare(tezz,handle,1024,40);
    if(properties.major>=8) verify_bfloat16_rectangle(tezz,strided);
    blas(cublasDestroy(handle));
    // Compiler and runtime processes retain the CUDA module until exit.
}
