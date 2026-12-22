# Reproducing the T0 x64 async checks

The `async_await.tn` probe calls the native task runtime. The ARM64 development
SDK contains ARM64 libraries. Build a separate x64 SDK for this check and pass
`--x64-sdk build/t0/x64` to `probes.py`. Start each block at the checkout root.
These steps use the Windows Visual Studio 2026 x64 toolchain and Linux WSL
with the x86-64 GCC cross compiler, cross libc development files and QEMU
user-mode emulator.

## Windows x64

CMake puts executables and DLLs in its source tree. Use a fresh ignored
directory to avoid overwriting any installed or staged binaries.

```powershell
$sdk = 'build/t0/x64'
if (Test-Path $sdk) { throw 'Choose an unused SDK directory' }
$cc = New-Item -ItemType Directory -Path "$sdk/TEZZC" -Force
$tn = New-Item -ItemType Directory -Path "$sdk/TEZZ" -Force
Copy-Item -Path TEZZC/CMakeLists.txt,TEZZC/src,TEZZC/lib,TEZZC/include,TEZZC/third_party,TEZZC/runtime,TEZZC/tests,TEZZC/tools -Destination $cc.FullName -Recurse
Copy-Item -Path TEZZ/lib -Destination $tn.FullName -Recurse
Copy-Item -Path version.json -Destination $sdk
cmake -S "$sdk/TEZZC" -B "$sdk/b" -G 'Visual Studio 18 2026' -A x64
cmake --build "$sdk/b" --config Release --target tezzc -j 6
```

Use this x64 compiler for the Windows x64 async probe. The ARM64 compiler's
`LoadLibraryExA` check failed when inspecting the x64 DLL on the audit host.
Use the executable at `TEZZC/tezzc.exe` within the copy. The architecture
suffix of a generated alias can reflect the host processor.

## Linux x64

The full Linux desktop build needs additional dependencies. In the headless
cross-build, `host_gui_backend.c` referenced `text_timing_depth` and
`text_timing_us` outside their platform guard. The following WSL build
isolates async, task and allocator exports from the original implementation.
Section garbage collection removes unrelated functions. The linker rejects
unresolved references in the retained code. This library is for the async
probe only and must stay outside the distributed SDK.

```sh
set -eu
sdk=$PWD/build/t0/x64
scratch=$(mktemp -d)
cd "$scratch"
printf '%s\n' '{ global: tn_async_*; tn_task_*; tn_alloc*; tn_free*; tn_mem*; tn_native*; tn_result*; tn_frame*; tn_spawn*; tn_args*; local: *; };' > async.map
ln -s "$sdk/TEZZC/src" src
ln -s "$sdk/TEZZC/include" include
ln -s "$sdk/TEZZC/runtime" runtime
x86_64-linux-gnu-gcc -std=gnu11 -fPIC -O2 -ffunction-sections -fdata-sections \
  -DTN_NATIVE_X64_ABI=1 -Iinclude -c src/tnrt.c src/security.c src/decimal.c \
  runtime/native_alloc.c runtime/args.c runtime/gpu_bridge.c runtime/speech/*.c src/host_locale.c
x86_64-linux-gnu-gcc -shared -Wl,-z,defs,--gc-sections,--version-script=async.map \
  *.o -lm -ldl -pthread -o libtnrt-native.so
cp libtnrt-native.so "$sdk/TEZZC/bin/"
```

## Check both outputs

In a new PowerShell session, set the SDK only for these two compilations.
The compiler copies each required library beside the output. The Linux
command uses the regular Windows ARM64 audit compiler. Both compilers must
report successful verification and the Windows executable must exit with 42.

```powershell
$env:TEZZ_SDK_ROOT = (Resolve-Path build/t0/x64).Path
$case = 'TEZZ/tests/tezx_audit/cases/async_await.tn'
& build/t0/x64/TEZZC/tezzc.exe buildexe $case build/t0/x64/async_await.exe --target x86_64 --verify --repro
& build/t0/x64/async_await.exe
$LASTEXITCODE
& build/t0/ms/TEZZC/tezzc.exe buildexe $case build/t0/x64/async_await.elf --target linux --verify --repro
```

Run the Linux executable in WSL and check for exit status 42.

```sh
cd build/t0/x64
loader=$(x86_64-linux-gnu-gcc -print-file-name=ld-linux-x86-64.so.2)
sysroot=$(dirname "$(dirname "$(realpath "$loader")")")
status=0
qemu-x86_64 -L "$sysroot" -E LD_LIBRARY_PATH=. ./async_await.elf || status=$?
echo "$status"
test "$status" -eq 42
```
