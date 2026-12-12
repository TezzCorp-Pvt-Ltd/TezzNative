using System;
using System.Globalization;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;

sealed class CompareView : FrameworkElement {
    int offset;
    bool selected;
    readonly Brush light = BrushOf(0x22303e), dark = BrushOf(0x161e26);
    readonly Brush green = BrushOf(0x00b050), orange = BrushOf(0xff4000);
    readonly Typeface font = new Typeface("Segoe UI");

    static Brush BrushOf(int color) {
        var brush = new SolidColorBrush(Color.FromRgb((byte)(color >> 16), (byte)(color >> 8), (byte)color));
        brush.Freeze();
        return brush;
    }

    IntPtr PostedInput(IntPtr window, int message, IntPtr parameter, IntPtr position, ref bool handled) {
        if (message == 0x020a) {
            int delta = (short)(parameter.ToInt64() >> 16);
            offset = Math.Max(0, offset + (delta < 0 ? 1 : -1));
            handled = true;
        } else if (message == 0x0201) {
            selected = !selected;
            handled = true;
        }
        if (handled) InvalidateVisual();
        return IntPtr.Zero;
    }

    protected override void OnRender(DrawingContext canvas) {
        for (int row = 0; row < 24; ++row) {
            canvas.DrawRectangle((offset + row) % 2 == 0 ? light : dark, null, new Rect(0, row * 20, ActualWidth, 20));
            var text = new FormattedText("Item " + (offset + row), CultureInfo.InvariantCulture,
                FlowDirection.LeftToRight, font, 14, Brushes.White, VisualTreeHelper.GetDpi(this).PixelsPerDip);
            canvas.DrawText(text, new Point(48, row * 20));
        }
        canvas.DrawRectangle(offset % 2 == 0 ? green : orange, null, new Rect(0, 0, 16, 16));
        canvas.DrawRectangle(selected ? orange : green, null, new Rect(20, 0, 16, 16));
    }

    [STAThread]
    public static void Main() {
        var view = new CompareView { Width = 640, Height = 480 };
        var window = new Window {
            Title = "Frame compare - WPF",
            SizeToContent = SizeToContent.WidthAndHeight,
            Content = view,
        };
        window.SourceInitialized += delegate {
            var handle = new WindowInteropHelper(window).Handle;
            HwndSource.FromHwnd(handle).AddHook(view.PostedInput);
        };
        new Application().Run(window);
    }
}
