param(
  [ValidateSet('install', 'update', 'reinstall', 'uninstall', 'check')]
  [string]$Mode = 'install',
  [switch]$Uninstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
if ($Uninstall) { $Mode = 'uninstall' }

$architecture = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $architecture = $env:PROCESSOR_ARCHITEW6432 }
if ($architecture -ne 'AMD64') {
  throw "This installer requires x64 Windows. Detected architecture: $architecture."
}

$binaryName = 'tezznative-x64.msi'
$baseUrl = if ($env:TEZZ_INSTALL_BASE) { $env:TEZZ_INSTALL_BASE.TrimEnd('/') } else { 'https://tezznative.org/download' }
$registry = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', 'Registry64')
$installedPath = $null
$installedProduct = $null
try {
  $key = $registry.OpenSubKey('SOFTWARE\TezzCorp\TezzNative')
  if ($key) {
    try {
      $installedPath = $key.GetValue('InstallDir')
      $installedProduct = $key.GetValue('ProductCode')
    } finally { $key.Dispose() }
  }
} finally { $registry.Dispose() }

function Get-MsiProductCode([string]$Path) {
  $installer = $database = $view = $record = $null
  try {
    $installer = New-Object -ComObject WindowsInstaller.Installer
    $database = $installer.GetType().InvokeMember('OpenDatabase', 'InvokeMethod', $null, $installer, @($Path, 0))
    $query = 'SELECT `Value` FROM `Property` WHERE `Property` = ''ProductCode'''
    $view = $database.GetType().InvokeMember('OpenView', 'InvokeMethod', $null, $database, @($query))
    $view.GetType().InvokeMember('Execute', 'InvokeMethod', $null, $view, $null) | Out-Null
    $record = $view.GetType().InvokeMember('Fetch', 'InvokeMethod', $null, $view, $null)
    $record.GetType().InvokeMember('StringData', 'GetProperty', $null, $record, @(1))
  } finally {
    foreach ($object in @($record, $view, $database, $installer)) {
      if ($object) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($object) }
    }
  }
}

function Invoke-WindowsInstaller([string[]]$Arguments) {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
  $principal = New-Object Security.Principal.WindowsPrincipal($identity)
  $log = Join-Path ([IO.Path]::GetTempPath()) ("tezznative-msi-" + [guid]::NewGuid().ToString('N') + '.log')
  $options = @{
    FilePath = 'msiexec.exe'
    ArgumentList = $Arguments + @('/l*v', "`"$log`"")
    PassThru = $true
    Wait = $true
    WindowStyle = 'Hidden'
  }
  if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { $options.Verb = 'RunAs' }
  $result = Start-Process @options
  if ($result.ExitCode -notin @(0, 1641, 3010)) { throw "Windows Installer failed with exit code $($result.ExitCode). See $log" }
  if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log -Force }
  if ($result.ExitCode -ne 0) { Write-Host 'Windows Installer requested a restart.' }
}

if ($Mode -eq 'check') {
  if ($installedPath) {
    $version = Get-Content -LiteralPath (Join-Path $installedPath 'version.json') -Raw | ConvertFrom-Json
    Write-Host "TezzNative $($version.version) is installed at $installedPath."
  } else {
    Write-Host 'The TezzNative x64 MSI is available to install.'
  }
  return
}

if ($Mode -eq 'uninstall') {
  if ($installedProduct -match '^\{[\da-f-]{36}\}$') {
    Invoke-WindowsInstaller @('/x', $installedProduct, '/qn', '/norestart')
    Write-Host 'TezzNative MSI uninstall complete.'
  } elseif ($installedPath) {
    throw 'Use Windows Installed Apps to remove this older TezzNative installation.'
  } else {
    Write-Host 'TezzNative MSI is already absent.'
  }
  return
}

$nonce = [guid]::NewGuid().ToString('N')
$download = Join-Path ([IO.Path]::GetTempPath()) "tezznative-$nonce"
New-Item -ItemType Directory -Path $download | Out-Null
$msi = Join-Path $download $binaryName
try {
  $checksum = Invoke-WebRequest -UseBasicParsing -Uri "$baseUrl/$binaryName.sha256?release=$nonce"
  $checksumText = if ($checksum.Content -is [byte[]]) { [Text.Encoding]::ASCII.GetString($checksum.Content) } else { [string]$checksum.Content }
  $expected = ($checksumText.Trim() -split '\s+')[0]
  if ($expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'Invalid TezzNative MSI SHA-256 checksum.' }
  Invoke-WebRequest -UseBasicParsing -Uri "$baseUrl/${binaryName}?release=$nonce" -OutFile $msi
  if ((Get-FileHash -LiteralPath $msi -Algorithm SHA256).Hash -ne $expected) {
    throw 'TezzNative MSI SHA-256 verification failed.'
  }

  $arguments = @('/i', "`"$msi`"", '/qn', '/norestart')
  if ($Mode -eq 'reinstall' -and $installedProduct -and (Get-MsiProductCode $msi) -eq $installedProduct) {
    $arguments += 'REINSTALL=ALL', 'REINSTALLMODE=vamus'
  }
  Invoke-WindowsInstaller $arguments
  Write-Host 'TezzNative installation complete. Open a new terminal and run tezz --version.'
} finally {
  if (Test-Path -LiteralPath $msi) { Remove-Item -LiteralPath $msi -Force }
  Remove-Item -LiteralPath $download
}
