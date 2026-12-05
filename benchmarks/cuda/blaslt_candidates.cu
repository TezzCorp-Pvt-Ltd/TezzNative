// Benchmark the runtime's zero-workspace cuBLASLt candidates.
#include "tzgpu_kernels.cu"
#include <algorithm>
#include <vector>

static void check(cudaError_t status){
  if(status!=cudaSuccess){
    fprintf(stderr,"%s\n",cudaGetErrorString(status));
    exit(1);
  }
}

static void check(cublasStatus_t status){
  if(status!=CUBLAS_STATUS_SUCCESS){
    fprintf(stderr,"cuBLASLt error %d\n",(int)status);
    exit(1);
  }
}

static void* upload_half(int count,int dtype){
  // 0.5 has an exact representation in both reduced formats.
  std::vector<uint16_t> values(count,dtype==TN_TENSOR_F16 ? 0x3800 : 0x3f00);
  void* pointer=nullptr;
  check(cudaMalloc(&pointer,values.size()*sizeof(uint16_t)));
  check(cudaMemcpy(pointer,values.data(),values.size()*sizeof(uint16_t),cudaMemcpyHostToDevice));
  return pointer;
}

static void compare(cublasLtHandle_t handle,const char* name,int m,int k,int n,int dtype,int mode,int ar,int br){
  int ah=mode==TN_TENSOR_GEMM_WEIGHT_GRAD ? k : m;
  int bh=mode==TN_TENSOR_GEMM_INPUT_GRAD ? n : k;
  void* a=upload_half(ah*ar,dtype);
  void* b=upload_half(bh*br,dtype);
  void* out=nullptr;
  check(cudaMalloc(&out,(size_t)m*n*sizeof(float)));
  TzLtPlan plan;
  plan.configure(handle,m,k,n,dtype,mode,ar,br);
  cudaEvent_t start,stop;
  check(cudaEventCreate(&start));
  check(cudaEventCreate(&stop));
  const float alpha=1.0f,beta=0.0f;
  int passed=0;
  for(int candidate=0;candidate<plan.count;candidate++){
    const auto* algorithm=&plan.algorithms[candidate];
    int id=-1;
    size_t written=0;
    check(cublasLtMatmulAlgoConfigGetAttribute(algorithm,CUBLASLT_ALGO_CONFIG_ID,&id,sizeof(id),&written));
    const auto launch=[&](){
      return cublasLtMatmul(handle,plan.operation,&alpha,a,plan.a,b,plan.b,&beta,
          out,plan.output,out,plan.output,algorithm,nullptr,0,nullptr);
    };
    auto status=launch();
    if(status==CUBLAS_STATUS_NOT_SUPPORTED){
      printf("%s,%d,%d,unsupported,\n",name,candidate,id);
      continue;
    }
    check(status);
    for(int index : {0,n+m/2,m*n-1}){
      float result;
      check(cudaMemcpy(&result,(float*)out+index,sizeof(result),cudaMemcpyDeviceToHost));
      if(result!=k*0.25f){ fprintf(stderr,"incorrect result for %s candidate %d\n",name,candidate); exit(2); }
    }
    for(int warm=0;warm<16;warm++) check(launch());
    std::vector<float> samples;
    for(int trial=0;trial<7;trial++){
      check(cudaEventRecord(start));
      for(int i=0;i<64;i++) check(launch());
      check(cudaEventRecord(stop));
      check(cudaEventSynchronize(stop));
      float millis;
      check(cudaEventElapsedTime(&millis,start,stop));
      samples.push_back(millis*1000/64);
    }
    std::sort(samples.begin(),samples.end());
    printf("%s,%d,%d,pass,%.3f\n",name,candidate,id,samples[samples.size()/2]);
    passed++;
  }
  if(!passed){ fprintf(stderr,"no working candidate for %s\n",name); exit(3); }
  check(cudaEventDestroy(start));
  check(cudaEventDestroy(stop));
  plan.clear();
  check(cudaFree(out));
  check(cudaFree(b));
  check(cudaFree(a));
}

int main(){
  cublasLtHandle_t handle;
  check(cublasLtCreate(&handle));
  puts("workload,heuristic_rank,algorithm_id,status,median_gpu_us");
  compare(handle,"dense-fp16",768,768,768,TN_TENSOR_F16,TN_TENSOR_GEMM_FORWARD,768,768);
  compare(handle,"dense-bf16",768,768,768,TN_TENSOR_BF16,TN_TENSOR_GEMM_FORWARD,768,768);
  compare(handle,"input-gradient-fp16",512,384,640,TN_TENSOR_F16,TN_TENSOR_GEMM_INPUT_GRAD,384,384);
  compare(handle,"weight-gradient-row-padding",384,512,640,TN_TENSOR_F16,TN_TENSOR_GEMM_WEIGHT_GRAD,400,656);
  check(cublasLtDestroy(handle));
}
