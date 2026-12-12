#!/bin/sh
# Execute the compositor primitives as a Linux ELF with no hosted C runtime.
set -eu
compiler=${1:?usage: run_freestanding_surface.sh /path/to/tezzc}
compiler=$(realpath "$compiler")
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -f -- "$scratch/managed.tn" "$scratch/managed.c" "$scratch/surface.c" "$scratch/start.c" "$scratch/surface" && rmdir -- "$scratch"' EXIT

cat > "$scratch/managed.tn" <<'TEZZ'
import "gui"
import "tzgui.app"

fn main() -> int:
    app:TzApp = TzApp{}
    window:TzAppWindow = TzAppWindow{}
    pixels:[u32;256]
    unsafe:
        surface:GuiSurface = GuiSurface{addr:(&pixels[0]) as *char,width:16,height:16,pitch:64,bpp:32}
        if tzgui.app.app_set_clock(&app, 0) != 0: ret 1
        if tzgui.app.app_open_surface(&app, &window, &surface, sizeof(pixels), 96) != 0: ret 2
        if tzgui.app.app_step(&app) != 1: ret 3
        ret tzgui.app.app_deinit(&app)
TEZZ

cat > "$scratch/start.c" <<'C'
extern int main(void);

_Noreturn void tn_hw_finish(int status){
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

#if defined(__x86_64__)
// The kernel transfers control to _start with 16-byte alignment.
__asm__(".global _start\n_start:\ncall main\nmov %eax,%edi\ncall tn_hw_finish\n");
#else
void _start(void){ tn_hw_finish(main()); }
#endif
C

export TEZZ_LIB="$root/TEZZ/lib"
"$compiler" buildir "$scratch/managed.tn" "$scratch/managed.c" --target hosted-c --freestanding
"$compiler" buildir "$root/TEZZ/tests/gui/freestanding_surface.tn" "$scratch/surface.c" --target hosted-c --freestanding
"${CC:-cc}" -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-pie -no-pie \
    -ffunction-sections -fdata-sections -nostdlib -static -Wl,--gc-sections \
    "$scratch/surface.c" "$scratch/start.c" \
    "$root/TEZZC/runtime/gui_bitmap_abi.c" "$root/TEZZC/runtime/hardware/common/minic.c" \
    -o "$scratch/surface"
if readelf -d "$scratch/surface" | grep -q NEEDED; then
    printf 'Unexpected shared library in freestanding surface fixture\n' >&2
    exit 1
fi
"$scratch/surface"
printf 'PASS %s freestanding XRGB fill, bitmap text, clipping and pitch\n' "$(uname -m)"
