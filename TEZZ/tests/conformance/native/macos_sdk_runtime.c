#include "native_abi.h"
#include <stdint.h>
#include <string.h>

TN_NATIVE_API long long tn_args_count(void);
TN_NATIVE_API const char* tn_arg(long long index);
TN_NATIVE_API void tn_native_free(void* pointer);
TN_NATIVE_API int64_t tz_cpu_device_count(void);

int main(void){
  if(tz_cpu_device_count() != 1) return 1;
  if(tn_args_count() != 2 || tn_arg(-1) || tn_arg(2)) return 2;
  const char* first = tn_arg(0);
  const char* second = tn_arg(1);
  if(!first || strcmp(first, "argument with spaces") || !second || strcmp(second, "")) return 3;
  unsigned char* text = tn_text_format(47, TN_TEXT_I64);
  if(!text) return 4;
  int matches = strcmp((const char*)text, "47") == 0;
  tn_native_free(text);
  return matches ? 0 : 5;
}
