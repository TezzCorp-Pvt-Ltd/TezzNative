# Release Engineering

Build and verify the TezzNative SDK locally from the pinned compiler source.

## Public Artifacts

Each public SDK release must publish:

- `download/tezznative-x64.msi`, `download/tezznative-x86.msi`, and `download/tezznative-arm64.msi` with SHA-256 sidecars
- `download/tezznative-sdk.zip`
- `download/tezznative-sdk.zip.sha256`
- `download/tezznative-sdk-linux-x64.tar.gz` and `download/tezznative-sdk-linux-arm64.tar.gz` with SHA-256 sidecars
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

For 32-bit Windows, configure with `-A Win32` and build with
`-Architecture x86`. This SDK defaults `run` to bytecode and includes
freestanding native x86 output and a bytecode-backed language server. HTTP/2 and HTTP/3 providers
are available in the Windows x64 and ARM64 packages. The PowerShell CLI
installer selects the machine architecture and checks the MSI SHA-256 digest.

On Linux, use a glibc distribution with Python 3.12 or newer and development
packages for QUIC-enabled OpenSSL 3.5+, nghttp2 and nghttp3. Build an x64 SDK on
Ubuntu 26.04 or another distribution with those prerequisites:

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
The published Linux SDKs use a Debian 13 baseline and require glibc 2.41 or
newer. The Bash CLI installer selects the archive using `uname -m`, validates
its digest, and installs the CLI and language server on PATH.

The clean-install gate uses the package's SHA-256 sidecar before extraction,
checks its complete payload and native architecture, then exercises both CLI
names and performs HTTP/2 and HTTP/3 exchanges from a separate project folder.
On Windows and Linux ARM64/x64 it also checks SDK-pinned projects, shared
package downloads, cached native builds, and release output copied out of
the SDK. The Windows MSI adds `bin` to PATH and lets the executables find
their SDK from the install location.
Install the Python test clients with `python -m pip install "h2>=4,<5" "aioquic>=1,<2"`
and run `python TEZZ/tests/conformance/check_sdk_install.py --package FILE --arch x64
--out build/verification/sdk-install`. The Windows gate extracts an administrative
image by default. Use `--install-msi` on a disposable Windows machine to
exercise installation and uninstall.

### Test a same-version SDK replacement

Each Windows SDK rebuild has a new product code and retains the SDK upgrade
code. We deliberately accept equal three-part versions, which triggers the
WiX ICE61 warning. A previous build with the same version can also replace
a later build. Check the published SHA-256 digest to identify the build.
Give releases that must be ordered different three-part versions.

From an elevated Windows PowerShell with WiX 3.14.1 installed, run

```powershell
.\tools\installer\test_msi_upgrade.ps1 -Previous .\previous\tezznative-x64.msi -Candidate .\build\dist\tezznative-x64.msi
```

Use trusted packages of the same architecture with distinct product codes.
The test runs Windows Installer against temporary copies with isolated
product, component and upgrade identifiers, destination, registry entries,
shortcut and environment variable. It checks the upgrade predicates and
action order, installs the previous build, forces a cabinet failure after
removal, and checks the restored SDK. It then replaces, repairs and removes
the SDK and checks for duplicate registrations and leftover resources.
At each stage the test matches the installed manifest to the input MSI's
file hash and checks every listed file against its SHA-256 digest. Before
repair it moves the private installation's `lib/tzgui.tn` aside so that a
successful repair has to restore the missing file. Successful runs discard
the temporary MSI copies and retain the diagnostic logs.
The original MSIs and the system PATH stay unchanged. Logs are under the
printed temporary directory. Use `-PerUser` for a non-elevated replacement,
repair and removal check. That mode changes the installation scope and
skips the machine-wide rollback test.

### Bundle the HTTP/3 client

