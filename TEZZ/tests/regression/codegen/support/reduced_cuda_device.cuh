static bool cuda_ok(cudaError_t status, const char* operation){
  if(status == cudaSuccess) return true;
  fprintf(stderr, "%s: %s\n", operation, cudaGetErrorString(status));
  return false;
}

static int run_reduced_device(void){
  const int threads = 128;
  const int64_t count = 65536 + extra_count;
  const unsigned int blocks = (unsigned int)((count + threads - 1) / threads);
  const size_t words = (size_t)blocks * threads * 9;
  uint32_t* data = (uint32_t*)calloc(words, sizeof(*data));
  if(!data) return 100;
  for(int64_t i=0; i<count; ++i){
    data[i*9] = i<65536 ? (uint32_t)i*65537u : extra_values[i-65536];
  }
  uint32_t* device = NULL;
  const size_t bytes = words * sizeof(*data);
  bool ok = cuda_ok(cudaMalloc((void**)&device, bytes), "cudaMalloc");
  if(ok) ok = cuda_ok(cudaMemcpy(device, data, bytes, cudaMemcpyHostToDevice), "upload inputs");
  if(ok){
    reduced_kernel<<<blocks, threads>>>((int64_t)(uintptr_t)device);
    ok = cuda_ok(cudaGetLastError(), "launch reduced_kernel");
  }
  if(ok) ok = cuda_ok(cudaMemcpy(data, device, bytes, cudaMemcpyDeviceToHost), "download results");
  if(device && !cuda_ok(cudaFree(device), "cudaFree")) ok = false;
  int status = ok ? 0 : 101;
  for(int64_t i=0; ok && i<count; ++i){
    const uint32_t* row = data + i*9;
    for(int mode=0; mode<4; ++mode){
      if(float_oracle_emit(mode+4,row[0],row[mode+1])) status = 97;
      if(float_oracle_emit(mode,row[0]&(mode<2 ? 65535u : 255u),row[mode+5])) status = 98;
    }
  }
  free(data);
  return status;
}
