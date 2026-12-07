param(
    [Parameter(Mandatory)][ValidateSet("x64", "x86", "arm64")][string]$Architecture,
    [Parameter(Mandatory)][string]$NativeDir,
    [string]$WixBin = (Join-Path $env:LOCALAPPDATA "TezzNative/build-tools/wix-3.14.1")
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$native = (Resolve-Path -LiteralPath $NativeDir).Path
$compiler = Join-Path $native "tezzc.exe"
$runtime = Join-Path $native "tnrt.dll"
$version = [string]((Get-Content -LiteralPath (Join-Path $root "version.json") -Raw | ConvertFrom-Json).version)
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "MSI requires a three-part version." }
foreach ($file in @($compiler, $runtime, (Join-Path $WixBin "candle.exe"), (Join-Path $WixBin "light.exe"))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Required build file is missing: $file" }
}

function Run-Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program exited with $LASTEXITCODE" }
}

function Assert-Pe([string]$path, [bool]$Gui) {
    $bytes = [IO.File]::ReadAllBytes($path)
    $machine = @{ x86 = 0x014c; x64 = 0x8664; arm64 = 0xaa64 }[$Architecture]
    if ($bytes.Length -lt 96 -or [BitConverter]::ToUInt16($bytes, 0) -ne 0x5a4d) { throw "Invalid PE: $path" }
    $pe = [BitConverter]::ToUInt32($bytes, 60)
    if ($pe -gt $bytes.Length - 94 -or [BitConverter]::ToUInt32($bytes, $pe) -ne 0x4550 -or
        [BitConverter]::ToUInt16($bytes, $pe + 4) -ne $machine -or
        ($Gui -and [BitConverter]::ToUInt16($bytes, $pe + 92) -ne 2)) {
        throw "Unexpected machine or subsystem for $path"
    }
}

$output = Join-Path $PSScriptRoot "windows"
New-Item -ItemType Directory -Path $output -Force | Out-Null
$work = Join-Path $output ("work-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
$oldSdk = $env:TEZZ_SDK_ROOT
try {
    Assert-Pe $compiler $false
    Assert-Pe $runtime $false
    $exe = Join-Path $work "network_meter.exe"
    New-Item -ItemType Junction -Path (Join-Path $work "lib") -Target (Join-Path $root "TEZZ/lib") | Out-Null
    New-Item -ItemType Junction -Path (Join-Path $work "bin") -Target $native | Out-Null
    Copy-Item -LiteralPath (Join-Path $root "version.json") -Destination $work
    $env:TEZZ_SDK_ROOT = $work
    Run-Checked $compiler @("buildexe", (Join-Path $root "TEZZ/examples/dx/network_meter.tn"), $exe,
                            "--windows-gui", "--verify")
    Assert-Pe $exe $true
    $packagedRuntime = Join-Path $work "tnrt.dll"
    if ((Get-FileHash $packagedRuntime).Hash -ne (Get-FileHash $runtime).Hash) {
        throw "The staged Windows runtime does not match the selected compiler."
    }
    $extra = @(Get-ChildItem -LiteralPath $work -Filter "*.dll" | Where-Object Name -ne "tnrt.dll")
    if ($extra.Count) { throw "Add the new application dependencies to NetworkMeter.wxs: $($extra.Name)" }
    Copy-Item -LiteralPath (Join-Path $root "LICENSE.txt") -Destination $work
    Copy-Item -LiteralPath (Join-Path $root "TEZZC/LICENSE") -Destination (Join-Path $work "TEZZC-LICENSE.txt")
    $obj = Join-Path $work "meter.wixobj"
    $name = "network-meter-$version-windows-$Architecture.msi"
    $msi = Join-Path $work $name
    Run-Checked (Join-Path $WixBin "candle.exe") @("-nologo", "-arch", $Architecture,
        "-dPayloadRoot=$work", "-dProductVersion=$version", "-dProductArch=$Architecture",
        "-out", $obj, (Join-Path $PSScriptRoot "NetworkMeter.wxs"))
    Run-Checked (Join-Path $WixBin "light.exe") @("-nologo", "-out", $msi, $obj)
    $hash = (Get-FileHash -LiteralPath $msi -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$msi.sha256", "$hash  $name" + [char]10, [Text.Encoding]::ASCII)
    Move-Item -LiteralPath $msi -Destination $output -Force
    Move-Item -LiteralPath "$msi.sha256" -Destination $output -Force
    Write-Output (Join-Path $output $name)
} finally {
    $env:TEZZ_SDK_ROOT = $oldSdk
    $resolved = (Resolve-Path -LiteralPath $work).Path
    if ($resolved.StartsWith((Resolve-Path -LiteralPath $output).Path + "\", [StringComparison]::OrdinalIgnoreCase)) {
        foreach ($name in @("lib", "bin")) {
            $junction = Join-Path $resolved $name
            if (Test-Path -LiteralPath $junction) { [IO.Directory]::Delete($junction) }
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
