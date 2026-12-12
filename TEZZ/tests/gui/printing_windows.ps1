param(
    [Parameter(Mandatory)][string]$Program,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$NotificationProbe,
    [string]$PdfInfo,
    [ValidateCount(2,2)][int[]]$ExpectedPageSize = @(595, 842)
)

$ErrorActionPreference = 'Stop'
$programPath = (Resolve-Path -LiteralPath $Program).Path
$printers = @(Get-Printer)
if ($printers.Count -ne 1 -or $printers[0].Name -ne 'Microsoft Print to PDF') {
    throw 'Use a test account with Microsoft Print to PDF as its sole printer.'
}
$output = New-Item -ItemType Directory -Force $OutputDirectory
$pdf = Join-Path $output.FullName ("print-$([guid]::NewGuid().ToString('N')).pdf")

Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
if (!('PrintFixtureWindows' -as [type])) {
  Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class PrintFixtureWindows {
    private delegate bool Visitor(IntPtr window, IntPtr context);
    [DllImport("user32.dll")] private static extern bool EnumWindows(Visitor visit, IntPtr context);
    [DllImport("user32.dll")] private static extern bool EnumChildWindows(IntPtr window, Visitor visit, IntPtr context);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")] private static extern IntPtr GetDlgItem(IntPtr window, int id);
    [DllImport("user32.dll")] private static extern int GetDlgCtrlID(IntPtr window);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetClassName(IntPtr window, StringBuilder text, int cap);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetWindowText(IntPtr window, StringBuilder text, int cap);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr SendMessageTimeout(IntPtr window, uint message, IntPtr wparam, string text, uint flags, uint timeout, out IntPtr value);
    [DllImport("user32.dll")] private static extern bool PostMessage(IntPtr window, uint message, IntPtr wparam, IntPtr lparam);

    public static IntPtr Find(int process, string title) {
        IntPtr result = IntPtr.Zero;
        EnumWindows((window, _) => {
            uint pid;
            GetWindowThreadProcessId(window, out pid);
            if (pid != process || !IsWindowVisible(window)) return true;
            var current = new StringBuilder(128);
            GetWindowText(window, current, current.Capacity);
            if (current.ToString() != title) return true;
            result = window;
            return false;
        }, IntPtr.Zero);
        return result;
    }

    public static bool SetDestination(IntPtr dialog, string path) {
        IntPtr edit = IntPtr.Zero;
        EnumChildWindows(dialog, (window, _) => {
            if (GetDlgCtrlID(window) != 1001 && GetDlgCtrlID(window) != 0x480) return true;
            var name = new StringBuilder(32);
            GetClassName(window, name, name.Capacity);
            if (name.ToString() != "Edit" || !IsWindowVisible(window)) return true;
            edit = window;
            return false;
        }, IntPtr.Zero);
        IntPtr result;
        return edit != IntPtr.Zero &&
            SendMessageTimeout(edit, 0x000c, IntPtr.Zero, path, 2, 2500, out result) != IntPtr.Zero && result != IntPtr.Zero;
    }

    public static bool Reply(IntPtr dialog, int id) {
        IntPtr button = GetDlgItem(dialog, id);
        return button != IntPtr.Zero && PostMessage(dialog, 0x0111, new IntPtr(id), button);
    }
}
'@
}

$element = [System.Windows.Automation.AutomationElement]
$desktop = $element::RootElement
$children = [System.Windows.Automation.TreeScope]::Children
$descendants = [System.Windows.Automation.TreeScope]::Descendants

function Find-Element($Root, $Scope, $Property, [string]$Value) {
    $condition = [System.Windows.Automation.PropertyCondition]::new($Property, $Value)
    $Root.FindFirst($Scope, $condition)
}

