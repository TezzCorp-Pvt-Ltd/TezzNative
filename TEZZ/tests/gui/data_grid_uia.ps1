param([Parameter(Mandatory=$true)][string]$Program)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class GridWindowInput {
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    public static extern IntPtr FindWindow(string windowClass, string title);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    private static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string windowClass, string title);
    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool PostMessage(IntPtr hwnd, uint message, IntPtr value, IntPtr data);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    private static extern IntPtr SendMessage(IntPtr hwnd, uint message, IntPtr value, string text);
    public static IntPtr Edit(IntPtr parent, IntPtr exclude) {
        IntPtr edit = IntPtr.Zero;
        do { edit = FindWindowEx(parent, edit, "Edit", null); } while (edit != IntPtr.Zero && edit == exclude);
        return edit;
    }
    public static bool SetText(IntPtr edit, string text) { return SendMessage(edit, 0x000c, IntPtr.Zero, text) != IntPtr.Zero; }
}
'@

function Find-Element($Root, [string]$Name) {
    $nameCondition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty, $Name)
    $Root.FindFirst([Windows.Automation.TreeScope]::Descendants, $nameCondition)
}

function Wait-Element([scriptblock]$Probe, [string]$Label) {
    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    do {
        try { $found = & $Probe } catch [System.Runtime.InteropServices.COMException] { $found = $null }
        if ($found) { return $found }
        Start-Sleep -Milliseconds 35
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "UI Automation did not expose $Label"
}

$exe = (Resolve-Path -LiteralPath $Program).Path
$app = Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
try {
    $root = Wait-Element {
        $handle = [GridWindowInput]::FindWindow('TezzGuiWnd', 'TezzNative Inventory')
        if ($handle -ne [IntPtr]::Zero) { [Windows.Automation.AutomationElement]::FromHandle($handle) }
    } 'Inventory window'
    $grid = Wait-Element { Find-Element $root 'Inventory grid' } 'inventory grid'
    $pattern = Wait-Element {
        $value = $null
        if ($grid.TryGetCurrentPattern([Windows.Automation.GridPattern]::Pattern, [ref]$value)) { $value }
    } 'Grid pattern'
    if ($pattern.Current.RowCount -ne 25000 -or $pattern.Current.ColumnCount -ne 24) { throw 'Incorrect grid counts' }
    $table = $grid.GetCurrentPattern([Windows.Automation.TablePattern]::Pattern)
    $headers = $table.Current.GetColumnHeaders()
    if ($headers.Length -ne 24 -or $headers[1].Current.Name -ne 'Units') { throw 'Incorrect column headers' }
    $cell = $pattern.GetItem(0, 1)
    if ($cell.Current.Name -ne '1') { throw 'Incorrect initial cell' }
    $item = $cell.GetCurrentPattern([Windows.Automation.GridItemPattern]::Pattern)
    if ($item.Current.Row -ne 0 -or $item.Current.Column -ne 1) { throw 'Incorrect cell coordinates' }
    $tableItem = $cell.GetCurrentPattern([Windows.Automation.TableItemPattern]::Pattern)
    if ($tableItem.Current.GetColumnHeaderItems()[0].Current.Name -ne 'Units') { throw 'Incorrect cell header' }
    $runtimeId = $cell.GetRuntimeId() -join ','
    $windowHandle = [GridWindowInput]::FindWindow('TezzGuiWnd', 'TezzNative Inventory')
    $searchHandle = [GridWindowInput]::Edit($windowHandle, [IntPtr]::Zero)
    if ($searchHandle -eq [IntPtr]::Zero) { throw 'Missing search input' }
    $cell.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $editHandle = Wait-Element {
        $editHandle = [GridWindowInput]::Edit($windowHandle, $searchHandle)
        if ($editHandle -ne [IntPtr]::Zero) { $editHandle }
    } 'inline editor'
    if (![GridWindowInput]::SetText($editHandle, '42') -or ![GridWindowInput]::PostMessage($editHandle, 0x100, [IntPtr]13, [IntPtr]1)) { throw 'Could not submit edit' }
    $null = Wait-Element { $pattern.GetItem(0, 1).Current.Name -eq '42' } 'committed value'
    if (($pattern.GetItem(0, 1).GetRuntimeId() -join ',') -ne $runtimeId) { throw 'Cell identity changed during edit' }
    if (![GridWindowInput]::SetText($searchHandle, 'Item 25000')) { throw 'Could not filter grid' }
    $null = Wait-Element { $pattern.Current.RowCount -eq 1 } 'filtered grid count'
    if ($pattern.GetItem(0, 0).Current.Name -ne 'Item 25000') { throw 'Incorrect filtered cell' }
    if (![GridWindowInput]::SetText($searchHandle, '')) { throw 'Could not clear inventory filter' }
    $null = Wait-Element { $pattern.Current.RowCount -eq 25000 } 'restored grid count'
    if ($cell.Current.Name -ne '42' -or ($pattern.GetItem(0, 1).GetRuntimeId() -join ',') -ne $runtimeId) {
        throw 'The virtual cell lost its identity while outside the projection'
    }
    'PASS external Windows UI Automation grid, cell coordinates, headers, edit, filter and stable identity'
} finally {
    if (!$app.HasExited) { $app.Kill() }
    $app.Dispose()
}
