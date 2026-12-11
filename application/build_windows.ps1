param(
    [Parameter(Mandatory)][ValidateSet("x64", "x86", "arm64")][string]$Architecture,
    [Parameter(Mandatory)][string]$NativeDir,
    [string]$Source,
    [string]$AppId,
    [string]$DisplayName,
    [string]$AppVersion,
    [string]$Assets,
    [string]$OutputDir = (Join-Path $PSScriptRoot "windows"),
    [string]$WixBin = (Join-Path $env:LOCALAPPDATA "TezzNative/build-tools/wix-3.14.1"),
    [ValidateSet("AllUsers", "CurrentUser")][string]$InstallScope = "AllUsers"
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$lib = Join-Path $root "TEZZ/lib"
$examples = Join-Path $root "TEZZ/examples"
$runtimeLicense = Join-Path $root "TEZZC/LICENSE"
if (-not (Test-Path -LiteralPath $lib)) {
    $lib = Join-Path $root "lib"
    $examples = Join-Path $root "examples"
    $runtimeLicense = Join-Path $root "TEZZC-LICENSE.txt"
}
$native = (Resolve-Path -LiteralPath $NativeDir).Path
$compiler = Join-Path $native "tezzc.exe"
$runtime = Join-Path $native "tnrt.dll"
$version = [string]((Get-Content -LiteralPath (Join-Path $root "version.json") -Raw | ConvertFrom-Json).version)
$custom = [bool]$Source
$perUser = $InstallScope -eq "CurrentUser"
$requiredTools = @("candle.exe", "light.exe")
if ($custom) {
    if ($AppId -cnotmatch '^[a-z][a-z0-9-]{1,62}$' -or $AppId -match '^(con|prn|aux|nul|com[1-9]|lpt[1-9])$') {
        throw "Use an application ID of 2 to 63 lowercase letters, digits, or hyphens."
    }
    if ($DisplayName -notmatch '^[^<>:"/\\|?*\x00-\x1f]{1,80}$' -or $DisplayName -match '[. ]$') {
        throw "Supply a valid Windows shortcut name with -DisplayName."
    }
    if ($AppVersion -notmatch '^(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,4})$' -or
        [int]$Matches[1] -gt 255 -or [int]$Matches[2] -gt 255 -or [int]$Matches[3] -gt 65535) {
        throw "Supply an MSI-compatible app version with -AppVersion."
    }
    $version = $AppVersion
    $Source = (Resolve-Path -LiteralPath $Source).Path
    if ($Assets) {
        $Assets = (Resolve-Path -LiteralPath $Assets).Path
        $assetRoot = Get-Item -LiteralPath $Assets
        if (-not $assetRoot.PSIsContainer -or ($assetRoot.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "The asset root must be a directory."
        }
        $assetEntries = @(Get-ChildItem -LiteralPath $Assets -Recurse -Force)
        if ($assetEntries | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
            throw "Assets must contain real files and directories."
        }
    }
    $requiredTools += "heat.exe"
} elseif ($AppId -or $DisplayName -or $AppVersion -or $Assets -or $perUser) {
    throw "Supply -Source when setting application metadata, assets, or current-user scope."
}
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "MSI requires a three-part version." }
foreach ($file in (@($compiler, $runtime) + @($requiredTools | ForEach-Object { Join-Path $WixBin $_ }))) {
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

function Get-DesktopGuid([string]$Identity) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $bytes = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Identity)) }
    finally { $sha.Dispose() }
    [guid]::new([byte[]]$bytes[0..15])
}

function Set-CurrentUserPayload([string]$Path, [string]$Id, [string]$Identity) {
    $xml = [xml](Get-Content -LiteralPath $Path -Raw)
    $namespace = $xml.DocumentElement.NamespaceURI
    $namespaces = [Xml.XmlNamespaceManager]::new($xml.NameTable)
    $namespaces.AddNamespace("w", $namespace)
    foreach ($component in $xml.SelectNodes("//w:Component", $namespaces)) {
        $file = $component.SelectSingleNode("w:File", $namespaces)
        $file.RemoveAttribute("KeyPath")
        $filePath = $file.Source.ToLowerInvariant()
        $guid = Get-DesktopGuid "${Identity}:file:$filePath"
        $component.SetAttribute("Guid", $guid.ToString())
        $key = $xml.CreateElement("RegistryValue", $namespace)
        $key.SetAttribute("Root", "HKCU")
        $key.SetAttribute("Key", "Software\TezzNative\DesktopApps\$Id")
        $key.SetAttribute("Name", $guid.ToString("N"))
        $key.SetAttribute("Value", "[#$($file.Id)]")
        $key.SetAttribute("Type", "string")
        $key.SetAttribute("KeyPath", "yes")
        [void]$component.AppendChild($key)
        $remove = $xml.CreateElement("RemoveFolder", $namespace)
        $remove.SetAttribute("Id", "remove_$($component.Id)")
        $remove.SetAttribute("On", "uninstall")
        [void]$component.AppendChild($remove)
    }
    $xml.Save($Path)
}

