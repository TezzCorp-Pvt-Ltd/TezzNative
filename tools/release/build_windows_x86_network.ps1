# Run in an x86-targeted VS developer shell with CMake, Ninja, LLVM and bsdtar.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$NativeDir,
    [Parameter(Mandatory)][string]$WorkDir,
    [string]$Cache = "$PSScriptRoot/../../build/cache/win32-network",
    [switch]$Offline
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
if ($env:VSCMD_ARG_TGT_ARCH -ne "x86") { throw "Use an x86 target developer shell." }
$Root = (Resolve-Path "$PSScriptRoot/../..").Path
$NativeDir = (Resolve-Path -LiteralPath $NativeDir).Path
if (Test-Path -LiteralPath $WorkDir) { throw "Choose a new work directory to avoid stale build inputs." }
$WorkDir = (New-Item -ItemType Directory -Path $WorkDir).FullName
$Cache = (New-Item -ItemType Directory -Force -Path $Cache).FullName

function Get-PinnedArchive([string]$Url, [string]$Sha256) {
    $path = Join-Path $Cache ([IO.Path]::GetFileName($Url))
    if (!(Test-Path -LiteralPath $path)) {
        if ($Offline) { throw "Missing offline archive $path" }
        $tmp = "$path.$PID.part"
        try {
            & curl.exe -fsSL --retry 2 --output $tmp $Url
            if ($LASTEXITCODE -or (Get-FileHash -LiteralPath $tmp).Hash -ne $Sha256) {
                throw "Download or verification failed for $Url"
            }
            Move-Item -LiteralPath $tmp -Destination $path
        } finally {
            if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp }
        }
    }
    if ((Get-FileHash -LiteralPath $path).Hash -ne $Sha256) { throw "Wrong SHA-256 for $path" }
    return $path
}