function Wait-PrintElement([scriptblock]$Probe, [string]$Label) {
    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    do {
        try { $result = & $Probe } catch [System.Windows.Automation.ElementNotAvailableException] { $result = $null }
        if ($result) { return $result }
        if ($app.HasExited) { throw "Preview exited $($app.ExitCode) while waiting for $Label" }
        Start-Sleep -Milliseconds 120
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Missing $Label"
}

function Invoke-PrintElement([scriptblock]$Find, [string]$Label) {
    $button = Wait-PrintElement { $item = & $Find; if ($item -and $item.Current.IsEnabled) { $item } } $Label
    $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Find-SystemPrintDialog {
    $legacy = [PrintFixtureWindows]::Find($app.Id, 'Print')
    if ($legacy -ne [IntPtr]::Zero) { return $element::FromHandle($legacy) }
    Find-Element $desktop $children $element::NameProperty 'Printing from Win32 application - Print'
}

function Open-SystemPrintDialog {
    Invoke-PrintElement { Find-Element $window $descendants $element::NameProperty 'Print' } 'preview Print button'
    Wait-PrintElement { Find-SystemPrintDialog } 'Windows Print dialog'
}

function Open-PrintDestination {
    $dialog = Open-SystemPrintDialog
    Invoke-PrintElement {
        $button = Find-Element $dialog $descendants $element::AutomationIdProperty 'PrintButton'
        if ($button) { return $button }
        Find-Element $dialog $descendants $element::AutomationIdProperty '1'
    } 'system Print button'
    Wait-PrintElement {
        $handle = [PrintFixtureWindows]::Find($app.Id, 'Save Print Output As')
        if ($handle -ne [IntPtr]::Zero) { $handle }
    } 'printer destination'
}

if (Find-Element $desktop $children $element::NameProperty 'Printing from Win32 application - Print') {
    throw 'Close the existing Windows print dialog before running this fixture.'
}
$launch = [Diagnostics.ProcessStartInfo]::new($programPath)
$launch.WorkingDirectory = $output.FullName
$launch.UseShellExecute = $false
$launch.CreateNoWindow = $true
$app = [Diagnostics.Process]::Start($launch)
$listener = $null
try {
    $window = Wait-PrintElement {
        $handle = [PrintFixtureWindows]::Find($app.Id, 'Print preview')
        if ($handle -ne [IntPtr]::Zero) { $element::FromHandle($handle) }
    } 'print preview'
    if ($NotificationProbe) {
        $probe = (Resolve-Path -LiteralPath $NotificationProbe).Path
        $log = Join-Path $output.FullName ('announcements-' + [IO.Path]::GetFileNameWithoutExtension($pdf) + '.log')
        $listener = Start-Process $probe -WindowStyle Hidden -ArgumentList @([string]$app.Id, '--print-preview') `
            -RedirectStandardOutput $log -PassThru
        $null = $listener.Handle
        $null = Wait-PrintElement { (Get-Content -LiteralPath $log -Raw -ErrorAction SilentlyContinue) -match 'listener ready' } 'notification listener'
    }
    Invoke-PrintElement { Find-Element $window $descendants $element::NameProperty 'Next' } 'next page'
    $null = Wait-PrintElement { Find-Element $window $descendants $element::NameProperty 'Page 2 of 2' } 'second page'
    Invoke-PrintElement { Find-Element $window $descendants $element::NameProperty 'All pages' } 'page scope'

    $destination = Open-PrintDestination
    if (![PrintFixtureWindows]::Reply($destination, 2)) { throw 'Could not cancel the destination dialog.' }
    $null = Wait-PrintElement { Find-Element $window $descendants $element::NameProperty 'Cancelled' } 'cancel status'

    $destination = Open-PrintDestination
    if (![PrintFixtureWindows]::SetDestination($destination, $pdf)) { throw 'The printer file name field was unavailable.' }
    if (![PrintFixtureWindows]::Reply($destination, 1)) { throw 'Could not submit the destination dialog.' }
    $null = Wait-PrintElement { Find-Element $window $descendants $element::NameProperty 'Sent to the print service' } 'print status'

    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    while ((!(Test-Path -LiteralPath $pdf -PathType Leaf) -or (Get-Item -LiteralPath $pdf).Length -eq 0) -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Milliseconds 150
    }
    $bytes = [IO.File]::ReadAllBytes($pdf)
    if ($bytes.Length -lt 1024 -or [Text.Encoding]::ASCII.GetString($bytes, 0, 5) -ne '%PDF-') {
        throw 'Microsoft Print to PDF did not produce a document.'
    }
    if ($PdfInfo) {
        $details = (& $PdfInfo $pdf) -join "`n"
        if ($LASTEXITCODE -ne 0) { throw "Could not inspect the printed PDF. See $pdf" }
        $size = [regex]::Match($details, '(?m)^Page size:[ \t]+([\d.]+) x ([\d.]+) pts')
        if ($details -notmatch '(?m)^Pages:[ \t]+1[ \t]*$' -or !$size.Success) {
            throw "Expected a one-page PDF with a readable page size. See $pdf"
        }
        $w = [double]$size.Groups[1].Value
        $h = [double]$size.Groups[2].Value
        if ($details -match '(?m)^Page rot:[ \t]+(90|270)[ \t]*$') {
            $w, $h = $h, $w
        }
        if ([Math]::Abs($w - $ExpectedPageSize[0]) -gt 1 -or [Math]::Abs($h - $ExpectedPageSize[1]) -gt 1) {
            throw "Expected $($ExpectedPageSize -join ' x ') points. Printed $w x $h. See $pdf"
        }
        Write-Output "PASS one-page PDF at $w x $h points"
    }
    if ($listener) {
        if (!$listener.WaitForExit(5000) -or $listener.ExitCode -ne 0) { throw "Missing print announcements. See $log" }
        Write-Output 'PASS UI Automation page, cancellation and submission announcements'
    }
    Write-Output 'PASS Windows print destination cancellation and submission'
    Write-Output $pdf
} finally {
    if ($listener) {
        if (!$listener.HasExited) { $listener.Kill(); $listener.WaitForExit() }
        $listener.Dispose()
    }
    if (!$app.HasExited) {
        $null = $app.CloseMainWindow()
        if (!$app.WaitForExit(3000)) { $app.Kill(); $app.WaitForExit() }
    }
    $app.Dispose()
}
