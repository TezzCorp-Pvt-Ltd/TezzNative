param(
  [string]$OutputPath = "",
  [string]$NativeDir = "",
  [string]$DependencyDir = "",
  [string]$CurlLibrary = "",
  [string]$CurlNotices = "",
  [ValidateSet("x86", "x64", "arm64")][string]$Architecture = "x64",
  [string]$WixBin = "",
  [switch]$NoDownload
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
if (-not $NativeDir) { $NativeDir = Join-Path $RepoRoot "TEZZC/bin" }
if ([bool]$CurlLibrary -ne [bool]$CurlNotices) { throw "Supply -CurlLibrary and -CurlNotices together." }
if (-not $DependencyDir) {
  $environment = @{ x86 = "mingw32"; x64 = "clang64"; arm64 = "clangarm64" }[$Architecture]
  $DependencyDir = Join-Path "C:/msys64" "$environment/bin"
}
if (-not $OutputPath) { $OutputPath = Join-Path $RepoRoot "build/dist/tezznative-$Architecture.msi" }
$OutputPath = [IO.Path]::GetFullPath($OutputPath)
$ProductVersion = [string]((Get-Content -LiteralPath (Join-Path $RepoRoot "version.json") -Raw | ConvertFrom-Json).version)
if ($ProductVersion -notmatch '^\d+\.\d+\.\d+$') { throw "Windows MSI requires a three-part version." }

if (-not $WixBin) {
  $cache = Join-Path $env:LOCALAPPDATA "TezzNative/build-tools/wix-3.14.1"
  $candidates = @($cache)
  if ($env:WIX) { $candidates += (Join-Path $env:WIX "bin") }
  $programFilesX86 = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
  if ($programFilesX86) { $candidates += (Join-Path $programFilesX86 "WiX Toolset v3.14/bin") }
  $WixBin = $candidates | Where-Object { Test-Path -LiteralPath (Join-Path $_ "candle.exe") } | Select-Object -First 1
  if (-not $WixBin -and -not $NoDownload) {
    $zip = Join-Path $env:TEMP ("tezznative-wix-" + [guid]::NewGuid().ToString("N") + ".zip")
    try {
      $url = "https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip"
      Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
      if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne "6AC824E1642D6F7277D0ED7EA09411A508F6116BA6FAE0AA5F2C7DAA2FF43D31") {
        throw "WiX 3.14.1 archive failed SHA-256 verification."
      }
      Expand-Archive -LiteralPath $zip -DestinationPath $cache -Force
      $WixBin = $cache
    } finally {
      if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
    }
  }
}
if (-not $WixBin) { throw "WiX 3.14.1 is required. Supply -WixBin or allow the pinned download." }
foreach ($tool in @("heat", "candle", "light")) {
  if (-not (Test-Path -LiteralPath (Join-Path $WixBin "$tool.exe"))) { throw "Missing WiX $tool.exe in $WixBin." }
}

$parent = Split-Path -Parent $OutputPath
New-Item -ItemType Directory -Path $parent -Force | Out-Null
$work = Join-Path $parent ("tezznative-msi-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
try {
  $payload = Join-Path $work "payload"
  $harvest = Join-Path $work "payload.wxs"
  $msi = Join-Path $work ([IO.Path]::GetFileName($OutputPath))
  $sdk = Join-Path $RepoRoot "tools/release/sdk_payload.py"
  $sdkArgs = @("stage", "--platform", "windows", "--arch", $Architecture, "--native-dir", $NativeDir,
               "--dependency-dir", $DependencyDir, "--output", $payload, "--network-meter")
  if ($CurlLibrary) { $sdkArgs += @("--curl-library", $CurlLibrary, "--curl-notices", $CurlNotices) }
  & python $sdk @sdkArgs
  if ($LASTEXITCODE -ne 0) { throw "Staging the Windows SDK failed." }

  & (Join-Path $WixBin "heat.exe") dir $payload -cg TezzNativePayload -dr INSTALLFOLDER -srd -sfrag -sreg -ag -var var.PayloadRoot -out $harvest
  if ($LASTEXITCODE -ne 0) { throw "WiX heat failed." }
  [xml]$xml = Get-Content -LiteralPath $harvest -Raw
  $ns = New-Object System.Xml.XmlNamespaceManager($xml.NameTable)
  $ns.AddNamespace("w", "http://schemas.microsoft.com/wix/2006/wi")
  $win64 = if ($Architecture -eq "x86") { "no" } else { "yes" }
  foreach ($component in $xml.SelectNodes("//w:Component", $ns)) { $component.SetAttribute("Win64", $win64) }
  $meter = $xml.SelectSingleNode('//w:File[@Source="$(var.PayloadRoot)\bin\network_meter.exe"]', $ns)
  if (-not $meter) { throw "WiX did not harvest the Network Meter executable." }
  $shortcut = $xml.CreateElement("Shortcut", $ns.LookupNamespace("w"))
  $shortcut.SetAttribute("Id", "TezzNativeNetworkMeter")
  $shortcut.SetAttribute("Name", "TezzNative Network Meter")
  $shortcut.SetAttribute("Directory", "ProgramMenuFolder")
  $shortcut.SetAttribute("Advertise", "yes")
  $null = $meter.AppendChild($shortcut)
  $xml.Save($harvest)

  $objDir = Join-Path $work "obj"
  New-Item -ItemType Directory -Path $objDir | Out-Null
  & (Join-Path $WixBin "candle.exe") -nologo -arch $Architecture "-dPayloadRoot=$payload" "-dProductVersion=$ProductVersion" "-dProductArch=$Architecture" -out "$objDir\\" (Join-Path $PSScriptRoot "TezzNative.wxs") $harvest
  if ($LASTEXITCODE -ne 0) { throw "WiX candle failed." }
  & (Join-Path $WixBin "light.exe") -nologo -out $msi (Join-Path $objDir "TezzNative.wixobj") (Join-Path $objDir "payload.wixobj")
  if ($LASTEXITCODE -ne 0) { throw "WiX light failed." }
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $msi).Hash.ToLowerInvariant()
  [IO.File]::WriteAllText("$msi.sha256", "$hash  $([IO.Path]::GetFileName($OutputPath))`n", [Text.Encoding]::ASCII)
  Move-Item -LiteralPath $msi -Destination $OutputPath -Force
  Move-Item -LiteralPath "$msi.sha256" -Destination "$OutputPath.sha256" -Force
  Write-Host "Built $OutputPath ($Architecture), SHA-256 $hash"
} finally {
  $resolved = (Resolve-Path -LiteralPath $work).Path
  if ($resolved.StartsWith($parent + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    Remove-Item -LiteralPath $resolved -Recurse -Force
  }
}
