param(
    [Parameter(Mandatory)][ValidateSet('arm64', 'x64', 'x86')][string]$Architecture,
    [Parameter(Mandatory)][string]$PackageDirectory
)

$ErrorActionPreference = 'Stop'
$id = 'tezz-desktop-starter'
$name = 'TezzNative Desktop Starter'
$packages = (Resolve-Path -LiteralPath $PackageDirectory).Path
$programs = $env:ProgramFiles
if ($Architecture -eq 'x86' -and ${env:ProgramFiles(x86)}) {
    $programs = ${env:ProgramFiles(x86)}
}
if ($Architecture -ne 'x86' -and $env:ProgramW6432) {
    $programs = $env:ProgramW6432
}
$install = Join-Path $programs $id
$shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) "$name.lnk"
$installer = Join-Path $env:WINDIR 'System32/msiexec.exe'

function Product-Version {
    Get-ItemProperty 'HKLM:/Software/Microsoft/Windows/CurrentVersion/Uninstall/*',
        'HKLM:/Software/WOW6432Node/Microsoft/Windows/CurrentVersion/Uninstall/*' -ErrorAction SilentlyContinue |
        Where-Object DisplayName -eq $name |
        ForEach-Object DisplayVersion
}

function Run-Msi([string]$Action, [string]$Version, [string]$Step) {
    $package = Join-Path $packages "$id-$Version-windows-$Architecture.msi"
    $log = Join-Path $packages "desktop-$Architecture-$Step.log"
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
    $file = Join-Path $packages "$id-$version-windows-$Architecture.msi"
    $hash = ((Get-Content -LiteralPath "$file.sha256" -Raw) -split '\s+')[0]
    if ($hash -ne (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash) {
        throw "Checksum mismatch for $file"
    }
}

try {
    if ((Run-Msi '/i' '1.0.0' 'install') -ne 0) { throw 'Desktop starter installation failed' }
    Confirm-Installed '1.0.0' 'Desktop Starter'
    if ((Run-Msi '/i' '1.0.1' 'upgrade') -ne 0) { throw 'Desktop starter upgrade failed' }
    Confirm-Installed '1.0.1' 'Desktop Starter Upgrade'
    if ((Run-Msi '/i' '1.0.0' 'downgrade') -ne 1603) { throw 'Expected MSI to reject the downgrade' }
    $downgradeLog = Join-Path $packages "desktop-$Architecture-downgrade.log"
    if (!(Select-String -LiteralPath $downgradeLog -SimpleMatch 'A newer version of this application is already installed.' -Quiet)) {
        throw 'MSI failed for a reason other than its downgrade rule'
    }
    Confirm-Installed '1.0.1' 'Desktop Starter Upgrade'
    if ((Run-Msi '/x' '1.0.1' 'uninstall') -ne 0) { throw 'Desktop starter uninstall failed' }
    if (@(Product-Version).Count -or (Test-Path -LiteralPath $install) -or (Test-Path -LiteralPath $shortcut)) {
        throw 'Desktop starter files or registration remained after uninstall'
    }
    Write-Output "PASS $Architecture install, runtime, asset upgrade, downgrade rejection, and uninstall"
} finally {
    foreach ($remaining in @(Product-Version)) {
        if ($remaining -eq '1.0.0' -or $remaining -eq '1.0.1') {
            $null = Run-Msi '/x' $remaining 'cleanup'
        }
    }
}
