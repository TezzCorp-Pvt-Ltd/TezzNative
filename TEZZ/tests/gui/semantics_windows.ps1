param([Parameter(Mandatory=$true)][string]$Compiler, [Parameter(Mandatory=$true)][string]$Output, [string]$SdkRoot = "", [string]$NotificationProbe = "")
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using Accessibility;

public sealed class SemanticNode {
    private readonly IAccessible accessible;
    private readonly object id;
    public SemanticNode(IAccessible accessible, object id) { this.accessible = accessible; this.id = id; }
    public string Name { get { return accessible.get_accName(id); } }
    public int Role { get { return Convert.ToInt32(accessible.get_accRole(id)); } }
    public int State { get { return Convert.ToInt32(accessible.get_accState(id)); } }
    public string Description { get { return accessible.get_accDescription(id); } }
    public string Value { get { return accessible.get_accValue(id); } set { accessible.set_accValue(id,value); } }
    public void Invoke() { accessible.accDoDefaultAction(id); }
    public void Select() { accessible.accSelect(2,id); }
    public void Focus() { accessible.accSelect(1,id); }

    [DllImport("oleacc.dll")]
    private static extern int AccessibleChildren(IAccessible root, int start, int count,
        [Out, MarshalAs(UnmanagedType.LPArray, ArraySubType=UnmanagedType.Struct, SizeParamIndex=2)]
        object[] result, out int actual);

    public int Count { get { return Convert.ToInt32(id) == 0 ? accessible.accChildCount : 0; } }
    public SemanticNode Find(string name) { return FindRole(name,0); }
    public SemanticNode FindRole(string name,int role) {
        if(String.Equals(Name,name,StringComparison.Ordinal) && (role==0 || Role==role)) return this;
        if(Count <= 0) return null;
        object[] children = new object[Count];
        int count;
        if(AccessibleChildren(accessible,0,children.Length,children,out count) < 0) return null;
        for(int i=0;i<count;i++) {
            IAccessible child = children[i] as IAccessible;
            SemanticNode next = child == null ? new SemanticNode(accessible,children[i]) : new SemanticNode(child,0);
            SemanticNode found = next.FindRole(name,role);
            if(found != null) return found;
        }
        return null;
    }
}

public static class SemanticWindow {
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    private static extern IntPtr FindWindow(string cls,string title);
    [DllImport("user32.dll")]
    private static extern int GetWindowThreadProcessId(IntPtr hwnd,out int process);
    [DllImport("oleacc.dll")]
    private static extern int AccessibleObjectFromWindow(IntPtr hwnd,int obj,
        ref Guid iid,[MarshalAs(UnmanagedType.Interface)] out IAccessible result);
    public static SemanticNode Root(int pid) {
        IntPtr window = FindWindow("TezzGuiWnd","TezzNative Workspace");
        int owner;
        if(window == IntPtr.Zero || GetWindowThreadProcessId(window,out owner)==0 || owner!=pid) return null;
        Guid iid = typeof(IAccessible).GUID;
        IAccessible result;
        return AccessibleObjectFromWindow(window,-4,ref iid,out result)==0 ? new SemanticNode(result,0) : null;
    }
}
"@

