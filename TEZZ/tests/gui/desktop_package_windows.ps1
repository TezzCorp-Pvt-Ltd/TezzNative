param(
    [Parameter(Mandatory)][ValidateSet('arm64', 'x64', 'x86')][string]$Architecture,
    [Parameter(Mandatory)][string]$PackageDirectory,
    [ValidateSet('AllUsers', 'CurrentUser')][string]$InstallScope = 'AllUsers',
    [ValidatePattern('^[a-z][a-z0-9-]{1,62}$')][string]$AppId = 'tezz-desktop-starter',
    [string]$DisplayName
)

$ErrorActionPreference = 'Stop'
$id = $AppId
if ($id -match '^(con|prn|aux|nul|com[1-9]|lpt[1-9])$') { throw 'The app ID is a reserved Windows device name.' }
$name = $DisplayName
if (!$name) {
    $name = 'TezzNative Desktop Starter'
    if ($InstallScope -eq 'CurrentUser') { $name += ' (Current User)' }
}
if ($name.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or $name -in '.', '..') {
    throw 'The display name must be valid as a Start menu shortcut name.'
}
if ($InstallScope -eq 'AllUsers') {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'The all-users MSI lifecycle requires an elevated PowerShell session.'
    }
}
$packages = (Resolve-Path -LiteralPath $PackageDirectory).Path
$suffix = ''
$menuFolder = 'CommonPrograms'
$context = 4
$programs = $env:ProgramFiles
if ($Architecture -eq 'x86' -and ${env:ProgramFiles(x86)}) {
    $programs = ${env:ProgramFiles(x86)}
}
if ($Architecture -ne 'x86' -and $env:ProgramW6432) {
    $programs = $env:ProgramW6432
}
if ($InstallScope -eq 'CurrentUser') {
    $suffix = '-user'
    $menuFolder = 'Programs'
    $context = 3
    $programs = $env:LOCALAPPDATA
}
$install = Join-Path $programs $id
$shortcut = Join-Path ([Environment]::GetFolderPath($menuFolder)) "$name.lnk"
$installer = Join-Path $env:WINDIR 'System32/msiexec.exe'
$engine = New-Object -ComObject WindowsInstaller.Installer

function Package-Value($Database, [string]$Query) {
    $view = $Database.GetType().InvokeMember('OpenView', 'InvokeMethod', $null, $Database, @($Query))
    try {
        $null = $view.GetType().InvokeMember('Execute', 'InvokeMethod', $null, $view, @())
        $record = $view.GetType().InvokeMember('Fetch', 'InvokeMethod', $null, $view, @())
        if ($record) {
            $record.GetType().InvokeMember('StringData', 'GetProperty', $null, $record, @(1))
        }
    } finally {
        $null = $view.GetType().InvokeMember('Close', 'InvokeMethod', $null, $view, @())
    }
}

function Confirm-Package([string]$Package, [string]$Version) {
    $database = $engine.GetType().InvokeMember('OpenDatabase', 'InvokeMethod', $null, $engine, @($Package, 0))
    $title = Package-Value $database 'SELECT `Value` FROM `Property` WHERE `Property` = ''ProductName'''
    $release = Package-Value $database 'SELECT `Value` FROM `Property` WHERE `Property` = ''ProductVersion'''
    $scope = Package-Value $database 'SELECT `Value` FROM `Property` WHERE `Property` = ''ALLUSERS'''
    $directory = Package-Value $database 'SELECT `DefaultDir` FROM `Directory` WHERE `Directory` = ''DesktopInstall'''
    if ($title -ne $name -or $release -ne $Version -or !$directory -or $directory.Split('|')[-1] -ne $id) {
        throw "Unexpected product identity in $Package"
    }
    if (($InstallScope -eq 'AllUsers' -and $scope -ne '1') -or ($InstallScope -eq 'CurrentUser' -and $scope)) {
        throw "Unexpected installation scope in $Package"
    }
}

function Product-Version {
    $products = $engine.GetType().InvokeMember('ProductsEx', 'GetProperty', $null, $engine, @('', '', $context))
    foreach ($product in $products) {
        $type = $product.GetType()
        $title = $type.InvokeMember('InstallProperty', 'GetProperty', $null, $product, @('ProductName'))
        if ($title -eq $name) {
            $type.InvokeMember('InstallProperty', 'GetProperty', $null, $product, @('VersionString'))
        }
    }
}

