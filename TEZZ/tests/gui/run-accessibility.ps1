param([switch]$BytecodeOnly, [string]$Compiler = "", [string]$SdkRoot = "")
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using Accessibility;

// These declarations cover the Windows SDK interfaces used by the probe.
[ComImport, Guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeAutomation {
    void _VtblGap1_3();
    NativeElement ElementFromHandle(IntPtr hwnd);
    void _VtblGap2_16();
    [return: MarshalAs(UnmanagedType.IUnknown)]
    object CreatePropertyCondition(int property, [MarshalAs(UnmanagedType.Struct)] object value);
}

[ComImport, Guid("d22108aa-8ac5-49a5-837b-37bbb3d7591e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeElement {
    void SetFocus();
    void _VtblGap1_1();
    NativeElement FindFirst(int scope, [MarshalAs(UnmanagedType.IUnknown)] object condition);
    void _VtblGap2_4();
    [return: MarshalAs(UnmanagedType.Struct)]
    object GetCurrentPropertyValue(int property);
    void _VtblGap3_5();
    [return: MarshalAs(UnmanagedType.IUnknown)]
    object GetCurrentPattern(int pattern);
}

[ComImport, Guid("a8efa66a-0fda-421a-9194-38021f3578ea"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeSelectionItem {
    void Select();
    void AddToSelection();
    void RemoveFromSelection();
}

[ComImport, Guid("14314595-b4bc-4055-95f2-58f2e42c9855"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeElementArray {
    int Length();
    NativeElement GetElement(int index);
}

[ComImport, Guid("5ed5202e-b2ac-47a6-b638-4b0bf140d78e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeSelection {
    NativeElementArray CurrentSelection();
    [return: MarshalAs(UnmanagedType.Bool)]
    bool CanSelectMultiple();
    [return: MarshalAs(UnmanagedType.Bool)]
    bool IsSelectionRequired();
}

[ComImport, Guid("619be086-1f4e-4ee4-bafa-210128738730"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeExpandCollapse {
    void Expand();
    void Collapse();
    int GetCurrentState();
}

[ComImport, Guid("fb377fbe-8ea6-46d5-9c73-6499642d3059"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeInvoke {
    void Invoke();
}

[ComImport, Guid("94cf8058-9b8d-4ab9-8bfd-4cd0a33c8c70"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface NativeToggle {
    void Toggle();
    int GetCurrentState();
}

public sealed class AutomationControl {
    private const int ControlType = 30003, NameProperty = 30005;
    private const int HasKeyboardFocus = 30008, WindowHandle = 30020;
    private const int IsOffscreenProperty = 30022;
    private const int InvokePattern = 10000, SelectionItem = 10010, ExpandCollapse = 10005;
    private const int TogglePattern = 10015, SelectionItemIsSelected = 30079;
    private const int SelectionPattern = 10001;
    private readonly NativeElement element;
    internal AutomationControl(NativeElement element) { this.element = element; }
    public string Name { get { return Convert.ToString(element.GetCurrentPropertyValue(NameProperty)); } }
    public int Kind { get { return Convert.ToInt32(element.GetCurrentPropertyValue(ControlType)); } }
    public int Handle { get { return Convert.ToInt32(element.GetCurrentPropertyValue(WindowHandle)); } }
    public bool HasFocus { get { return Convert.ToBoolean(element.GetCurrentPropertyValue(HasKeyboardFocus)); } }
    public bool IsOffscreen { get { return Convert.ToBoolean(element.GetCurrentPropertyValue(IsOffscreenProperty)); } }
    public void Focus() { element.SetFocus(); }
    private NativeSelectionItem Selection { get { return (NativeSelectionItem)element.GetCurrentPattern(SelectionItem); } }
    public bool IsSelected {
        get { object value = element.GetCurrentPropertyValue(SelectionItemIsSelected); return value is bool && (bool)value; }
    }
    public void Select() { Selection.Select(); }
    public void AddToSelection() { Selection.AddToSelection(); }
    public void RemoveFromSelection() { Selection.RemoveFromSelection(); }
    private NativeSelection SelectionContainer { get { return (NativeSelection)element.GetCurrentPattern(SelectionPattern); } }
    public bool AllowsMultiple { get { return SelectionContainer.CanSelectMultiple(); } }
    public bool RequiresSelection { get { return SelectionContainer.IsSelectionRequired(); } }
    public string[] SelectedNames() {
        NativeElementArray selected = SelectionContainer.CurrentSelection();
        if (selected == null) return new string[0];
        string[] names = new string[selected.Length()];
        for (int i = 0; i < names.Length; i++)
            names[i] = new AutomationControl(selected.GetElement(i)).Name;
        return names;
    }
    public void Invoke() { ((NativeInvoke)element.GetCurrentPattern(InvokePattern)).Invoke(); }
    private NativeExpandCollapse Branch { get { return (NativeExpandCollapse)element.GetCurrentPattern(ExpandCollapse); } }
    public int BranchState { get { return Branch.GetCurrentState(); } }
    public void Expand() { Branch.Expand(); }
    public void Collapse() { Branch.Collapse(); }
    private NativeToggle Check { get { return (NativeToggle)element.GetCurrentPattern(TogglePattern); } }
    public void Toggle() { Check.Toggle(); }
    public int CheckState { get { return Check.GetCurrentState(); } }
    internal AutomationControl Find(int scope, object condition) {
        NativeElement found = element.FindFirst(scope, condition);
        return found == null ? null : new AutomationControl(found);
    }
}

public static class NativeAccess {
    private static readonly NativeAutomation Automation = (NativeAutomation)Activator.CreateInstance(
        Type.GetTypeFromCLSID(new Guid("e22ad333-b25f-460c-83d0-0581107395c9")));
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr FindWindow(string windowClass, string title);
    [DllImport("user32.dll")]
    private static extern int GetWindowThreadProcessId(IntPtr hwnd, out int processId);
    [DllImport("user32.dll")]
    private static extern bool PostMessage(IntPtr hwnd, uint message, IntPtr key, IntPtr data);
    public static bool KeyDown(AutomationControl element, int key) {
        int handle = element.Handle;
        return handle != 0 && PostMessage(new IntPtr(handle), 0x100, new IntPtr(key), new IntPtr(1));
    }
    public static AutomationControl Root(IntPtr hwnd) { return new AutomationControl(Automation.ElementFromHandle(hwnd)); }
    public static AutomationControl Collection(AutomationControl root, int kind) {
        return root.Find(4, Automation.CreatePropertyCondition(30003, kind));
    }
    public static AutomationControl Named(AutomationControl element, string name, int scope) {
        return element.Find(scope, Automation.CreatePropertyCondition(30005, name));
    }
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

function Find-Named($Element, [string]$Name, [int]$Scope = 4) {
    [NativeAccess]::Named($Element, $Name, $Scope)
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
if ($SdkRoot) { $env:TEZZ_SDK_ROOT = (Resolve-Path $SdkRoot).Path }
elseif (!$previousSdkRoot) { $env:TEZZ_SDK_ROOT = $rootDir }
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
            $null = Wait-Result { [NativeAccess]::ChildCount($hwnd) -eq 7 } 'retained and native MSAA children'

            $root = [NativeAccess]::Root($hwnd)
            $children = 2
            $settings = Wait-Result { Find-Named $root 'Notification preferences' } 'preferences group'
            $delivery = Wait-Result { Find-Named $settings 'Delivery' $children } 'nested delivery group'
            if ($settings.Kind -ne 50026 -or $delivery.Kind -ne 50026) { throw 'Incorrect group role' }
            $toggle = Wait-Result { Find-Named $delivery 'Toggle notifications' $children } 'nested button'
            if ($toggle.Kind -ne 50000) { throw 'Incorrect button role' }
            $null = Wait-Result { Find-Named $settings 'Notifications off' $children } 'initial status'
            $toggle.Focus()
            $null = Wait-Result { if ($toggle.HasFocus) { $true } } 'button focus'
            $toggle.Invoke()
            $null = Wait-Result { Find-Named $settings 'Notifications on' $children } 'updated status'
            $channels = Wait-Result { [NativeAccess]::Collection($root, 50008) } 'delivery list'
            $rules = Wait-Result { [NativeAccess]::Collection($root, 50023) } 'project tree'
            if ($channels.Name -ne 'Delivery channels' -or $rules.Name -ne 'Rules by project') {
                throw "Incorrect collection names '$($channels.Name)' and '$($rules.Name)'"
            }
            $email = Wait-Result { Find-Named $channels 'Email' } 'email list item'
            $desktop = Wait-Result { Find-Named $channels 'Desktop' } 'desktop list item'
            $email.Select()
            $null = Wait-Result { Find-Named $root 'Email selected' } 'list selection event'
            $desktop.AddToSelection()
            $null = Wait-Result { Find-Named $root 'Both channels selected' } 'extended selection event'
            if (!$email.IsSelected -or !$desktop.IsSelected) { throw 'UI Automation did not report both items selected' }
            $email.RemoveFromSelection()
            $null = Wait-Result { Find-Named $root 'Desktop selected' } 'removed selection event'
            $email.Select()
            $null = Wait-Result { Find-Named $root 'Email selected' } 'replacement selection event'
            $channels.Focus()
            if (![NativeAccess]::KeyDown($channels, 0x28)) { throw 'Could not send list navigation key' }
            $null = Wait-Result { Find-Named $root 'Desktop selected' } 'list keyboard selection event'
            if (![NativeAccess]::KeyDown($channels, 9)) { throw 'Could not send Tab to list' }
            $team = Wait-Result { Find-Named $rules 'Team' } 'team tree item'
            $null = Wait-Result { if ($rules.HasFocus -or $team.HasFocus) { $true } } 'tab navigation to tree'
            if (!$rules.AllowsMultiple -or $rules.RequiresSelection -or $rules.SelectedNames().Length) {
                throw 'Incorrect initial tree selection capabilities'
            }
            if ($team.BranchState -ne 0) { throw 'Tree branch should start collapsed' }
            $team.Expand()
            $null = Wait-Result { if ($team.BranchState -eq 1) { $true } } 'tree expansion'
            $digest = Wait-Result { Find-Named $team 'Weekly digest' } 'nested tree item'
            if ($digest.IsOffscreen) { throw 'Expanded tree item reports offscreen' }
            $digest.Select()
            $null = Wait-Result { Find-Named $root 'Weekly digest selected' } 'tree selection event'
            $team.AddToSelection()
            $null = Wait-Result { Find-Named $root 'Both rule rows selected' } 'extended tree selection event'
            if (!$team.IsSelected -or !$digest.IsSelected -or ($rules.SelectedNames() -join '|') -ne 'Team|Weekly digest') {
                throw 'Tree multi-selection did not enumerate both rows'
            }
            $team.RemoveFromSelection()
            $null = Wait-Result { Find-Named $root 'Weekly digest selected' } 'removed tree selection event'
            if ($team.IsSelected -or ($rules.SelectedNames() -join '|') -ne 'Weekly digest') {
                throw 'Tree still reports a removed selection'
            }
            $team.Toggle()
            $null = Wait-Result { Find-Named $root 'Team checked' } 'first tree checkbox event'
            $digest.Focus()
            $null = Wait-Result { if ($digest.HasFocus) { $true } } 'tree item keyboard focus'
            if (![NativeAccess]::KeyDown($rules, 0x20)) { throw 'Could not send Space to tree' }
            $null = Wait-Result { Find-Named $root 'Both rules checked' } 'keyboard tree checkbox event'
            if ($digest.CheckState -ne 1) { throw 'Tree item does not report checked state' }
            $team.Collapse()
            $null = Wait-Result { if ($team.BranchState -eq 0) { $true } } 'tree collapse'
            if (!$digest.IsOffscreen) { throw 'Collapsed descendant reports visible bounds' }
            if (!$digest.IsSelected -or ($rules.SelectedNames() -join '|') -ne 'Weekly digest') {
                throw 'Collapsed tree discarded its selected descendant'
            }
            $digest.RemoveFromSelection()
            $null = Wait-Result { Find-Named $root 'No rule rows selected' } 'tree selection cleared'
            if ($rules.SelectedNames().Length) { throw 'Tree selection remained after clearing its last row' }
            (Find-Named $root 'Close' $children).Invoke()
            if (!$proc.WaitForExit(10000) -or $proc.ExitCode) { throw "App did not close cleanly in $mode mode" }
            Write-Output "PASS $mode UI Automation hierarchy, list and tree multi-selection, checkboxes and keyboard navigation"
        } finally {
            if (!$proc.HasExited) { $proc.Kill(); $proc.WaitForExit() }
            $proc.Dispose()
        }
    }

} finally {
    Pop-Location
    $env:TEZZ_SDK_ROOT = $previousSdkRoot
}
