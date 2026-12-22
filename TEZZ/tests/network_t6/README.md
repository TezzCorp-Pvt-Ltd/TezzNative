# Reproduce the T6 network checks

Run these from the repository root using fresh output directories. The
[phase report](../../../docs/TEZX_T6_NETWORKING.md) records the tested
versions, scope and limitations. No external endpoints, installed browser
or physical disk are needed. Leave Python assertions enabled.

- [Endpoints](endpoints/README.md) and [transport](transport/README.md)
  cover portable policy and hosted TCP and UDP.
- [Response](response/README.md) covers incremental framing and validators.
  [Download](download) tests redirects, resume, failure and picked output.
- [WebSocket](websocket/README.md) covers portable frames and hosted WS/WSS.
- [Hosted GET fixtures](host/check.py) run actual HTTP and HTTPS clients.
  They check the staged file after a provider restart and emit timing and
  queue measurements.

## Build test inputs

The Windows setup uses x64 MSVC and CMake, Python 3 with `cryptography`,
the OpenSSL CLI, QEMU, and WSL with the x86-64 GCC cross compiler and Linux
x64 execution support. Use the unchanged SDK ISO from the T2 guest setup.
The OpenSSL runs additionally use an ARM64 WSL distribution with GCC,
OpenSSL development headers, Python 3 and `cryptography`.

Stage the current sources to avoid replacing the normal compiler. Use a
new directory on each run. Select the installed Visual Studio generator.

```powershell
$base = "build/t6/repro"
$stage = "$base/TEZZC"
$rt = "$base/rt"
New-Item -ItemType Directory -Path $stage, $rt | Out-Null
foreach ($part in 'CMakeLists.txt','src','include','tests','third_party','runtime','lib','tools') {
    Copy-Item -LiteralPath "TEZZC/$part" -Destination $stage -Recurse
}
cmake -S $stage -B "$base/win" -G "Visual Studio 18 2026" -A x64
cmake --build "$base/win" --config Release --target tezzc --parallel 6
$cc = (Resolve-Path "$stage/tezzc.exe").Path
Copy-Item "$stage/bin/tnrt.dll" -Destination $rt
wsl.exe -e bash TEZZ/tests/concurrency_t4/hosted/build_elf.sh $base
Copy-Item "$base/elf/libtnrt-native.so" -Destination $rt
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
```

The headless x64 ELF test runtime only needs raw networking. The WSL runner
builds a separate ARM64 runtime for live TLS. Both are restricted test builds.

## Run the gates

```powershell
$tests = "TEZZ/tests/network_t6"
python -B "$tests/check.py" --tezzc $cc --runtime-dir $rt --guest $vm --out "$base/matrix" --full
python -B "$tests/host/check.py" --tezzc $cc --runtime-dir $rt --out "$base/http"
python -B "$tests/host/check.py" --tezzc $cc --runtime-dir $rt --out "$base/http-opt" --combined
python -B "$tests/ws_host/check.py" --tezzc $cc --runtime-dir $rt --out "$base/ws"
python -B "$tests/ws_host/check.py" --tezzc $cc --runtime-dir $rt --out "$base/ws-opt" --combined
python -B "$tests/check_wsl.py" --tezzc $cc --out "$base/openssl"
python -B "$tests/check_wsl.py" --tezzc $cc --out "$base/openssl-opt" --combined
```

Each gate writes `report.json`. For the portable matrix, `--full` adds
individual IR passes and `--guest` runs the default and combined TEZX
images. Hosted `--combined` enables all IR optimizations. A host without
both address families for `localhost` skips the HTTP fallback pair.

## Related regression checks

Use a matching SDK with the current library, version and Windows runtime.
The completed matrix stages these in `$base/matrix/sdk`.

```powershell
python -B TEZZ/tests/core_t3/inventory.py --tezzc $cc --out "$base/inventory"
python -B TEZZ/tests/io_t5/check.py --tezzc $cc --runtime-dir $rt --guest $vm --out "$base/t5" --full
python -B TEZZ/tests/regression/net/check_tls.py --compiler $cc --sdk "$base/matrix/sdk" --backend all --out "$base/tls"
```