function Run-Msi([string]$Action, [string]$Version, [string]$Step) {
    $package = Join-Path $packages "$id-$Version-windows-$Architecture$suffix.msi"
    $log = Join-Path $packages "desktop-$Architecture$suffix-$Step.log"
    $arguments = '{0} "{1}" /quiet /norestart /l*v "{2}"' -f $Action, $package, $log
    (Start-Process $installer -ArgumentList $arguments -Wait -PassThru -WindowStyle Hidden).ExitCode
}

function Confirm-Installed([string]$Version, [string]$Caption) {
    $versions = @(Product-Version)
    if ($versions.Count -ne 1 -or $versions[0] -ne $Version) {
        throw "Expected one installed version $Version. Found $($versions -join ', ')."
    }
    foreach ($entry in @("$id.exe", 'tnrt.dll', 'assets/theme.tcss', 'assets/caption.txt')) {
        if (!(Test-Path -LiteralPath (Join-Path $install $entry) -PathType Leaf)) {
            throw "Missing installed file $entry"
        }
    }
    $value = [IO.File]::ReadAllText((Join-Path $install 'assets/caption.txt')).Trim()
    if ($value -ne $Caption) { throw "Expected installed caption $Caption. Found $value." }
    if (!(Test-Path -LiteralPath $shortcut -PathType Leaf)) { throw 'Missing Start menu shortcut' }
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    if (![string]::Equals($link.WorkingDirectory.TrimEnd('\'), $install, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unexpected Start menu working directory $($link.WorkingDirectory)"
    }
    $options = @{
        FilePath = Join-Path $install "$id.exe"
        ArgumentList = '--verify-assets'
        WorkingDirectory = $install
        PassThru = $true
        WindowStyle = 'Hidden'
    }
    $app = Start-Process @options
    if (!$app.WaitForExit(15000)) {
        Stop-Process -Id $app.Id -ErrorAction SilentlyContinue
        throw 'Installed app asset check timed out'
    }
    if ($app.ExitCode -ne 0) { throw "Installed app asset check returned $($app.ExitCode)" }
}

if (@(Product-Version).Count -or (Test-Path -LiteralPath $install) -or (Test-Path -LiteralPath $shortcut)) {
    throw 'Use a test system without a registered Desktop Starter or its installation files.'
}
foreach ($version in '1.0.0', '1.0.1') {
    $file = Join-Path $packages "$id-$version-windows-$Architecture$suffix.msi"
    $hash = ((Get-Content -LiteralPath "$file.sha256" -Raw) -split '\s+')[0]
    if ($hash -ne (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash) {
        throw "Checksum mismatch for $file"
    }
    Confirm-Package $file $version
}

try {
    if ((Run-Msi '/i' '1.0.0' 'install') -ne 0) { throw 'Desktop starter installation failed' }
    Confirm-Installed '1.0.0' 'Desktop Starter'
    if ((Run-Msi '/i' '1.0.1' 'upgrade') -ne 0) { throw 'Desktop starter upgrade failed' }
    Confirm-Installed '1.0.1' 'Desktop Starter Upgrade'
    Remove-Item -LiteralPath (Join-Path $install 'tnrt.dll')
    if ((Run-Msi '/fa' '1.0.1' 'repair') -ne 0) { throw 'Desktop starter repair failed' }
    Confirm-Installed '1.0.1' 'Desktop Starter Upgrade'
    if ((Run-Msi '/i' '1.0.0' 'downgrade') -ne 1603) { throw 'Expected MSI to reject the downgrade' }
    $downgradeLog = Join-Path $packages "desktop-$Architecture$suffix-downgrade.log"
    if (!(Select-String -LiteralPath $downgradeLog -SimpleMatch 'A newer version of this application is already installed.' -Quiet)) {
        throw 'MSI failed for a reason other than its downgrade rule'
    }
    Confirm-Installed '1.0.1' 'Desktop Starter Upgrade'
    if ((Run-Msi '/x' '1.0.1' 'uninstall') -ne 0) { throw 'Desktop starter uninstall failed' }
    if (@(Product-Version).Count -or (Test-Path -LiteralPath $install) -or (Test-Path -LiteralPath $shortcut)) {
        throw 'Desktop starter files or registration remained after uninstall'
    }
    if ($context -eq 3 -and (Test-Path -LiteralPath "HKCU:/Software/TezzNative/DesktopApps/$id")) {
        throw 'Current-user component registry keys remained after uninstall'
    }
    Write-Output "PASS $Architecture $InstallScope install, runtime, upgrade, repair, downgrade rejection, and uninstall"
} finally {
    foreach ($remaining in @(Product-Version)) {
        if ($remaining -eq '1.0.0' -or $remaining -eq '1.0.1') {
            $null = Run-Msi '/x' $remaining 'cleanup'
        }
    }
}
