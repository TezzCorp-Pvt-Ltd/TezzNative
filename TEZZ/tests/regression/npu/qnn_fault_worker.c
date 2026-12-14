/* Test-only companion. Load and initialize the real model, then substitute
 * exactly one ORT function to exercise a fatal status, a stall or an exit.
 * The shipping worker contains no test mode or environment switch. */
#include <windows.h>
#include <onnxruntime_c_api.h>
#include <stdlib.h>
#include <string.h>

static OrtApi injected;
static OrtApiBase proxy;
static const char* mode;

static OrtStatus* ORT_API_CALL fault(OrtSession* session, const OrtRunOptions* options,
    const char* const* names, const OrtValue* const* inputs, size_t count,
    const char* const* outputs, size_t output_count, OrtValue** values){
  (void)session; (void)options; (void)names; (void)inputs; (void)count;
  (void)outputs; (void)output_count; (void)values;
  if(!strcmp(mode, "stall")) Sleep(INFINITE);
  if(!strcmp(mode, "exit")) ExitProcess(77);
  return injected.CreateStatus(ORT_FAIL, "QNN graph execute error. Error: QNN_COMMON_ERROR_SYSTEM: Code: 1003");
}

static void ORT_API_CALL stalled_release(OrtEnv* env){
  (void)env;
  Sleep(INFINITE);
}
static const OrtApi* ORT_API_CALL fault_api(uint32_t version){
  const OrtApi* api = OrtGetApiBase()->GetApi(version);
  if(!api) return NULL;
  mode = getenv("TEZZ_TEST_QNN_FAULT");
  if(!mode || !*mode) return api;
  injected = *api;
  if(!strcmp(mode, "shutdown")) injected.ReleaseEnv = stalled_release;
  else injected.Run = fault;
  return &injected;
}
static const OrtApiBase* fault_base(void){
  proxy = *OrtGetApiBase();
  proxy.GetApi = fault_api;
  return &proxy;
}
#define OrtGetApiBase fault_base
#include "runtime/npu/qnn_worker.c"