The optional client bundle adds a matching libcurl with HTTP/2, HTTP/3, and
asynchronous DNS. The listener provider is built independently. The package
builder checks the client architecture and protocol mask. The clean-install
gate runs the client against independent local HTTP/2 and HTTP/3 peers through
the bytecode, IR, and native backends. It checks binary data, multiplexing,
cancellation, timeouts, response limits, and certificate and key-pin failures.
[libcurl runtime features](https://curl.se/libcurl/c/curl_version_info.html)

On Windows, supply a matching libcurl DLL and a directory with its redistribution
notices, including notices for dependencies embedded in the DLL.

```powershell
powershell -ExecutionPolicy Bypass -File tools/installer/build_msi.ps1 -Architecture arm64 `
  -NativeDir build/sdk-native/bin -CurlLibrary C:/providers/curl/bin/libcurl-arm64.dll `
  -CurlNotices C:/providers/curl/notices
```

On Linux, use libcurl built with nghttp2, nghttp3, ngtcp2, and the OpenSSL
QUIC backend. Install the shared libcurl with an `$ORIGIN` runtime search path
so its dependencies resolve beside it. For a CMake build, use
`-DCMAKE_INSTALL_RPATH='$ORIGIN'` and
`-DCMAKE_SHARED_LINKER_FLAGS=-Wl,--disable-new-dtags`. Supply the directory
containing `libngtcp2.so.16` and `libngtcp2_crypto_ossl.so.0` as a dependency
directory. The packager also includes their distribution notices.

```sh
python3 tools/release/sdk_payload.py linux-archive --platform linux --arch arm64 \
  --native-dir build/sdk-native/bin --dependency-dir /path/to/native-deps/lib \
  --curl-library /path/to/curl/lib/libcurl.so.4 --curl-notices /path/to/curl/notices \
  --output build/dist/tezznative-sdk-linux-arm64.tar.gz
```

Add `--require-http3-client` to `check_sdk_install.py` or `check_local.py`
when the release must include client coverage. The gate rejects a package
without the client provider and runs without external libcurl overrides.

### Local release checks

Use your local Git credentials to initialize the private compiler submodule
with `git submodule update --init TEZZC`. Build the compiler and SDK using the
commands above, then run the local gate from the repository root:

```powershell
python tools/release/check_local.py --compiler build/sdk-native/bin/tezzc.exe --package build/dist/tezznative-x64.msi --arch x64
```

```sh
python3 tools/release/check_local.py --compiler build/sdk-native/bin/tezzc \
  --package build/dist/tezznative-sdk-linux.tar.gz --arch x64
```

The gate runs stable-core, developer-experience, C ABI, library import checks,
and bytecode/native regressions. Add `--ir` to include IR regressions. Supply `--package` and
`--arch` together to verify the SDK against the checked-out compiler revision.
Results from the regression and clean-install runners go in
`build/verification/local-phase1` by default.

## Local website deployment

Keep the website and its staged downloads in the ignored `tezznative.org/`
directory at the repository root. Deploy to Hostinger over SSH from the local
workstation using the connection details in the ignored `SSH.txt` file. The
SDK build uses `TEZZ/lib` and runs from a checkout without the portal. To verify
staged downloads, run the manifest tools below. Use `-SiteRoot` for a different
local staging directory.

Build a manifest:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\release\build_release_manifest.ps1
```

Verify a manifest:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\release\verify_release_manifest.ps1
```

## Installer Rule

Installers must download the matching `.sha256` file, compare it to the
downloaded archive, and stop before extraction when the checksum does not
match.

## Release Checklist

- Build the Windows CLI MSI and Linux SDK from the pinned compiler.
- Build the Linux direct compiler with `TN_STATIC=1` so hosted runners do not
  depend on the WSL/build-host glibc version.
- Publish the gzip-compressed Linux direct compiler for SDK bootstrap.
- Generate archive `.sha256` files.
- Generate and verify `release_manifest.json`.
- Run local conformance, native smoke, ABI, and release-security checks.
- Deploy the staged archives, checksums, manifest, registry, install scripts,
  and SDK mirror files from the local `tezznative.org/` directory to Hostinger
  over SSH.
- Verify public HTTPS downloads and API redirects against local hashes.

## Language version and changelog

The current SDK version is **v1.0.0** with API `v1`. The root
`version.json` supplies the version for SDK packaging. Keep `tezz.mod`
and the current-version line in the README in sync with that metadata.

For the next release, add a version section to [CHANGELOG.md](../CHANGELOG.md)
with language, SDK, runtime, and library changes and the relevant support
limits. Build and validate architecture-specific packages before promoting
the version on the download page. Update the portal release notes and its
version metadata in the Hostinger deployment. The update endpoint should
report the same version and channel as the downloadable SDK manifest.
The VS Code extension is versioned separately.
