param(
    [Parameter(Mandatory)][string]$Compiler,
    [Parameter(Mandatory)][string]$Output,
    [string]$SdkRoot
)

$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Threading;

public static class NativeTouchProbe {
    struct Point { public int X, Y; }
    struct Rect { public int Left, Top, Right, Bottom; }
    struct PointerInfo {
        public uint Type, Id, Frame, Flags;
        public IntPtr Source, Window;
        public Point Position, Himetric, Raw, RawHimetric;
        public uint Time, History;
        public int InputData;
        public uint Keys;
        public ulong PerformanceCount;
        public int ButtonChange;
    }
    struct TouchInfo {
        public PointerInfo Pointer;
        public uint Flags, Mask;
        public Rect Contact, RawContact;
        public uint Orientation, Pressure;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr FindWindow(string windowClass, string title);
    [DllImport("user32.dll", SetLastError = true)]
    static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool GetClientRect(IntPtr window, out Rect rect);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool ClientToScreen(IntPtr window, ref Point point);
    [DllImport("user32.dll")]
    static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll", SetLastError = true)]
    static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool InitializeTouchInjection(uint maxContacts, uint feedback);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool InjectTouchInput(uint count, ref TouchInfo contact);

    static void Check(bool success) {
        if (!success) throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    static void Inject(Point point, uint flags) {
        TouchInfo contact = new TouchInfo {
            Pointer = new PointerInfo { Type = 2, Id = 0, Position = point, Flags = flags },
            Mask = 1,
            Contact = new Rect { Left = point.X - 2, Right = point.X + 2, Top = point.Y - 2, Bottom = point.Y + 2 }
        };
        Check(InjectTouchInput(1, ref contact));
        Thread.Sleep(65);
    }

    public static void Tap(IntPtr window, uint expectedProcess) {
        uint process;
        Check(GetWindowThreadProcessId(window, out process) != 0);
        if (process != expectedProcess) throw new InvalidOperationException("The touch probe window belongs to another process.");
        IntPtr previous = SetThreadDpiAwarenessContext(new IntPtr(-4));
        Check(previous != IntPtr.Zero);
        try {
            Rect rect;
            Check(GetClientRect(window, out rect));
            Point down = new Point { X = rect.Right / 4, Y = rect.Bottom / 3 };
            Point moved = new Point { X = down.X + Math.Max(1, rect.Right / 80), Y = down.Y };
            Check(ClientToScreen(window, ref down) && ClientToScreen(window, ref moved));
            if (WindowFromPoint(down) != window || WindowFromPoint(moved) != window)
                throw new InvalidOperationException("The touch target must be visible on the interactive desktop.");
            Check(InitializeTouchInjection(1, 3));
            const uint contact = 0x0006;
            Inject(down, 0x10000 | contact);
            Inject(moved, 0x20000 | contact);
            Inject(moved, 0x40000);
        } finally {
            SetThreadDpiAwarenessContext(previous);
        }
    }
}
'@

$source = Join-Path $PSScriptRoot 'native_touch_windows.tn'
$compilerPath = (Resolve-Path -LiteralPath $Compiler).Path
$directory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
New-Item -ItemType Directory -Path $directory -Force | Out-Null
$executable = Join-Path $directory 'native-touch.exe'
$oldSdk = $env:TEZZ_SDK_ROOT
try {
    if ($SdkRoot) { $env:TEZZ_SDK_ROOT = (Resolve-Path -LiteralPath $SdkRoot).Path }
    & $compilerPath buildexe $source $executable --windows-gui --verify
    if ($LASTEXITCODE) { throw 'Could not build the native touch probe' }
    $process = Start-Process $executable -WorkingDirectory $directory -PassThru
    try {
        $deadline = [DateTime]::UtcNow.AddSeconds(3)
        do {
            $window = [NativeTouchProbe]::FindWindow('TezzGuiWnd', 'TezzNative Native Touch Check')
            if ($window -ne [IntPtr]::Zero) { break }
            Start-Sleep -Milliseconds 30
        } while (!$process.HasExited -and [DateTime]::UtcNow -lt $deadline)
        if ($window -eq [IntPtr]::Zero) { throw 'The native touch probe window did not open' }
        [NativeTouchProbe]::Tap($window, $process.Id)
        if (!$process.WaitForExit(8000) -or $process.ExitCode -ne 0) {
            throw "The native touch probe did not observe the expected sequence. Exit status $($process.ExitCode)"
        }
        Write-Output 'PASS native Windows touch phases and one retained activation'
    } finally {
        if (!$process.HasExited) { Stop-Process -Id $process.Id }
    }
} finally {
    $env:TEZZ_SDK_ROOT = $oldSdk
}
