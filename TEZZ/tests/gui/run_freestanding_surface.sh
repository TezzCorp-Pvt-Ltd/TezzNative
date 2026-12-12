#!/bin/sh
# Execute the compositor primitives and managed GUI with no hosted C runtime.
set -eu
compiler=${1:?usage: run_freestanding_surface.sh /path/to/tezzc}
compiler=$(realpath "$compiler")
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -f -- "$scratch"/*.c "$scratch"/*.o "$scratch/surface" "$scratch/managed" "$scratch/editor" && rmdir -- "$scratch"' EXIT

cat > "$scratch/start.c" <<'C'
#include "gui_surface_heap.h"
#include <stdint.h>

extern int main(void);
static unsigned char storage[2 * 1024 * 1024];

_Noreturn void tn_hw_finish(int64_t status){
#if defined(__aarch64__)
    register long result __asm__("x0") = status;
    register long call __asm__("x8") = 93;
    __asm__ volatile("svc #0" : : "r"(result), "r"(call) : "memory");
#elif defined(__x86_64__)
    __asm__ volatile("syscall" : : "a"(60L), "D"((long)status) : "rcx", "r11", "memory");
#else
#error This check supports AArch64 and x86_64 Linux.
#endif
    __builtin_unreachable();
}

_Noreturn void start_main(void){
    if(tn_gui_surface_heap_install(storage, sizeof(storage)) != 0) tn_hw_finish(90);
    int status = main();
    if(tn_gui_surface_heap_reset() != 0) tn_hw_finish(91);
    tn_hw_finish(status);
}

#if defined(__x86_64__)
// The kernel transfers control to _start with 16-byte alignment.
__asm__(".global _start\n_start:\ncall start_main\n");
#else
void _start(void){ start_main(); }
#endif
C

export TEZZ_SDK_ROOT="${TEZZ_SDK_ROOT:-$root}"
"$compiler" buildir "$root/TEZZ/tests/gui/host_surface.tn" "$scratch/managed.c" --target hosted-c --freestanding
"$compiler" buildir "$root/TEZZ/tests/gui/freestanding_surface.tn" "$scratch/surface.c" --target hosted-c --freestanding
"$compiler" buildir "$root/TEZZ/tests/gui/retained_input.tn" "$scratch/editor.c" --target hosted-c --freestanding
runtime="$root/TEZZC/runtime"
cc=${CC:-cc}
for test in surface managed editor; do
    # The C optimizer recognizes the generated memcpy and memset operations.
    "$cc" -O2 -ffreestanding -fbuiltin -fno-stack-protector -fno-pie \
        -ffunction-sections -fdata-sections -c "$scratch/$test.c" -o "$scratch/$test.o"
    "$cc" -DTN_MINIC_HOSTED_C_ABI=1 -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-pie -no-pie \
        -ffunction-sections -fdata-sections -nostdlib -static -Wl,--gc-sections \
        -I"$runtime" "$scratch/$test.o" "$scratch/start.c" \
        "$runtime/gui_surface_heap.c" "$runtime/gui_bitmap_abi.c" "$runtime/hardware/common/minic.c" \
        -o "$scratch/$test"
    if readelf -d "$scratch/$test" | grep -q NEEDED; then
        printf 'Unexpected shared library in freestanding %s fixture\n' "$test" >&2
        exit 1
    fi
    "$scratch/$test" || { status=$?; printf 'FAIL %s exit %s\n' "$test" "$status" >&2; exit "$status"; }
done
printf 'PASS %s freestanding primitives, managed GUI, and retained text editing\n' "$(uname -m)"
