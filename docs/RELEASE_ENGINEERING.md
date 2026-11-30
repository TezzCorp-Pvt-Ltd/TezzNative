# Release Engineering

TezzNative release hardening is based on reproducible evidence, not broad
claims.

## Public Artifacts

Each public SDK release must publish:

- `download/tezznative-x64.msi`
- `download/tezznative-x64.msi.sha256`
- `download/tezznative-sdk.zip`
- `download/tezznative-sdk.zip.sha256`
- `download/tezznative-sdk-linux.tar.gz`
- `download/tezznative-sdk-linux.tar.gz.sha256`
- `download/tezzc-linux-x64.gz`
- `download/tezzc-linux-x64.gz.sha256`
- `download/release_manifest.json`
- `download/release_manifest.json.sha256`
- `registry.tnx`

The release manifest records artifact path, URL, byte length, and SHA-256 hash.

## Build the CLI SDK

Start with the TEZZC submodule commit pinned by the TezzNative repository. The
release package includes the C HTTP/2 and HTTP/3 provider, its architecture-matched
libraries, dependency notices, and a manifest with the compiler revision and
SHA-256 hashes of the full payload. Package output goes under `build/dist` by default.

On Windows, use Visual Studio, Python 3.12 or newer, WiX 3.14, and the Clang
MSYS2 environment for the package's architecture. Install its OpenSSL, nghttp2,
and nghttp3 development packages. Build an x64 MSI with:

```powershell
cmake -S TEZZC -B build/sdk-cmake -A x64 -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded -DTN_BUILD_HTTP_SERVER=ON -DTN_HTTP_DEPENDENCIES=C:/msys64/clang64
cmake --build build/sdk-cmake --config Release --target tezzc
cmake --install build/sdk-cmake --config Release --prefix build/sdk-native
powershell -ExecutionPolicy Bypass -File tools/installer/build_msi.ps1 -Architecture x64 -NativeDir build/sdk-native/bin
```

For Windows ARM64, select `-A ARM64`, the `clangarm64` prefix, and
`-Architecture arm64`. The MSI installs both `tezz` and `tezzc` on PATH.

On Linux, use a glibc distribution with Python 3.12 or newer and development
packages for QUIC-enabled OpenSSL 3.5+, nghttp2 and nghttp3. The hosted package
build uses Ubuntu 26.04. Build an x64 SDK with:

```sh
cmake -S TEZZC -B build/sdk-cmake -DCMAKE_BUILD_TYPE=Release -DTN_BUILD_HTTP_SERVER=ON
cmake --build build/sdk-cmake --target tezzc
cmake --install build/sdk-cmake --prefix build/sdk-native
python3 tools/release/sdk_payload.py linux-archive --platform linux --arch x64 \
  --native-dir build/sdk-native/bin --output build/dist/tezznative-sdk-linux.tar.gz
```

Select `--arch arm64` for an ARM64 build. Extract the archive into your
installation location and add `sdk/bin` to PATH. The archive supplies the
matching HTTP libraries and uses the host system's glibc.

The clean-install gate uses the package's SHA-256 sidecar before extraction,
checks its complete payload and native architecture, then exercises both CLI
names and performs HTTP/2 and HTTP/3 exchanges from a separate project folder.
Install the Python test clients with `python -m pip install "h2>=4,<5" "aioquic>=1,<2"`
and run `python TEZZ/tests/conformance/check_sdk_install.py --package FILE --arch x64
--out build/verification/sdk-install`. The Windows gate extracts an administrative
image by default. CI uses `--install-msi` on its disposable runner to exercise
installation and uninstall.

### GitHub Actions access

Set the `TEZZC_READ_TOKEN` repository Actions secret to a token with read-only
Contents access to `TezzCorp-Pvt-Ltd/TEZZC`. The conformance jobs fetch the
exact pinned commit and discard checkout credentials before running the build.
Source-built Windows and Linux compilers run the stable-core, regression, ABI,
and developer-experience checks. Fork pull requests skip jobs that require the
private checkout. Use the conformance workflow's manual dispatch after setting
the secret.

## Verification

Build a manifest:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\release\build_release_manifest.ps1
```

Verify a manifest:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\release\verify_release_manifest.ps1
```

CI also runs a fixture that verifies normal artifacts and proves tampered files
fail verification.

## Installer Rule

Installers must download the matching `.sha256` file, compare it to the
downloaded archive, and stop before extraction when the checksum does not
match.

## Release Checklist

- Build the Windows CLI MSI and Linux SDK from the pinned compiler.
- Build the Linux direct compiler with `TN_STATIC=1` so hosted runners do not
  depend on the WSL/build-host glibc version.
- Publish the gzip-compressed Linux direct compiler for hosted CI bootstrap.
- Generate archive `.sha256` files.
- Generate and verify `release_manifest.json`.
- Run stable conformance, native smoke, ABI, and release-security checks.
- Upload archives, checksums, manifest, registry, install scripts, and SDK
  mirror files to `tezznative.org`.
- Verify public HTTPS downloads and API redirects against local hashes.
- Push GitHub changes and wait for Actions success.
