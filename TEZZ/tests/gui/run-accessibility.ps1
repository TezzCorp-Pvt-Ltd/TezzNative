param([switch]$BytecodeOnly, [string]$Compiler = "")
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using Accessibility;
public static class NativeAccess {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr FindWindow(string windowClass, string title);
    [DllImport("user32.dll")]
    private static extern int GetWindowThreadProcessId(IntPtr hwnd, out int processId);
    [DllImport("oleacc.dll")]
    private static extern int AccessibleObjectFromWindow(IntPtr hwnd, int obj,
        ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IAccessible accessible);
    public static int ChildCount(IntPtr hwnd) {
        Guid iid = typeof(IAccessible).GUID;
        IAccessible client;
        return AccessibleObjectFromWindow(hwnd, -4, ref iid, out client) == 0 ? client.accChildCount : 0;
    }
    public static IntPtr DemoWindow(int processId) {
        IntPtr hwnd = FindWindow("TezzGuiWnd", "Notification settings");
        int owner;
        GetWindowThreadProcessId(hwnd, out owner);
        return owner == processId ? hwnd : IntPtr.Zero;
    }
}
'@

function Find-Named($Element, [string]$Name, $Scope = [System.Windows.Automation.TreeScope]::Descendants) {
    $condition = New-Object System.Windows.Automation.PropertyCondition (
        [System.Windows.Automation.AutomationElement]::NameProperty, $Name
    )
    $Element.FindFirst($Scope, $condition)
}

function Wait-Result([scriptblock]$Probe, [string]$What) {
    $until = [DateTime]::UtcNow.AddSeconds(10)
    do {
        $found = & $Probe
        if ($found) { return $found }
        Start-Sleep -Milliseconds 50
    } while ([DateTime]::UtcNow -lt $until)
    throw "UI Automation could not find $What"
}

$rootDir = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
if (!$Compiler) { $Compiler = Join-Path $rootDir 'TEZZC/tezzc.exe' }
$Compiler = (Resolve-Path $Compiler).Path
$previousSdkRoot = $env:TEZZ_SDK_ROOT
$env:TEZZ_SDK_ROOT = $rootDir
Push-Location $rootDir
try {
    $source = 'TEZZ/examples/dx/accessibility_demo.tn'
    $binary = 'build/verification/gui-gaps/accessibility_demo.exe'
    if (!$BytecodeOnly) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $binary) -Force | Out-Null
        & $Compiler buildexe $source $binary --windows-gui --verify
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    $modes = if ($BytecodeOnly) { @('bytecode') } else { @('native', 'bytecode') }
    foreach ($mode in $modes) {
        $config = New-Object System.Diagnostics.ProcessStartInfo
        if ($mode -eq 'native') {
            $config.FileName = (Resolve-Path $binary).Path
        } else {
            $config.FileName = $Compiler
            $config.Arguments = "run $source --bc"
        }
        $config.UseShellExecute = $false
        $config.WorkingDirectory = $rootDir
        $config.CreateNoWindow = $true
        $config.RedirectStandardError = $true
        $proc = [Diagnostics.Process]::Start($config)
        try {
            $hwnd = Wait-Result {
                if ($proc.HasExited) { throw "$mode process exited early ($($proc.ExitCode)). $($proc.StandardError.ReadToEnd())" }
                $handle = [NativeAccess]::DemoWindow($proc.Id)
                if ($handle -ne [IntPtr]::Zero) { $handle }
            } 'app HWND'
            $null = Wait-Result { [NativeAccess]::ChildCount($hwnd) -eq 2 } 'two direct MSAA children'

            $root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
            $children = [System.Windows.Automation.TreeScope]::Children
            $settings = Wait-Result { Find-Named $root 'Notification preferences' } 'preferences group'
            $delivery = Wait-Result { Find-Named $settings 'Delivery' $children } 'nested delivery group'
            if ($settings.Current.ControlType -ne [System.Windows.Automation.ControlType]::Group -or
                $delivery.Current.ControlType -ne [System.Windows.Automation.ControlType]::Group) { throw 'Incorrect group role' }
            $toggle = Wait-Result { Find-Named $delivery 'Toggle notifications' $children } 'nested button'
            if ($toggle.Current.ControlType -ne [System.Windows.Automation.ControlType]::Button) { throw 'Incorrect button role' }
            $null = Wait-Result { Find-Named $settings 'Notifications off' $children } 'initial status'
            $toggle.SetFocus()
            $null = Wait-Result { if ($toggle.Current.HasKeyboardFocus) { $true } } 'button focus'
            $toggle.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            $null = Wait-Result { Find-Named $settings 'Notifications on' $children } 'updated status'
            (Find-Named $root 'Close').GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            if (!$proc.WaitForExit(10000) -or $proc.ExitCode) { throw "App did not close cleanly in $mode mode" }
            Write-Output "PASS $mode cross-process UI Automation hierarchy, role, focus, invoke and dynamic label"
        } finally {
            if (!$proc.HasExited) { $proc.Kill(); $proc.WaitForExit() }
            $proc.Dispose()
        }
    }

} finally {
    Pop-Location
    $env:TEZZ_SDK_ROOT = $previousSdkRoot
}