function Wait-Node([scriptblock]$Probe, [string]$Label) {
    $end = [DateTime]::UtcNow.AddSeconds(9)
    do {
        try {
            $value = & $Probe
        } catch [System.Runtime.InteropServices.COMException], [System.ArgumentException] {
            # MSAA can retire a child between enumeration and a property read.
            $value = $null
        }
        if ($value) { return $value }
        Start-Sleep -Milliseconds 50
    } while ([DateTime]::UtcNow -lt $end)
    throw "MSAA did not expose $Label"
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$compilerPath = (Resolve-Path $Compiler).Path
$outputPath = [IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null
$exe = Join-Path $outputPath 'workspace-semantics.exe'
$probe = $null
$probePath = $null
if ($NotificationProbe) { $probePath = (Resolve-Path -LiteralPath $NotificationProbe).Path }
$previousRoot = $env:TEZZ_SDK_ROOT
if ($SdkRoot) { $env:TEZZ_SDK_ROOT = (Resolve-Path $SdkRoot).Path }
elseif (!$previousRoot) { $env:TEZZ_SDK_ROOT = $repo }
try {
    & $compilerPath buildexe "$repo/TEZZ/examples/dx/workspace.tn" $exe --windows-gui --verify
    if ($LASTEXITCODE) { throw "Workspace build failed" }
    $app = Start-Process -FilePath $exe -WorkingDirectory $repo -PassThru
    try {
        $root = Wait-Node {
            $candidate = [SemanticWindow]::Root($app.Id)
            if ($candidate -and $candidate.Find('Task records')) { $candidate }
        } 'published Workspace root'
        if ($probePath) {
            $probeLog = Join-Path $outputPath 'uia-notifications.log'
            $probe = Start-Process -WindowStyle Hidden -FilePath $probePath -ArgumentList ([string]$app.Id) -RedirectStandardOutput $probeLog -PassThru
            $null = $probe.Handle
            $null = Wait-Node { (Get-Content -LiteralPath $probeLog -Raw -ErrorAction SilentlyContinue) -match 'listener ready' } 'UIA event listener'
        }
        $table = Wait-Node { $root.Find('Task records') } 'Task records'
        if ($table.Role -ne 24 -or $table.Count -lt 1 -or $table.Count -gt 64) { throw "Unexpected virtual table role or child count" }
        $row = Wait-Node { $table.Find('Task 000001') } 'first visible row'
        if ($row.Description -notmatch 'Engineering') { throw "Missing cell information" }
        $row.Select()
        $null = Wait-Node { ($row.State -band 2) -eq 2 } 'selected row'
        $search = Wait-Node { $root.FindRole('Search records',42) } 'native search text role'
        $search.Value = 'Task 100000'
        $null = Wait-Node { $table.Find('Task 100000') } 'filtered last row'
        $null = Wait-Node { $table.Count -eq 5 } 'filtered row and four headers'

        (Wait-Node { $root.Find('Collections') } 'Collections tab').Invoke()
        $folders = Wait-Node { $root.Find('Folders') } 'Folders tree'
        $branch = Wait-Node { $folders.Find('Delivery') } 'collapsed branch'
        $branch.Invoke()
        $null = Wait-Node { ($branch.State -band 512) -eq 512 } 'expanded tree branch'
        $leaf = Wait-Node { $branch.Find('Completed') } 'visible child after expansion'
        $leaf.Select()
        $null = Wait-Node { ($leaf.State -band 2) -eq 2 } 'selected tree leaf'
        $branch.Invoke()
        $null = Wait-Node { ($branch.State -band 512) -eq 0 } 'collapsed tree branch'

        (Wait-Node { $root.Find('Controls') } 'Controls tab').Invoke()
        $toggle = Wait-Node { $root.Find('Background work') } 'toggle control'
        if (($toggle.State -band 16) -ne 16) { throw 'Initial toggle state missing' }
        $toggle.Invoke()
        $null = Wait-Node { ($toggle.State -band 16) -eq 0 } 'unchecked toggle'
        $slider = Wait-Node { $root.FindRole('Processing speed',51) } 'range control'
        if ($slider.Value -ne '55') { throw 'Slider value missing' }
        $slider.Value = '92'
        $null = Wait-Node { $slider.Value -eq '90' } 'slider step value'
        $null = Wait-Node { $root.FindRole('Progress',48).Value -eq '90' } 'progress value'
        $form = Wait-Node { $root.FindRole('Workspace name',42) } 'named form editor'
        $validate = Wait-Node { $root.Find('Validate') } 'Validate button'
        $validate.Invoke()
        $null = Wait-Node { $root.Find('Required.') } 'validation and live status'
        $form.Value = 'Accessible workspace'
        $validate.Invoke()
        $null = Wait-Node { $root.Find('Name accepted.') } 'valid form state'
        if ($probe) {
            $null = Wait-Node {
                $events = Get-Content -LiteralPath $probeLog -Raw -ErrorAction SilentlyContinue
                $events -match '(?m)^UI Automation notification: Required\.' -and $events -match '(?m)^UI Automation notification: Name accepted\.'
            } 'both UIA notifications'
            if (!$probe.WaitForExit(5000) -or $probe.ExitCode -ne 0) {
                throw "UI Automation probe failed to verify the native editor. See $probeLog"
            }
            'PASS external UI Automation verified the named edit and received both validation notifications'
        }
        'PASS external MSAA table, tree, range, labeled native editor and form'
    } finally {
        if ($probe) {
            if (!$probe.HasExited) { $probe.Kill(); $probe.WaitForExit() }
            $probe.Dispose()
        }
        if (!$app.HasExited) { $app.Kill(); $app.WaitForExit() }
        $app.Dispose()
    }
} finally {
    $env:TEZZ_SDK_ROOT = $previousRoot
}
