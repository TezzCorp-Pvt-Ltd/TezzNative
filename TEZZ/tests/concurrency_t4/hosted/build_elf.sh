#!/usr/bin/env bash
# Cross-build the headless x64 test runtime from a staged TEZZC checkout.
set -eu
cd "${1:?supply a staging directory containing TEZZC}"
mkdir elf
cd elf
cat >runtime.map <<'MAP'
{ global: tn_strcmp; tn_native_malloc; tn_native_free; tn_async_*; tn_atomic_*;
  tn_task_*; tn_blocking_*; tn_io_*; tn_aio_*; tn_time_*; tn_sleep_ms; tn_text_*;
  tn_args_*; tn_arg; tn_net_*; tn_sys_exit; tn_fb_*; tn_kbd_*; tn_mouse_*;
  tn_boot_text; tn_screen_*; say*; len; local: *; };
MAP
x86_64-linux-gnu-gcc -c -DTN_NATIVE_X64_ABI=1 -DTN_ENABLE_HOST_GUI=1 \
  -DTN_HAVE_UNIX_GUI=1 -include stdatomic.h -I../TEZZC/include -fPIC -O2 \
  -ffunction-sections -fdata-sections ../TEZZC/src/{tnrt,decimal}.c \
  ../TEZZC/src/host_gui_{backend,print,preview,accessibility,tree_access,services,layers,present,scene}.c \
  ../TEZZC/runtime/{native_alloc,args}.c
x86_64-linux-gnu-gcc -shared *.o -pthread -lm \
  -Wl,--version-script=runtime.map,--gc-sections,-z,defs -o libtnrt-native.so