$packages = [ordered]@{
    'mingw-w64-i686-libgcc-16.2.0-7-any.pkg.tar.zst' = 'a6681c159f7cf4224b582a70f2816e05af2c89dfb9d407b26b817672cc95c943'
    'mingw-w64-i686-libwinpthread-git-12.0.0.r747.g1a99f8514-1-any.pkg.tar.zst' = '98c3deccf54869f4b0c98fdb22fb73e88cabb7fba0fdba85bbb1b2437d788171'
    'mingw-w64-i686-nghttp2-1.71.0-1-any.pkg.tar.zst' = '33d2a2cc80f3009acb0c8c170bd866e6e3a76e77fa270ee6800f3ae21a789f60'
    'mingw-w64-i686-nghttp3-1.19.0-1-any.pkg.tar.zst' = '2122fbe6f8431fdba180521afaf060534c610ef50aa2e570cf4e79c2c6539d53'
    'mingw-w64-i686-ngtcp2-1.26.0-3-any.pkg.tar.zst' = 'a591ae7244ef799930c79101390b0ca4e393c70b1a4d55a350efcd35bfe96bce'
    'mingw-w64-i686-openssl-4.1.1-2-any.pkg.tar.zst' = 'b3b34e37702cfe8ac5e6bf89046d8e4d67982d8b93480e670d5c370487a71e5a'
    'mingw-w64-i686-zlib-1.4-3-any.pkg.tar.zst' = '90f78f8d78bafba0f1d0656b2fd34aec85ac136899624852af8abea3eb647940'
}
Push-Location -LiteralPath $WorkDir
try {
    foreach ($entry in $packages.GetEnumerator()) {
        $pkg = Get-PinnedArchive "https://repo.msys2.org/mingw/mingw32/$($entry.Key)" $entry.Value
        & tar.exe -xf $pkg mingw32
        if ($LASTEXITCODE) { throw "Cannot extract $pkg" }
    }
    $archive = Get-PinnedArchive "https://curl.se/download/curl-8.24.0.tar.xz" "fc2186817a3966cc99567da5d7284bcd5ed0538d654a634f666ebeeeebe4b174"
    & tar.exe -xf $archive
    if ($LASTEXITCODE) { throw "Cannot extract $archive" }

    # Keep MinGW static libraries out of MSVC's dependency search.
    $prefix = "$WorkDir/msvc"
    New-Item -ItemType Directory -Path "$prefix/lib","native","notice" | Out-Null
    Copy-Item -Recurse mingw32/include $prefix
    Copy-Item curl-8.24.0/COPYING notice
    foreach ($file in "tezzc.exe","tnrt.dll","tzcpu.dll") {
        Copy-Item -LiteralPath (Join-Path $NativeDir $file) -Destination native
    }
    $libraries = @{
        ssl = "libssl-4"; crypto = "libcrypto-4"; nghttp2 = "libnghttp2-14"
        nghttp3 = "libnghttp3-9"; ngtcp2 = "libngtcp2-16"
        ngtcp2_crypto_ossl = "libngtcp2_crypto_ossl-0"
    }
    foreach ($lib in $libraries.Keys) {
        $dll = $libraries[$lib] + ".dll"
        $exports = & llvm-readobj --coff-exports "mingw32/bin/$dll"
        if ($LASTEXITCODE -or !($exports -match "COFF-i386")) { throw "Expected PE32 exports in $dll" }
        $names = @($exports -match '^  Name: ' -replace '^  Name: ', '')
        if (!$names.Count) { throw "No exports in $dll" }
        @("LIBRARY $dll","EXPORTS") + $names | Set-Content "$lib.def" -Encoding Ascii
        & llvm-dlltool -m i386 -d "$lib.def" -l "$prefix/lib/$lib.lib"
        if ($LASTEXITCODE) { throw "Failed to create $lib.lib" }
    }
    & cl.exe /nologo /O2 /MT /std:c11 /DNGHTTP2_NO_SSIZE_T /D_CRT_SECURE_NO_WARNINGS `
        "/I$Root/TEZZC/include" "/I$prefix/include" /LD "$Root/TEZZC/runtime/http_server/server.c" `
        /link "/LIBPATH:$prefix/lib" ssl.lib crypto.lib nghttp2.lib nghttp3.lib ws2_32.lib crypt32.lib /OUT:native/tezzhttp.dll
    if ($LASTEXITCODE) { throw "Failed to build the listener" }
    & cmake -S curl-8.24.0 -B curl-build -G Ninja -DCMAKE_BUILD_TYPE=Release `
        -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded "-DCMAKE_PREFIX_PATH=$prefix" "-DOPENSSL_ROOT_DIR=$prefix" `
        "-DOPENSSL_SSL_LIBRARY=$prefix/lib/ssl.lib" "-DOPENSSL_CRYPTO_LIBRARY=$prefix/lib/crypto.lib" `
        -DBUILD_LIBCURL_DOCS=OFF -DBUILD_MISC_DOCS=OFF -DCURL_USE_OPENSSL=ON -DCURL_USE_SCHANNEL=OFF `
        -DUSE_NGHTTP2=ON -DUSE_NGTCP2=ON -DCURL_USE_LIBPSL=OFF -DCURL_USE_LIBSSH2=OFF -DCURL_USE_LIBSSH=OFF `
        -DCURL_USE_LIBUV=OFF -DCURL_ZLIB=OFF -DCURL_ZSTD=OFF -DCURL_BROTLI=OFF -DUSE_LIBIDN2=OFF `
        -DCURL_DISABLE_LDAP=ON -DCURL_DISABLE_LDAPS=ON -DBUILD_SHARED_LIBS=ON -DBUILD_STATIC_LIBS=OFF `
        -DBUILD_CURL_EXE=OFF -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DCURL_DISABLE_INSTALL=ON -DCURL_USE_PKGCONFIG=OFF
    if ($LASTEXITCODE) { throw "Failed to configure the client" }
    & cmake --build curl-build --parallel 6
    if ($LASTEXITCODE) { throw "Failed to build the client" }
} finally {
    Pop-Location
}
& "$Root/tools/installer/build_msi.ps1" -Architecture x86 -NativeDir "$WorkDir/native" `
    -DependencyDir "$WorkDir/mingw32/bin" -CurlLibrary "$WorkDir/curl-build/lib/libcurl.dll" `
    -CurlNotices "$WorkDir/notice" -OutputPath "$WorkDir/tezznative-x86.msi" -NoDownload:$Offline