$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
New-Item -ItemType Directory -Path $output -Force | Out-Null
$work = Join-Path $output ("work-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
$oldSdk = $env:TEZZ_SDK_ROOT
try {
    Assert-Pe $compiler $false
    Assert-Pe $runtime $false
    $entry = Join-Path $examples "dx/network_meter.tn"
    $exeName = "network_meter.exe"
    if ($custom) { $entry = $Source; $exeName = "$AppId.exe" }
    $exe = Join-Path $work $exeName
    New-Item -ItemType Junction -Path (Join-Path $work "lib") -Target $lib | Out-Null
    New-Item -ItemType Junction -Path (Join-Path $work "bin") -Target $native | Out-Null
    Copy-Item -LiteralPath (Join-Path $root "version.json") -Destination $work
    $env:TEZZ_SDK_ROOT = $work
    Run-Checked $compiler @("buildexe", $entry, $exe,
                            "--windows-gui", "--verify")
    Assert-Pe $exe $true
    $packagedRuntime = Join-Path $work "tnrt.dll"
    if ((Get-FileHash $packagedRuntime).Hash -ne (Get-FileHash $runtime).Hash) {
        throw "The staged Windows runtime does not match the selected compiler."
    }
    $extra = @(Get-ChildItem -LiteralPath $work -Filter "*.dll" | Where-Object Name -ne "tnrt.dll")
    if ($extra.Count -and -not $custom) { throw "Add the new application dependencies to NetworkMeter.wxs: $($extra.Name)" }
    foreach ($dependency in $extra) {
        Assert-Pe $dependency.FullName $false
        if ((Get-FileHash -LiteralPath $dependency.FullName).Hash -ne
            (Get-FileHash -LiteralPath (Join-Path $native $dependency.Name)).Hash) {
            throw "The staged $($dependency.Name) does not match the selected compiler."
        }
    }
    Copy-Item -LiteralPath (Join-Path $root "LICENSE.txt") -Destination $work
    Copy-Item -LiteralPath $runtimeLicense -Destination (Join-Path $work "TEZZC-LICENSE.txt")
    $name = "network-meter-$version-windows-$Architecture.msi"
    if ($custom) {
        $suffix = if ($perUser) { "-user" } else { "" }
        $name = "$AppId-$version-windows-$Architecture$suffix.msi"
    }
    $msi = Join-Path $work $name
    $definitions = @("-dPayloadRoot=$work", "-dProductVersion=$version", "-dProductArch=$Architecture")
    if ($custom) {
        $support = Join-Path $work "support"
        New-Item -ItemType Directory -Path $support | Out-Null
        foreach ($file in (@($packagedRuntime, (Join-Path $work "LICENSE.txt"), (Join-Path $work "TEZZC-LICENSE.txt")) + @($extra.FullName))) {
            if ($file) { Copy-Item -LiteralPath $file -Destination $support }
        }
        if ($Assets) { Copy-Item -LiteralPath $Assets -Destination (Join-Path $support "assets") -Recurse }
        $fragment = Join-Path $work "DesktopFiles.wxs"
        Run-Checked (Join-Path $WixBin "heat.exe") @("dir", $support, "-nologo", "-scom", "-sreg", "-srd",
            "-sfrag", "-ag", "-cg", "DesktopFiles", "-dr", "DesktopInstall", "-var", "var.SupportRoot", "-out", $fragment)
        $productId = "tezznative:desktop:$AppId"
        $scope = "no"
        if ($perUser) {
            $productId += ":user"
            $identity = "${productId}:${Architecture}"
            Set-CurrentUserPayload $fragment $AppId $identity
            $definitions += "-dExeGuid=$(Get-DesktopGuid "${identity}:executable")"
            $scope = "yes"
        }
        $upgradeCode = Get-DesktopGuid $productId
        $definitions += @("-dAppId=$AppId", "-dAppTitle=$([Security.SecurityElement]::Escape($DisplayName))",
            "-dUpgradeCode=$upgradeCode", "-dSupportRoot=$support", "-dPerUser=$scope")
        $sources = @((Join-Path $PSScriptRoot "DesktopApp.wxs"), $fragment)
        $objects = @((Join-Path $work "DesktopApp.wixobj"), (Join-Path $work "DesktopFiles.wixobj"))
    } else {
        $sources = @((Join-Path $PSScriptRoot "NetworkMeter.wxs"))
        $objects = @((Join-Path $work "NetworkMeter.wixobj"))
    }
    for ($i = 0; $i -lt $sources.Count; $i++) {
        Run-Checked (Join-Path $WixBin "candle.exe") (@("-nologo", "-arch", $Architecture, "-out", $objects[$i]) + $definitions + @($sources[$i]))
    }
    $link = @("-nologo", "-out", $msi)
    # This package intentionally uses LocalAppData regardless of ALLUSERS.
    if ($perUser) { $link += "-sice:ICE91" }
    Run-Checked (Join-Path $WixBin "light.exe") ($link + $objects)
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
