# Exercise real Windows Installer transactions on private copies of two SDKs.
# Run from Windows PowerShell with WiX 3.14.1. The input packages are read-only.
param(
    [Parameter(Mandatory)][string]$Previous,
    [Parameter(Mandatory)][string]$Candidate,
    [switch]$PerUser,
    [string]$WixBin = "$env:LOCALAPPDATA/TezzNative/build-tools/wix-3.14.1"
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
Add-Type -Path (Join-Path $WixBin 'Microsoft.Deployment.WindowsInstaller.dll')
function New-MsiGuid { [guid]::NewGuid().ToString('B').ToUpperInvariant() }
function Read-MsiIdentity([string]$Path) {
    $db = [Microsoft.Deployment.WindowsInstaller.Database]::new($Path)
    try {
        $version = $db.ExecutePropertyQuery('ProductVersion')
        $upgrade = $db.ExecutePropertyQuery('UpgradeCode')
        if ($upgrade -ne '{63C89217-395F-4B08-90ED-0B45D52F8310}' -or $version -notmatch '^\d+\.\d+\.\d+$') {
            throw 'Expected a TezzNative SDK MSI.'
        }
        if ($db.Tables.Contains('CustomAction') -or $db.CountRows('Upgrade') -ne 2) { throw 'Unexpected installer schema.' }
        $remove = $db.ExecuteScalar("SELECT Sequence FROM InstallExecuteSequence WHERE Action='RemoveExistingProducts'")
        $start = $db.ExecuteScalar("SELECT Sequence FROM InstallExecuteSequence WHERE Action='InstallInitialize'")
        $components = $db.ExecuteScalar("SELECT Sequence FROM InstallExecuteSequence WHERE Action='ProcessComponents'")
        $files = $db.ExecuteQuery('SELECT `File`,`FileName` FROM `File`')
        $manifestId = $null
        for ($i=1; $i -lt $files.Count; $i+=2) {
            if (($files[$i] -split '\|')[-1] -eq 'sdk-manifest.json') {
                if ($manifestId) { throw 'Ambiguous SDK manifest.' }
                $manifestId = $files[$i-1]
            }
        }
        if (!$manifestId) { throw 'Missing SDK manifest.' }
        $digest = $db.ExecuteQuery("SELECT HashPart1,HashPart2,HashPart3,HashPart4 FROM MsiFileHash WHERE File_='$manifestId'")
        if ($digest.Count -ne 4) { throw 'Missing MSI file hash for the SDK manifest.' }
        [pscustomobject]@{
            Version=$version; Product=$db.ExecutePropertyQuery('ProductCode'); Package=$db.SummaryInfo.RevisionNumber
            ManifestHash=($digest -join ','); FileCount=$db.CountRows('File')
            Platform=$db.SummaryInfo.Template; Transactional=($start -lt $remove -and $remove -lt $components)
        }
    } finally { $db.Dispose() }
}
$Previous = (Resolve-Path -LiteralPath $Previous).Path
$Candidate = (Resolve-Path -LiteralPath $Candidate).Path
$old = Read-MsiIdentity $Previous
$new = Read-MsiIdentity $Candidate
if ($old.Platform -ne $new.Platform -or $old.Version -ne $new.Version -or $old.Product -eq $new.Product -or
    $old.Package -eq $new.Package -or !$new.Transactional) {
    throw 'Expected distinct, same-version packages of one architecture with transactional replacement.'
}
$tag = 'TezzUpgrade' + [guid]::NewGuid().ToString('N')
$work = Join-Path $env:TEMP $tag
$target = Join-Path $env:LOCALAPPDATA $tag
$family = New-MsiGuid
$components = @{}
$first = New-MsiGuid
$second = New-MsiGuid
$broken = New-MsiGuid
$scope = 'User'
$registry = "HKCU:\Software\$tag"
if (!$PerUser) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (![Security.Principal.WindowsPrincipal]::new($identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Use an elevated Windows PowerShell for the machine-wide rollback test or -PerUser for the replacement test.'
    }
    $scope = 'Machine'
    $target = Join-Path $env:ProgramFiles $tag
    $registry = "HKLM:\Software\$tag"
    if ($new.Platform -like 'Intel;*' -and [Environment]::Is64BitOperatingSystem) {
        $target = Join-Path ${env:ProgramFiles(x86)} $tag
        $registry = "HKLM:\Software\WOW6432Node\$tag"
    }
}
New-Item -ItemType Directory -Path $work | Out-Null
Write-Host "Testing $($new.Platform) $($new.Version). Logs in $work"

function New-PrivateMsi([string]$Source, [string]$Name, [string]$Code) {
    $copy = Join-Path $work "$Name.msi"
    Copy-Item -LiteralPath $Source -Destination $copy
    $db = [Microsoft.Deployment.WindowsInstaller.Database]::new($copy, [Microsoft.Deployment.WindowsInstaller.DatabaseOpenMode]::Transact)
    try {
        # Keep the cabinet, feature/component graph, version comparisons and action order.
        # Separate all identities and destinations from installed products and the machine PATH.
        $db.SummaryInfo.RevisionNumber = New-MsiGuid

        $db.Execute("UPDATE Property SET Value='$tag' WHERE Property='ProductName' OR Property='ARPPRODUCTNAME'")
        $db.Execute("UPDATE Property SET Value='$Code' WHERE Property='ProductCode'")
        $db.Execute("UPDATE Property SET Value='$family' WHERE Property='UpgradeCode'")
        $db.Execute("UPDATE Shortcut SET Directory_='INSTALLFOLDER',Name='$tag'")
        $db.Execute("UPDATE Directory SET DefaultDir='$tag' WHERE Directory='INSTALLFOLDER'")
        $db.Execute("UPDATE Registry SET ``Key``='Software\$tag'")
        if ($PerUser) {
            $db.SummaryInfo.WordCount = $db.SummaryInfo.WordCount -bor 8
            $db.Execute("DELETE FROM Property WHERE Property='ALLUSERS'")
            $db.Execute("INSERT INTO Directory (Directory,Directory_Parent,DefaultDir) VALUES ('LocalAppDataFolder','TARGETDIR','.')")
            $db.Execute("UPDATE Directory SET Directory_Parent='LocalAppDataFolder' WHERE Directory='INSTALLFOLDER'")
            $db.Execute('UPDATE Registry SET Root=1')
            $db.Execute("UPDATE Environment SET Name='=-$tag'")
        } else {
            $db.Execute("UPDATE Environment SET Name='=-*$tag'")
        }
        foreach ($guid in $db.ExecuteStringQuery('SELECT ComponentId FROM Component')) {
            if (!$components.ContainsKey($guid)) { $components[$guid] = New-MsiGuid }
            $db.Execute("UPDATE Component SET ComponentId='$($components[$guid])' WHERE ComponentId='$guid'")
        }
        # UpgradeCode is a primary key. Reinsert the two original predicates with the private family.
        $rows = $db.ExecuteQuery('SELECT * FROM `Upgrade`')
        $db.Execute('DELETE FROM `Upgrade`')
        for ($n=0; $n -lt 14; $n+=7) {
            $property = $rows[$n+6]
            $flags = $rows[$n+4]
            $bound = 'VersionMax'
            $version = $rows[$n+2]
            if ($property -eq 'WIX_DOWNGRADE_DETECTED') {
                $bound = 'VersionMin'
                $version = $rows[$n+1]
                if ($flags -ne 2 -or $rows[$n+2]) { throw 'Invalid newer-version detection.' }
            } elseif ($property -ne 'WIX_UPGRADE_DETECTED' -or $flags -ne 513 -or $rows[$n+1]) {
                throw 'Missing inclusive same-version upgrade.'
            }
            if ($version -ne $new.Version -or $rows[$n+3] -or $rows[$n+5] -or $rows[$n] -ne '{63C89217-395F-4B08-90ED-0B45D52F8310}') {
                throw 'Unexpected upgrade predicate.'
            }
            $db.Execute("INSERT INTO ``Upgrade`` (UpgradeCode,$bound,Attributes,ActionProperty) VALUES ('$family','$version',$flags,'$property')")
        }
        if ($Name -eq 'broken') { $db.Execute("UPDATE Media SET Cabinet='#Missing.cab'") }
        $db.Commit()
    } finally { $db.Dispose() }
}
function Invoke-TestMsi([string]$Name, [string]$Arguments, [int]$Expected=0) {
    $log = Join-Path $work "$Name.log"
    $process = Start-Process -WindowStyle Hidden -Wait -PassThru -FilePath msiexec.exe -ArgumentList "$Arguments /qn /norestart /L*v `"$log`""
    if ($process.ExitCode -ne $Expected) { throw "$Name returned $($process.ExitCode), expected $Expected. See $log" }
}
function Assert-Installed([string]$Code, $Expected) {
    $products = @([Microsoft.Deployment.WindowsInstaller.ProductInstallation]::GetRelatedProducts($family))
    if ($products.Count -ne 1 -or $products[0].ProductCode -ne $Code) { throw 'Unexpected related products.' }
    $state = Get-ItemProperty -LiteralPath $registry
    if ($state.ProductCode -ne $Code -or $state.InstallDir.TrimEnd('\') -ne $target) { throw 'Wrong installation registry values.' }
    if ([Environment]::GetEnvironmentVariable($tag,$scope) -ne "$target\bin") { throw 'Missing or duplicated environment entry.' }
    if (!(Test-Path -LiteralPath "$target\bin\tezzc.exe")) { throw 'Missing compiler.' }
    # Verify the manifest against the input MSI before trusting its inventory.
    $manifest = Join-Path $target 'sdk-manifest.json'
    $digest = [int[]]::new(4)
    [Microsoft.Deployment.WindowsInstaller.Installer]::GetFileHash($manifest,$digest)
    if (($digest -join ',') -ne $Expected.ManifestHash) { throw 'Installed manifest differs from the expected SDK.' }
    $sdk = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    $count = 0
    foreach ($entry in $sdk.files.PSObject.Properties) {
        $file = [IO.Path]::GetFullPath((Join-Path $target $entry.Name))
        if (!$file.StartsWith("$target\", [StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid manifest path.' }
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $entry.Value) {
            throw "SDK content mismatch for $($entry.Name)."
        }
        $count++
    }
    if ($sdk.version -ne $Expected.Version -or $count + 1 -ne $Expected.FileCount) { throw 'Unexpected SDK inventory.' }
    Write-Host "PASS manifest and $count SDK file hashes"
}
New-PrivateMsi $Previous 'previous' $first
if (!$PerUser) { New-PrivateMsi $Candidate 'broken' $broken }
New-PrivateMsi $Candidate 'candidate' $second
try {
    Invoke-TestMsi 'install' "/i `"$work\previous.msi`""
    Assert-Installed $first $old
    if (!$PerUser) {
        Invoke-TestMsi 'rollback' "/i `"$work\broken.msi`"" 1603
        if (!(Select-String -LiteralPath "$work\rollback.log" -Pattern 'RemoveExistingProducts.*Return value 1' -Quiet) -or
            !(Select-String -LiteralPath "$work\rollback.log" -Pattern 'Missing\.cab' -Quiet)) {
            throw 'Rollback did not restore the original SDK after removal.'
        }
        Assert-Installed $first $old
        Write-Host 'PASS forced rollback after removal'
    }
    Invoke-TestMsi 'upgrade' "/i `"$work\candidate.msi`""
    Assert-Installed $second $new
    # Only the private test product's file is moved. Keep it with the logs.
    Move-Item -LiteralPath "$target\lib\tzgui.tn" -Destination "$work\before-repair.tn"
    Invoke-TestMsi 'repair' "/fa $second"
    Assert-Installed $second $new
} finally {
    foreach ($product in [Microsoft.Deployment.WindowsInstaller.ProductInstallation]::GetRelatedProducts($family)) {
        if ($product.ProductCode -in @($first,$second,$broken)) {
            Invoke-TestMsi "remove-$($product.ProductCode)" "/x $($product.ProductCode)"
        }
    }
}
if ((Test-Path -LiteralPath $target) -or (Test-Path -LiteralPath $registry) -or [Environment]::GetEnvironmentVariable($tag,$scope) -or
    @([Microsoft.Deployment.WindowsInstaller.ProductInstallation]::GetRelatedProducts($family)).Count -ne 0) {
    throw 'Uninstall left test resources behind.'
}
foreach ($name in 'previous.msi','broken.msi','candidate.msi','before-repair.tn') {
    $copy = Join-Path $work $name
    if (Test-Path -LiteralPath $copy) { Remove-Item -LiteralPath $copy }
}
Write-Host "PASS $($new.Platform) install, replacement, missing-file repair and removal."
