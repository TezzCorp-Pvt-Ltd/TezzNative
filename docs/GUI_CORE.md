# TezzNative GUI Core

For native software glass and antialiased text, see [Liquid glass and HD fonts](TEZX_T7_GLASS.md) and the [Appearance example](../TEZZ/examples/dx/liquid_glass.tn).

The [T7 portable GUI report](TEZX_T7_GUI.md) describes the opt-in session, collection, text, viewport and retained frame APIs. See the [replay suite](../TEZZ/tests/gui_t7/README.md) for examples and hosted rendering checks.

## Desktop starter and tooling

Run `tezz init my-desktop --template gui`, then change to the project directory.
Run `tezz run src/main.tn` to launch the app and
`tezz tcss check assets/theme.tcss` to validate the stylesheet. VS Code extension
2.2 supports syntax highlighting, completion, rule outlines, and token
navigation for TCSS. With a current SDK, it checks unsaved stylesheets.

Edit `assets/theme.tcss` or `assets/caption.txt` and choose **Reload assets**.
The app retains the current counter and widget identities. An invalid
stylesheet or unreadable caption leaves the prior assets in use.

### Live inspector, preview, and tests

Choose **Inspect** in the starter, or call `tzgui.inspector.inspector_open`
with an application window. Select a row in the widget list, or choose
**Pick widget** and click in the app. Layout shows bounds, clipping,
constraints, and layout and text overflow. The preview map marks the
selected widget and the most recent repaint regions. Styles shows computed
typography and colors, plus declaration and token offsets for registered
TCSS bindings. Frames shows stage timings and the last 120 recorded
frames. Scroll the frame panel to inspect earlier samples.

Applications can call `tzgui.inspector.snapshot` on the UI thread with a
caller-owned buffer. It returns the number of bytes written, or a negative
status for an invalid window or insufficient capacity. Use
`app_trace_enable`, `app_frame_sample`, and `app_frame_region` to inspect
frames and repaint regions directly. Timing capture is opt-in.

```text
tezz gui preview src/preview.tn
tezz gui preview src/preview.tn --check --snapshot preview.ppm
tezz gui preview src/main.tn --app --watch-file assets/theme.tcss
tezz gui design assets/theme.tcss
tezz gui test tests/widget_test.tn
tezz gui test tests/widget_test.tn -- --desktop
```

Click **Increment** in the generated preview, then edit and save
`src/preview.tn`. The preview host preserves the counter when the updated
component uses the same state schema. It compiles the new source in a
worker process and validates the returned layout before applying it.
Syntax errors, failed evaluation, and incompatible schemas leave the
previous preview active. Choose **Reload code** to apply changes in
imported modules, or pass `--watch-file` for each dependency you want
watched. The background watcher reads filesystem metadata and detects
edits, removal, and recreation, including for large assets.
**Restart preview** loads a new state schema with fresh state.
Resizing the window asks the worker for a frame at the new client size.

The preview loads a companion `.tcss` file beside the source when present.
Pass `--stylesheet` to select another file and use `preview_classes` to
assign space-separated classes to a node. The host applies TCSS using the
current viewport, display DPI, and desktop appearance. The examples use
Flex for compact windows and Grid for wider layouts. Saving the stylesheet reloads it
automatically. An invalid sheet leaves the previous stylesheet and layout
available. Use `--no-watch` for manual reload. The preview runs the source
code from your project.

```text
tezz gui preview TEZZ/examples/dx/component_preview.tn
tezz gui preview TEZZ/examples/dx/preview_controls.tn
```

To make a previewable component, call `tzgui.preview.preview_serve` in
its `main` with a positive schema ID and a callback that receives a
`TzPreviewRequest` and fills a `TzPreviewFrame`. Use stable positive keys
for widgets and add parents before children. The host sends viewport
dimensions, the activated key, the action kind and value, and the previous
state. The component can publish up to 256 widgets with absolute, Flex,
or Grid layout. In addition to panels, labels, and buttons, use
`preview_add_control` for toggles, checks, grouped radios, sliders, and
progress bars. Controls use their normal drawing, input, and accessible
semantics. State holds 16 integers and 511 UTF-8 bytes. Keep the same
schema ID when existing state stays compatible. The audio settings example
shows grouped controls, responsive panels, and an output level that follows
input changes. Its stylesheet defines theme tokens and a compact layout.
[Retained controls example](../TEZZ/examples/dx/preview_controls.tn) ·
[Companion TCSS](../TEZZ/examples/dx/preview_controls.tcss)

Use `--app` to preview the entire program with its real controls. The app
opens in its own window with its native editors, menus, data models,
dialogs, and custom paint handlers. On save, the supervisor checks the
candidate and replaces the old process after the candidate starts. A
failed check or early process failure keeps the previous app running.
Each replacement starts fresh application state. Single-instance apps
may refuse the overlapping candidate launch. Add `--check` for
preflight only, `--no-watch` for a single launch, and `--` before app
arguments.

The Desktop Starter and Workspace examples attach a managed preview bridge
with `tzgui.app_preview.app_preview_attach`. Add `--wait-ready` to keep the
previous app visible until the new instance presents its first frame. Add
`--inspect` to request first-frame readiness and open the app's own live
inspector. The inspector shows accessible names and roles for the actual
controls, including the Workspace grid and native input anchors.

### Visual TCSS authoring

Run `tezz gui design assets/theme.tcss` and choose a class rule. The visual
sample shows its typography, colors, spacing, and control styles. Adjust
viewport width, theme, or reduced motion to check responsive conditions.
Wide windows show the editor and preview side by side. In a narrow window,
use **Edit stylesheet** or **Show preview**. Scroll either pane to reach its
controls in a short window. Native fields follow their pane as it moves.
Edit declarations, add or remove class rules, or apply a preset. Existing
conditional rules retain their position and surrounding comments. The
editor validates edits and offers undo and redo. **Save** updates the
stylesheet atomically and detects changes made by another editor.

Pass `--specimen` with a previewable project component to see unsaved style
edits on its real widgets. Use `--scope` with classes separated by spaces to
scope the specimen's stylesheet. The designer preserves compatible component
state through style edits, viewport changes, and undo. **Reload specimen**
compiles the component again. A failed compile leaves the last working
specimen interactive. A successful source reload starts with fresh state.

In a project specimen, **Select widget** picks a visible component under
the pointer. **Next widget** cycles through styled components with the
keyboard. **Parent**, **Child**, and **Next sibling** navigate visible
components in the preview hierarchy. The outline follows the component key
through layout changes.
Drag the lower-right handle to size a selected widget with a TCSS class.
The outline shows the proposed size while you drag. Release to apply both
dimensions as one undoable edit, or press Esc to cancel. The edit writes
the scoped class rule, so it also applies to widgets that match that rule.
Choose **Edit matching media rule** to target the last matching media rule
for the selected class at the current viewport, theme, and motion settings.
The edit stays tied to that rule while you change the preview settings.
Choose **Edit base rule** to return to the unconditional declaration.
Use the Width and Height shortcuts for keyboard editing. Grid column and row
shortcuts are enabled for children of a Grid. Apply creates a missing scoped
class rule and its first declaration as one undo step. Invalid placement
leaves the last working grid visible.

`--layout-output` opens a copy of a project specimen for structural
editing. The designer captures its first layout at the initial viewport.
Select a parent panel to add a panel, label, button, toggle, checkbox, radio
option, slider, or progress indicator. **Move widget**
lets you click a destination, or navigate to it and choose **Place widget**.
Click the canvas background to move a widget to the root. Press Esc to
cancel. **Remove widget** removes the selected subtree. Enter a caption
in **Value** and choose **Set widget text** to change the visible text.
**Undo layout** and **Redo layout** apply to structure and captions.

For stateful controls, choose **Read control** to load the current settings
into **Value**. Toggle and checkbox values are `0` or `1`. Radio settings
use `group, selected`. Slider settings use `minimum, maximum, value, step`,
and progress indicators use `minimum, maximum, value`. **Apply control**
validates the complete entry and records one undo step. Selecting a radio
option clears the other selected option in the same group.

**Save layout** exports a new `.tn` component with a `describe_layout`
function and a runnable preview. The file contains the captured structure,
widget properties, and class names. Application callbacks remain in the
original project. Keep the stylesheet alongside the generated source.
Use the exported component as a new specimen to continue editing.

```text
tezz gui design examples/dx/component_preview.tcss --specimen examples/dx/component_preview.tn
tezz gui design examples/dx/component_preview.tcss --specimen examples/dx/component_preview.tn --layout-output layout.tn
tezz gui preview layout.tn --stylesheet examples/dx/component_preview.tcss
tezz gui preview examples/dx/workspace.tn --app --inspect
```

Import `tzgui.testing` to mount an app component in memory, send pointer
and keyboard events, inspect component keys and bounds, and advance time
with `test_pump`. `test_expect_screenshot` compares P6 PPM goldens with a
per-channel tolerance and a maximum changed-pixel count. It reports the
bounds of differences. Offscreen tests use the built-in bitmap face for
repeatable text. Use `test_open_desktop` to exercise the hosted framebuffer
and platform font stack, and native integration tests for system controls.

The generated suite contains opt-in fault cases
`--layout-fault`, `--paint-fault`, and `--input-fault`. Pass one after
`--` to confirm that the test rejects that regression.

- [Component catalog](GUI_COMPONENT_CATALOG.md)
- [MSI and DEB packaging](../application/README.md#package-a-desktop-project)

## Printing and print preview

Run the printable inventory report from the source checkout.

```text
tezz run TEZZ/examples/dx/print_report.tn
tezz run TEZZ/examples/dx/print_report.tn -- --pdf report.pdf
```

In an installed SDK, the same program is under `examples/dx/print_report.tn`.
Use **Previous** and **Next**, or **Page Up** and **Page Down**, to inspect
the pages. **All pages** toggles between the entire document and the current
page. **Save PDF** opens the system file picker. **Print** opens the desktop
print dialog. Direct PDF export also works headlessly.

The preview announces page changes and output status through the active
desktop accessibility service. Verify the example by building it with
`tezzc buildexe` and passing the executable and an artifact directory to
the platform test. The Windows fixture drives the system print and
destination dialogs in a session with Microsoft Print to PDF as its sole
printer. Pass `-PdfInfo pdfinfo.exe` to also verify the page count and size.
The fixture expects A4 by default. Use `-ExpectedPageSize` for other documents.
The Linux fixture uses Xvfb, Openbox, the GTK Print portal,
PyAT-SPI, Poppler, and Orca with Speech Dispatcher and eSpeak NG.
[Windows print fixture](../TEZZ/tests/gui/printing_windows.ps1) ·
[Linux print fixture](../TEZZ/tests/gui/printing_orca_linux.sh)

Import `tzgui.print` to construct a `TzPrintDocument`. Choose A4, Letter, a
landscape variation, or a custom size. Dimensions and margins are in points.
`print_flow_place` reserves a block on one page, starts a new page when a block
would overflow, and returns its page number and bounds. Use `print_flow_break`
for explicit breaks. The report example uses the resulting page numbers to
repeat its heading and draw the correct rows on each sheet.

The document callback receives the page number, count, and content bounds.
`print_rect`, `print_text`, and `print_measure` draw and measure in points.
Text uses system fonts. The offscreen page is reused for preview, PDF, and
printing. Exported PDFs contain raster pages at 72, 144, or 216 DPI and
retain the configured physical page dimensions.

On Windows, the print dialog starts with the document's orientation and
matching paper form when the default printer supports them. The user can
choose printer settings in the dialog. For dimensions without a matching
form, the driver supplies the initial paper and the page fits its printable
area. Paper selection applies to the current job.

Import `tzgui.print_preview` to open a managed preview window inside an
existing app. Keep the document and its callback context alive until the
preview closes. `print_export_pdf` and `print_dialog` accept an inclusive,
one-based page range. Both accept an optional cancellation callback that
runs between pages. PDF export keeps the existing destination until the new
document is complete. The result codes distinguish completion, cancellation,
invalid input, allocation failure, service availability, and output failure.

Call `print_dialog` on the UI thread with the intended owner window selected.
Windows draws fitted pages into the selected printer's GDI device context.
Linux submits the selected PDF pages to the desktop Print portal through a
read-only descriptor. `TZ_GUI_CAP_PRINT_DIALOG` reports availability on a
desktop window. The Linux file and print capabilities can change when the
session's portal appears or exits. The print result reports submission to the
service. Printer completion is managed by the operating system.
[Windows printing API](https://learn.microsoft.com/en-us/windows/win32/printdocs/gdi-print-api-functions) ·
[XDG Print portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Print.html)

## Desktop application contract

### Host-provided framebuffers

A compositor or embedded host can drive the managed tree through
`tzgui.app.app_open_surface`. Supply a `GuiSurface` with a 32-bit XRGB8888
buffer, a row pitch in bytes, its allocation size, and the display DPI.
The buffer and each row must be aligned to four bytes. The app borrows the
pixels for the window's lifetime and preserves row padding. Each surface
dimension supports up to 8192 pixels.

Initialize the manual clock with `app_set_clock` before opening the first
window. Map the host's input to `GuiEvent`, dispatch it with `app_send_event`,
and call `app_step` on the same UI thread. After a successful step, enumerate
`app_surface_damage` from index zero until it returns zero and publish those
rectangles. An idle step produces no damage. A custom canvas paint reports
the complete surface. `app_wait_timeout_ms` returns zero when work is due,
a timeout in milliseconds, or `-1` when the host can wait for input.

Use `app_update_surface` between steps to replace the buffer, change its
pitch or dimensions, or select a new DPI. The next step repaints the whole
surface. The host can reclaim the old buffer after a successful replacement,
or the current buffer after window disposal. The host supplies window
management and system services for this software-rendered surface.
Pass a `GuiSurfaceFont` to `app_set_surface_font` when the host supplies a
font renderer. The application copies the paint and measurement callbacks.
Keep their context alive while registered. The callbacks receive the font
family, size and weight. Paint also receives the half-open clip in framebuffer
pixels. Measurement returns the advance and optionally writes the left, top,
right and bottom ink bounds relative to the draw position. Pass a null provider
to restore the bitmap face. A provider change schedules layout and repaint.

`gui_surface_fill`, `gui_surface_text`, and `gui_surface_text_bounds` work on
caller-supplied memory. For `tezzc buildir program.tn program.c --target
hosted-c --freestanding`, compile the generated C with GCC using
`-O2 -ffreestanding -fbuiltin` so the optimizer can fold the generated
memory copies and remove desktop branches. Link the SDK's
`runtime/gui_surface_heap.c`, `runtime/gui_bitmap_abi.c`, and
`runtime/hardware/common/minic.c`. Compile those providers with
`-ffreestanding -fno-builtin`. Define `TN_MINIC_HOSTED_C_ABI=1` for
`minic.c` to use the generated program's string-call ABI on x86-64.
A C host supplies its entry point and
`tn_hw_finish` as declared in `runtime/hardware/common/hardware.h`.

Call `tn_gui_surface_heap_install` with writable arena storage before
entering the program, and `tn_gui_surface_heap_reset` after the GUI
releases all allocations. Keep the arena alive and serialize access on the
GUI thread. The host supplies the clock, framebuffer, input, and display
commit. The embedded GUI supports retained layout and controls along with
the drawing primitives. The static regression exercises display damage,
pointer activation, timers, surface replacement, custom fonts, cleanup,
and retained Unicode editing with IME on AArch64 and x86-64. TEZZOS
uses this contract in [its bootable reference desktop](TEZZOS_GUI.md).
The source includes an EFI display and input adapter and post-firmware
scanout and keyboard/mouse drivers for the supported QEMU boards.

```sh
sh TEZZ/tests/gui/run_freestanding_surface.sh /path/to/tezzc
```
[Host surface regression](../TEZZ/tests/gui/host_surface.tn)

Import `tzgui` for retained widgets, layout, focus, and partial redraws.
Import `tzgui.app` for window lifecycle, input dispatch, and repainting.
Import `tzcss` to load and apply `.tcss` styles. Use `tzgui_native` when
you need independent windows or native controls. `gui` exposes low-level
drawing and input, and `gui_win` continues to expose framebuffer imports on
Windows and Linux. Existing `tzui`, `tnui`, `tezzui`, and `wm` applications
can continue using those modules. To migrate a screen, keep its host window
and events, create a retained `TzWidgetTree`, then connect layout and input
through `tree_layout`, `tree_process_event`, and `tree_present_dirty`.

`tzgui.api_version()` identifies this desktop contract as `0.2.0`. It is a
pre-stable API version, independent of the compiler and SDK version. Use a
compiler, standard library, and native runtime from the same SDK revision.
Capability flags and backend IDs are additive. Existing bit values are
reserved, and callers should test the flags they use.

Test `TZ_GUI_CAP_TOUCH` on an open window to detect the native touch event
path. This flag can be available without a physical touchscreen. X11 uses
XInput 2.2 for retained widgets and overlay dragging when built with
`libxi-dev`. X11 native child controls continue to receive the server's
pointer emulation. [X.Org XInput 2 protocol](https://www.x.org/releases/current/doc/inputproto/XI2proto.txt)

### Window and widget ownership

- Zero-initialize `TzWindow` before creating it. Treat the window as the
  sole owner of its handle. Keep create, pump, event, draw, and release calls
  on the same GUI thread. `window_select` changes the target of low-level
  drawing and native control calls.
- Pump the thread once and consume each managed window's queue separately.
  Read the queued close event before releasing its handle. Window input is
  delivered through that window's queue. Do not depend on a global ordering
  between windows. Mouse movement and resize notifications may coalesce,
  and an input-loss event tells the consumer to reset gesture state.
  The legacy `gui_event_next` queue also accepts synthetic events.
- `GuiSurface.addr` borrows the window framebuffer. Refresh the surface
  after resize and discard it after close. Native controls belong to their
  creating window. A close guard can defer a user close until the owning
  app answers it.
- Initialize a `TzWidgetTree` before use and call `tree_deinit` when done.
  IDs belong to their tree and expire on widget removal or tree
  destruction. Use `component_mount` or `widget_set_text_copy` to copy
  UTF-8 text into tree storage. Keep strings declared as borrowed by an API alive
  for the duration of use, including a custom accessible name or font
  family. Call layout after geometry changes and publish accessibility
  when semantic state or clipped bounds change.

### Components and the application loop

Create a zero-initialized `TzApp` and `TzAppWindow`. Open the window with
`tzgui.app.app_open`, populate its tree, set its typed handlers, then call
`app_run`. Keep the app and window records at the same addresses until
`app_deinit` returns. `app_close` requests closure on the current loop
turn. `app_step` performs one nonblocking turn for tests or embedding. The
loop pumps native input once, drains each window, runs due work, and then
updates the framebuffer and retained layout. Idle windows wait for native
input or the earliest timer.

The `prepare(window, resized)` callback receives `true` for a change in
pixel size or display scale. Use `window[0].dpi` to recompute logical sizes
even when the framebuffer dimensions are unchanged. Several scale changes
before one frame use the last DPI. Repeating the current DPI alone does
not schedule another frame. Initialize the layout at mount time.
The [display metrics test](../TEZZ/tests/gui/display_metrics.tn) covers
independent windows, replacement buffers and canvas invalidation.

- `component_mount(tree, key, spec)` mounts a widget under its parent and
  copies its initial UTF-8 text. Keys are positive integers scoped to a parent.
  Mounting the same key and kind returns the existing ID. Apply later changes
  with the widget setters. `component_move` reorders or reparents the same
  widget, preserving ID and state. Pass zero for the `before` ID to append.
  Request layout through `app_invalidate_layout` after a batch of moves.
- `component_set_state` attaches state once. It transfers ownership on
  success. Supply a release callback or pass a null callback for memory
  allocated with `malloc`. State remains attached until unmount, including
  while the tree grows. Release callbacks must avoid changing the tree being
  torn down. Growable storage supports up to 32,768 widget slots. Store IDs
  across callbacks and updates since tree growth can relocate widget storage.
- `focus_scope_push` records the current focus and confines focus traversal
  and component hit testing to a subtree. Pop scopes in reverse order before
  their tree is destroyed. `tree_capture_pointer` routes pointer events
  through the pressed window to the capture owner. Release, input
  cancellation, and unmount clear capture.
- `app_timer` schedules one-shot or repeating callbacks. Use `app_post` for
  deferred UI work and `app_cancel_timer` to cancel a ticket. Pass an owning
  component ID or zero to tie the callback to the window. Ownership
  cancellation skips the callback and releases its data. Manually submitted
  events use `app_send_event` on the UI thread.
- `tzgui.work.app_work` runs a worker function on the task runtime and
  delivers the result through the window loop. Give the worker its own data
  or a buffer that remains valid until release. The worker can check
  `task.cancelled()` during long work. When its window or component closes,
  the app skips completion, requests cancellation, and waits to release data
  until the worker stops. `app_deinit` joins any remaining owned workers.
- Set the window's `paint` handler for a custom canvas. Draw through the
  supplied `GuiSurface`, then let the loop present the frame. Use
  `app_invalidate_canvas` to request another paint. `app_open_overlay`
  provides the same paint path when the desktop supports overlays.

Calculator routes keyboard and button actions through application handlers.
Notification Settings uses keyed components and a TCSS stylesheet. Both
declare their UI and state in TezzNative. [Calculator source](../TEZZ/examples/dx/tzcalculator.tn) · [Notification Settings source](../TEZZ/examples/dx/native_theme.tn)

### Backend and service discovery

Read `tzgui_native.window_capabilities(&window)` on the owning GUI thread.
It returns `0` if the window is closed or unavailable. For a live window,
`tzgui.desktop_backend(caps)` returns a `TZ_GUI_BACKEND_*` ID and
`tzgui.desktop_has(caps, features)` checks that all requested
`TZ_GUI_CAP_*` bits are available. XWayland uses the X11 backend ID. The mask
describes the active backend implementation and the protocols discovered
so far. Operations can still require permission, a desktop service, user
input, particular window roles, or supported hardware. In particular,
portal and accessibility flags indicate compiled integration.

| Capability | Win32 | Linux X11 or XWayland | Native Wayland |
| --- | --- | --- | --- |
| Window state query and requests | Yes | EWMH window managers | XDG toplevel. Maximize and restore report state after configure. Minimize is a request. |
| Fullscreen | Borderless fullscreen on the current monitor | EWMH window managers with fullscreen support | XDG toplevel fullscreen |
| Display information | Current monitor bounds and work area | RandR monitor bounds and EWMH work area when available | Output mode and XDG logical geometry when exposed by the compositor |
| Native app menus | Windows menu bar | Retained context menu | Retained context menu |
| Modeless transient windows | Owned Win32 windows | ICCCM transient hint | XDG toplevel parent |
| Tray and desktop notifications | Explorer tray and Shell notifications | StatusNotifier watcher and Freedesktop notification service | StatusNotifier watcher and Freedesktop notification service |
| File and folder dialog | Windows common dialog | XDG portal build | XDG portal build |
| Clipboard and file drop | Both | Clipboard and XDND copy transfers | Both with a Wayland data device. Clipboard writes require a recent input serial. |
| Start a native file drag | Copy-only OLE with a primary mouse press or a single touch contact on an OLE-compatible GUI thread. | Copy-only XDND with a primary pointer press or a single XInput2 contact. Touch requires XInput 2.2 or later. | Copy-only. Requires a Wayland data device version 3 or later and an active pointer or touch gesture. |
| Clipboard PNG and HTML | PNG, DIB, and Windows HTML Format | X11 selection targets with incremental transfers | PNG and HTML MIME offers |
| Native editors and collections | Yes | Build with Pango and Cairo | Build with Pango and Cairo |
| Accessibility bridge | UIA and MSAA | AT-SPI build | AT-SPI build |
| Overlay | Win32 | X11. Alpha appearance requires compositor support. | Layer shell, subcompositor, and viewporter. |
| GPU presentation | Opt-in Direct3D 11 with GDI fallback | Unsupported through this API | Unsupported through this API |
| App-owned preedit snapshots | Opt-in IMM transport for retained fields | XIM with preedit callbacks | `text-input-v3` |

Service-specific APIs document their results. Typically `-1` reports invalid
input, a closed window or an operation failure, `-2` a capacity or size
problem, and `-3` an unsupported backend feature. For Wayland, a successfully
queued maximize request does not guarantee that the compositor accepts it.
Use the confirmed state for UI decisions.

### Desktop services and display changes

Use `tzgui_native.window_show(&window, TZ_WINDOW_FULLSCREEN)` to request
fullscreen when `TZ_GUI_CAP_FULLSCREEN` is present. Use
`TZ_WINDOW_NORMAL` to restore an ordinary window or `TZ_WINDOW_MAXIMIZED`
to leave fullscreen maximized. Windows restores the normal placement,
decorations, and native menu. X11 and Wayland negotiate transitions with the
window manager or compositor. Use the confirmed framebuffer size after
restore. A Wayland compositor can offer a different normal window size.
[X11 window states](https://specifications.freedesktop.org/wm/latest-single/) · [Wayland toplevel states](https://wayland.app/protocols/xdg-shell)

Read confirmed state with `tzgui_native.window_state(&window)`.
`TZ_WINDOW_STATE_CHANGED` is a `TZ_EVENT_WINDOW` event. Its `x` field
contains the new state and `y` contains the previous state. Process resize
events independently before syncing the framebuffer. Windows and X11 can
report minimization. Wayland reports normal, maximized, and fullscreen
states received from the compositor. Fullscreen requests return `-3`
when the selected window or desktop lacks the capability.

Use `tzgui_native.window_display_info(&window, &info)` with a
`TzDisplayInfo` to query the display associated with a window.
`TZ_GUI_CAP_DISPLAY_INFO` reports API support and `info.dpi` is the
window's effective DPI. Query again after `TZ_WINDOW_DISPLAY_CHANGED`
or `TZ_WINDOW_DPI_CHANGED`, including when a window moves between
displays at the same scale.

| Field or flag | Meaning |
| --- | --- |
| `pixel_width`, `pixel_height` | Output dimensions reported by the backend. On XWayland these are X11 coordinates exposed by the compositor. |
| `TZ_DISPLAY_BOUNDS` | `x`, `y`, `width`, and `height` give the display rectangle. Origins can be negative. |
| `TZ_DISPLAY_LOGICAL` | The rectangle is in compositor logical units. Otherwise the rectangle uses the native desktop coordinate space. |
| `TZ_DISPLAY_WORK_AREA` | `work_x`, `work_y`, `work_width`, and `work_height` give the usable area in the same coordinate space. X11 intersects the active workspace's EWMH work area with the selected monitor. Standard Wayland exposes no work area through this API. |
| `TZ_DISPLAY_VIRTUAL_SCREEN` | X11 could obtain the root screen rectangle and has no per-monitor geometry for this result. |

The query returns `0` on success, `-1` for invalid arguments or a closed
window, `-3` on an unsupported backend, or `-4` while the current output
is unavailable. Failed queries leave the result unchanged. Wayland
overlays use their assigned output. For a toplevel that spans outputs,
the runtime chooses the entered output with the highest advertised
buffer scale. [Windows monitor positioning](https://learn.microsoft.com/en-us/windows/win32/gdi/positioning-objects-on-multiple-display-monitors) · [X11 work-area specification](https://specifications.freedesktop.org/wm/latest-single/) · [Wayland XDG output](https://wayland.app/protocols/xdg-output-unstable-v1)

Use `tzgui_native.window_owner(&child, &owner)` for a modeless inspector or
tool window created with `window_create`. Pass a null owner to detach. The
runtime rejects cycles and requires both windows to belong to the same
desktop backend. Window ordering, activation, and decoration follow the
active window manager. [EWMH window manager hints](https://specifications.freedesktop.org/wm/latest-single/) · [Wayland XDG shell](https://wayland.app/protocols/xdg-shell)

Use `tzgui_native.window_tray(&window, title, true)` to register a tray item.
`TZ_EVENT_TRAY` carries primary activation, secondary activation, or a
context request in its `key` field. Passing `false` removes the item.
`tzgui_native.window_notify(&window, title, message, timeout_ms)` submits
a desktop notification. On Windows it uses an enabled tray icon and lets the
Shell decide presentation and duration. On Linux the current session must
provide the corresponding D-Bus service. A return of `-3` lets the app use an
in-window status message. A successful return means the desktop accepted
the request, and desktop notification preferences control visibility.
[Freedesktop desktop notifications](https://xdg.pages.freedesktop.org/xdg-specs/notification/latest-single/)

Applications can keep their native Windows menus and use
`tzgui.context_menu` for custom menus on any hosted backend. Open the popup
with an array of `TzMenuItem` values. The menu copies each displayed label
and represents enabled and checked items in the retained accessibility tree.
Forward events through `context_menu_event` before other handlers. A handled
event returns `1`, and a nonzero command identifies the selected item.
The popup supports pointer and touch selection, the keyboard, and assistive
activation. It restores the earlier focus when it closes.

Use `fb_drop_enable(1)` on a receiving window. When `TZ_EVENT_DROP` arrives,
read each local file path through `fb_drop_read`. A buffer request with a
null pointer and zero capacity reports the next path's byte length without
advancing the queue. A short buffer returns `-2`. X11 supports both ordinary
and incremental XDND selection transfers. Wayland uses its data-device
protocol to receive local file paths as a copy operation. The event reports
the drop position in client pixels. The GUI can continue to receive input
and repaint while the source sends the list. Wayland accepts up to 1 MiB
per list and cancels a pending transfer after 2.5 seconds, when the app
disables drops, or when the receiving window closes. [XDND protocol](https://www.freedesktop.org/specifications/xdnd/) · [Wayland data device](https://wayland.app/protocols/wayland#wl_data_device)

Apps can start a native copy drag with
`tzgui_native.window_drag_files(&window, &paths[0], count)`. Test
`TZ_GUI_CAP_FILE_DRAG` first. Call it during a primary pointer gesture
or a single touch contact that began inside the window. Use
`TZ_GUI_CAP_TOUCH` to detect the touch event API. Build a fixed array of
absolute UTF-8 file paths. Use an initial slash on Linux and a fully
qualified drive or UNC path on Windows. The runtime
copies and encodes the list before returning. The limit is 16 paths and
1 MiB for the encoded list. File names may include spaces, non-ASCII
characters, and literal URI punctuation.

A return of `0` means the request was queued. `TZ_EVENT_DRAG` carries
`TZ_DRAG_COPIED` after the target confirms the copy drop, or
`TZ_DRAG_CANCELLED` after rejection, timeout, or explicit cancellation with
`window_drag_cancel`. The copied event acknowledges delivery of the file
list. The receiving application decides how to use each file. The start
call returns `-1` for invalid paths or gestures, `-2` for size limits,
`-3` for an unavailable backend, and `-4` while another file drag is active.
Win32 offers Unicode `CF_HDROP` with a copy effect. The event pump hands
the drag to OLE once Windows starts a mouse drag. For touch, continue to
move the finger to start the system drag. Lifting it as a stationary tap
cancels the queued drag. Escape or closing the source cancels an active
drag. An app can withdraw a queued drag with `window_drag_cancel`.
Win32 file-drop receivers accept OLE file lists and legacy shell drops.
X11 and XWayland negotiate copy with XDND 3 through 5. They handle proxy
windows and use ICCCM incremental transfers for large lists. The app keeps
pumping events while the target receives the list. Escape cancels an X11
drag while the pointer or original touch contact is held. Touch drags
use XInput2 coordinates from the original contact. [Win32 OLE drag and drop](https://learn.microsoft.com/en-us/windows/win32/api/ole2/nf-ole2-dodragdrop) · [Wayland drag source](https://wayland.app/protocols/wayland#wl_data_source) · [XDND protocol](https://www.freedesktop.org/specifications/xdnd/)

Run the Win32 drag regression from an interactive desktop. It uses native
mouse and touch injection, a separate OLE client, and a second TezzNative
process to verify both sides.

```powershell
ctest --test-dir <windows-build-dir> -C Release -R host_gui_win_drag --output-on-failure
```

When `TZ_WINDOW_DISPLAY_CHANGED` arrives, refresh layout decisions based on
the current desktop. `TZ_WINDOW_DPI_CHANGED` reports the window's new DPI.
After resizing, call `window_sync_resize` before writing to the framebuffer.
The overlapping pixels survive a scale transition. Wayland uses
`fractional-scale-v1` with viewporter for logical-size windows when both
globals are available and falls back to integer scaling otherwise.
[Wayland fractional scaling](https://wayland.app/protocols/fractional-scale-v1)

### Exchange images and HTML on the clipboard

Check `TZ_GUI_CAP_CLIPBOARD_DATA` and call
`tzgui_native.window_clipboard_set_data(&window, format, data, size, fallback)`.
Use `TZ_CLIP_PNG` for the bytes of a PNG file or `TZ_CLIP_HTML` for a UTF-8 HTML
fragment. Pass a plain-text fallback for apps that only accept text, or a null
`str` to omit it. The runtime copies the specified bytes before returning.
On Wayland, copy in response to a recent input event from the same window.

`tzgui_native.window_clipboard_get_data` returns the number of bytes in the
requested format. First pass a null buffer and zero capacity to query the size.
Then provide a buffer of that exact size or larger. The result contains no
terminator. Treat the clipboard as external input and handle changes between
the two calls.

The limit is 16 MiB per format and 16,777,216 PNG pixels. A write returns
`0` on success. A read returns `-4` if the format is absent. Both operations
return `-2` when a size limit applies, `-3` when the backend cannot provide the
service, and `-1` for invalid data or an OS failure. A short read buffer stays
untouched.

Windows publishes PNG with a DIBV5 bitmap for native consumers and converts
bitmap-only copies to PNG. Compatible 32-bit DIBV5 images retain alpha.
Linux uses `image/png` and `text/html`. The Windows adapter translates the
byte offsets of the native HTML format to and from the UTF-8 fragment. X11
uses incremental transfers for large payloads. [Windows clipboard formats](https://learn.microsoft.com/en-us/windows/win32/dataxchg/clipboard-formats) · [Windows HTML clipboard format](https://learn.microsoft.com/en-us/windows/win32/dataxchg/html-clipboard-format) · [Wayland data offers](https://wayland.app/protocols/wayland#wl_data_offer)

Build `TEZZ/tests/gui/clipboard_contract.tn` and pass its executable to
`benchmarks/gui/clipboard_interop.py` inside an Xvfb or Sway session. The
runner exchanges PNG and UTF-8 HTML with `xclip` or `wl-clipboard`. On Windows,
the `host_gui_clipboard_win` CTest uses a private window station and checks
native PNG, DIBV5, bitmap-only sources, and HTML without using the user's
clipboard.

### Desktop color, contrast, and motion preferences

Call `tzgui_native.window_preferences(&window)` to read and subscribe to the
desktop preferences. The nonnegative result is a mask of `TZ_PREF_DARK`,
`TZ_PREF_HIGH_CONTRAST`, and `TZ_PREF_REDUCED_MOTION`. A closed or invalid window
returns `-1`. A build without a desktop backend returns `-3` at the host API.
After the first successful read, the window receives
`TZ_EVENT_WINDOW` / `TZ_WINDOW_PREFERENCES_CHANGED` with the latest mask in
`event.data`. Identical effective values do not generate another event.

`tzcss.css_window_environment(&window, width, height)` fills the TCSS
environment with the window's DPI and preferences. The Desktop Starter uses
that helper during its prepare callback and reapplies the stylesheet when the
theme or motion value changes. High contrast uses the TCSS contrast palette.
The existing TCSS motion conditions and retained transitions use the reduced
motion value.

Windows reads the theme, system contrast, and client-area animation settings.
Linux resolves an initial fallback from the available desktop settings and reads
the XDG Settings portal asynchronously on both X11 and Wayland. The window wakes
when the portal sends a change, even if the user is idle. When the portal
disappears, GNOME settings supply the fallback where available. An explicit
`GTK_THEME` can choose a dark or light theme while desktop high contrast and
motion preferences remain effective. Network Meter uses the same Linux
preferences and switches to an opaque background in high contrast.
[Win32 system parameters](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-systemparametersinfow) · [XDG Settings portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Settings.html)

### Reproduce desktop checks

Build TEZZC with `BUILD_TESTING=ON` and install the compiler and matching
runtime into a staging SDK. The benchmark runner stages the checkout's
`.tn` modules alongside that runtime. It runs the retained layout, tree,
viewport, calculator arithmetic, and public desktop contract, followed by
instrumented Calculator, Two Windows, and Network Meter runs in bytecode
and native modes. The runner also checks component growth, window and canvas
lifecycle, timer ownership, worker completion, and Notification Settings
activation. It writes `baseline.json` under the chosen output path.

Run on the active Windows desktop.

```powershell
ctest --test-dir <cmake-build> -C Release -R '^host_gui_smoke$' --output-on-failure --no-tests=error
python benchmarks/gui/desktop_baseline.py <sdk>/bin/tezzc.exe build/gui-baseline --backend win32
```

Run on Linux with the desktop dependencies and the relevant compositor
installed. Use the native test executable path reported by `ctest -N -V`.

```sh
ctest --test-dir <cmake-build> -R 'host_gui_(x11|portal)' --output-on-failure --no-tests=error
sh TEZZ/tests/gui/desktop-session.sh weston <host_gui_wayland_smoke>
sh TEZZ/tests/gui/desktop-session.sh sway <host_gui_wayland_smoke>
sh TEZZ/tests/gui/desktop-session.sh x11 python3 benchmarks/gui/desktop_baseline.py <sdk>/bin/tezzc build/gui-x11 --backend x11
sh TEZZ/tests/gui/desktop-session.sh weston python3 benchmarks/gui/desktop_baseline.py <sdk>/bin/tezzc build/gui-weston --backend wayland
sh TEZZ/tests/gui/desktop-session.sh sway python3 benchmarks/gui/desktop_baseline.py <sdk>/bin/tezzc build/gui-sway --backend wayland
```

The Weston desktop shell checks maximize and restore. The Sway fixture
checks layer shell and normal windows. Sway 1.11 acknowledged the maximize
request with a normal state, so its overlay gate leaves the Weston
maximize-and-restore checks enabled only in the Weston run. Network Meter
runs on X11 and Sway. On Linux i386, the runner supports
`--hosted-runtime <runtime-bin> --cflags=-m32` with an i386 toolchain and
library dependencies.

First-frame time measures process launch through the app's first present
return. Calculator routes a synthetic digit through its normal text
handler and records event-to-present time, dirty regions, and the bounding
pixel area submitted. Network Meter records its first sample-to-present
time and present count over two seconds. CPU use is relative to one core,
and memory is the resident working set during that interval. These
measurements describe the app and runtime pipeline. End-to-end display
latency requires a compositor or hardware measurement.

## Native Linux Wayland windows

Build with Wayland client and cursor development libraries, xkbcommon,
`wayland-protocols`, and `wayland-scanner`. A Wayland build can also include
the X11 backend. Use `TEZZ_GUI_PLATFORM=wayland` to select native Wayland
explicitly, or `TEZZ_GUI_PLATFORM=x11` to select X11 or XWayland. A process
with `WAYLAND_DISPLAY` and no `DISPLAY` selects native Wayland for ordinary
windows.

The framebuffer API supports independent windows, shared-memory presentation,
partial updates, fractional or integer output scaling, close guards, and keyboard, pointer,
and touch input. Compositors that provide server-side decorations draw the
title bar. Other compositors use a TezzNative frame outside the application's
framebuffer. The title bar follows desktop color and high-contrast preferences.
Use the title to move the window, double-click it to maximize or restore,
and drag the available edges or corners to resize. The frame offers minimize,
maximize, and the right-click window menu according to compositor capabilities.
Fixed-size windows keep their size limits. Mouse and touch activate title
buttons on release inside the same button, and closing honors the app's guard.
The clipboard requires a recent input event in the window that sets it.
Desktop file selection uses the XDG portal when available. [Wayland protocol](https://wayland.freedesktop.org/docs/html/apa.html) · [XDG shell](https://wayland.app/protocols/xdg-shell)

The native Wayland backend supports retained widgets and their AT-SPI
hierarchy. With Pango and Cairo, it also supports single-line, multiline,
password, and rich-text fields through the same `gui` APIs as Windows and X11.
Rich Notes uses this backend for selection, formatting, undo and redo, RTF
import and export, and styled clipboard transfers. Compositors that expose
`text-input-v3` can send composition previews and committed text to the
focused field. Editable fields share up to 4,000 bytes of UTF-8 context
around the caret and selection so the input method can replace or correct
nearby text. A replacement is one undo step. Password fields and selections
that exceed the protocol limit withhold surrounding text. Read-only fields
disable composition. [Wayland text input protocol](https://wayland.app/protocols/text-input-unstable-v3)

The same Pango and Cairo build supports native lists and trees, including
multi-selection, independent tree checkboxes, and AT-SPI. A tap places the
caret in a text field or selects a list or tree row. Horizontal drags select
text, and vertical swipes scroll lists, trees, and multiline text. Touches
that begin outside native controls reach the app as `TZ_EVENT_TOUCH` events.
[Wayland touch input protocol](https://wayland.freedesktop.org/docs/html/apa.html#protocol-spec-wl_touch)

Network Meter uses the native overlay layer when the Wayland compositor
exposes layer shell and viewporter. The body accepts mouse and touch drags.
With XDG output geometry, a drag can move it to another display. If its
output disappears, it moves to an available output. The rest of the output
passes input to the windows underneath. Right-click the body or use the tray
context action on a desktop with a tray to close the meter.
The tint and reflective rim use alpha blending. When layer shell is absent,
automatic mode can use X11 or XWayland if available. [Layer shell protocol](https://wayland.app/protocols/wlr-layer-shell-unstable-v1)

The [mixed-display fixture](../benchmarks/gui/wayland_display.py) tests
125% and 150% outputs. Build `host_gui_wayland_smoke` and a local virtual
pointer client using [the pointer fixture](../TEZZC/tests/host_gui_wayland_pointer.c)
with client bindings generated from `wlr-virtual-pointer-unstable-v1.xml`.
Run each mode in its own headless Sway session.

```sh
TN_TEST_SWAY_OUTPUTS=2 TN_TEST_SWAY_CONFIG="$PWD/TEZZ/tests/gui/sway-mixed.conf" \
  sh TEZZ/tests/gui/desktop-session.sh sway python3 benchmarks/gui/wayland_display.py window <host_gui_wayland_smoke> <pointer-fixture>
TN_TEST_SWAY_OUTPUTS=2 TN_TEST_SWAY_CONFIG="$PWD/TEZZ/tests/gui/sway-mixed.conf" \
  sh TEZZ/tests/gui/desktop-session.sh sway python3 benchmarks/gui/wayland_display.py overlay <host_gui_wayland_smoke> <pointer-fixture>
```

The harness also accepts `same-scale` in a session with both outputs set
to 125%. It checks the display-change event and geometry while the
window's DPI stays constant.

Run the frame regression under Weston 14 with its development headers installed.
It verifies client pointer coordinates, edge resizing, fixed size limits,
minimize requests, title-bar double-clicks, maximize and restore, and guarded
mouse and touch close.

```sh
sh TEZZ/tests/gui/wayland_frame_session.sh <native-sdk/bin>
```

The file-drop regression uses a separate Wayland client to send file lists
through the compositor. It covers delayed transfers, exact drop coordinates,
UTF-8 filenames, short buffers, unsupported offers, and cancellation.

```sh
sh TEZZ/tests/gui/wayland_frame_session.sh <native-sdk/bin> drop
```

Run the outbound regression with `drag`. Set `TN_WAYLAND_DRAG_LANGUAGE=1`
to also verify the public API in a native executable and in bytecode.

```sh
TN_WAYLAND_DRAG_LANGUAGE=1 sh TEZZ/tests/gui/wayland_frame_session.sh <native-sdk/bin> drag
```

## Linux X11 windows

Run the X11 file-drag suite under Xvfb with the XTest development library.
The fixture uses a separate X client to verify the delivered paths and the
XDND exchange. Set `TN_X11_DRAG_LANGUAGE=1` to check the public API in both
native and bytecode execution.

```sh
TN_X11_DRAG_LANGUAGE=1 sh TEZZ/tests/gui/x11_drag_session.sh <native-sdk/bin>
```

Build the compiler and runtime with the X11, Xext, and Xrender development
packages. The shared backend supports independent windows on the same GUI
thread, draggable overlays, software framebuffer presentation, resize,
mouse, wheel, keyboard, and Unicode input. Each managed window
has its own event queue and framebuffer. The same `.tn` code and `.tcss` layouts run on Windows
and Linux. XWayland provides windowing and the reflective rim. Live desktop
refraction is available on X11, and a compositor is required for the transparent
center.

Use `tzgui_native.window_init` for a single window or `window_create` for
independent windows. Pump events once per GUI thread and use
`window_event_next` to read each window's queue. A guarded close produces
`TZ_WINDOW_CLOSE_REQUEST` until the application accepts or declines it
with `window_close_reply`. After a resize, call `window_sync_resize` to
replace the framebuffer while preserving overlapping pixels.

Pass `dip=1` to `window_create` to specify dimensions in 96-DPI units.
On X11 builds with `libxrandr-dev` and a RandR 1.5 or newer server, the runtime
selects the monitor with the largest overlap with the window. It uses the
XSETTINGS `Xft/DPI` or `Xft.dpi` preference for the primary monitor, with
96 DPI as the default. A secondary monitor with valid physical dimensions
scales by its density relative to the primary. With a single monitor, missing
dimensions, or a compositor-managed XWayland session, the desktop DPI applies.
A scale change emits `TZ_WINDOW_DPI_CHANGED` for both logical and pixel-sized
windows. Logical windows resize and preserve overlapping framebuffer pixels
when the app calls `window_sync_resize`. Pixel-sized windows keep their dimensions.
[XSETTINGS](https://specifications.freedesktop.org/xsettings/latest/) · [RandR monitor geometry](https://manpages.debian.org/bookworm/x11-xserver-utils/xrandr.1.en.html)

```sh
tezzc buildexe TEZZ/examples/dx/native_theme.tn native-theme --verify
./native-theme
tezzc buildexe TEZZ/examples/dx/native_two_windows.tn two-windows --verify
./two-windows
```

Install the Fontconfig and FreeType development libraries when building
TEZZC to enable styled text on Linux. Add Pango and Cairo for complex-script
shaping, font fallback, and bidirectional layout. `gui_text_style`,
`gui_text_measure`, and `gui_text_bounds` use the same shaping path for UTF-8
strings up to 4,096 bytes. When a color font such as Noto Color Emoji is
available and the runtime is built with Pango 1.50 or later, the renderer
preserves color glyphs. The same text run can contain styled monochrome text
and color emoji. Builds with the basic X11 dependencies can use the bitmap
text path. [Pango text layout](https://gnome.pages.gitlab.gnome.org/pango/Pango/method.Layout.get_pixel_extents.html) · [Pango color glyphs](https://docs.gtk.org/Pango/struct.GlyphVisAttr.html)

Windows draws emoji and other color glyphs in styled framebuffer text and
native text layers using DirectWrite and Direct2D. A UTF-8 run can combine
ordinary text in the requested RGB color with emoji in the system font's
palette. Use `Segoe UI Emoji` to request the Windows emoji family explicitly.
Ordinary labels continue to use the cached GDI renderer. [Windows color fonts](https://learn.microsoft.com/en-us/windows/win32/directwrite/color-fonts)

On X11 the focused window receives one `TZ_EVENT_TEXT` per committed Unicode
scalar. With an input method that advertises preedit callbacks, opt in with
`fb_ime_preedit_mode(1)`. `TZ_EVENT_IME` reports whether composition is active
in `key`, the caret's codepoint offset in `mods`, and the current codepoint
count in `data`. Read the UTF-8 snapshot with `fb_ime_preedit_text`. The call
returns its byte length and supports a null buffer to query that length. A
short buffer returns `-2`. The default input-method rendering remains available
when callback mode returns `-3`. `TZ_EVENT_KEY` reports navigation and
shortcuts. [Unicode input example](../TEZZ/examples/dx/native_unicode_input.tn) · [Xlib input methods](https://xorg.freedesktop.org/archive/current/doc/libX11/libX11/libX11.html)

Use `fb_clipboard_set_text` and `fb_clipboard_get_text` to exchange UTF-8 text
with other X11 applications. The runtime handles the X11 `CLIPBOARD` selection
and incremental transfers up to 16 MiB. A desktop clipboard manager can keep
the selection after the final window closes. [X11 clipboard conventions](https://www.x.org/docs/ICCCM/icccm.pdf)

Build with GIO and run in a session with an XDG FileChooser portal to use
`fb_dialog_path` for open, save, and folder selection on Linux. It returns a
local UTF-8 path with the same result codes as Windows. For Save, `extension`
suggests an initial filename. [XDG FileChooser](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.FileChooser.html)

`fb_dialog_message` uses an owned X11 window and the shared framebuffer. It
supports Info, Error, OK/Cancel, and Yes/No. Use Tab, Left, or Right to move
between buttons and Enter or Space to activate the focused button. Decision
dialogs initially focus Cancel or No. A long message scrolls with the wheel,
Up and Down, Page Up and Page Down, Home, and End. The X11 runtime accepts
titles up to 1,024 UTF-8 bytes and messages up to 8,192 bytes. Use the same
API from a guarded close handler. [TezzNative dialog example](../TEZZ/examples/dx/native_message_dialog.tn)

On Linux, enable the ATK bridge to expose the application through AT-SPI.
The retained app loop publishes accessibility after layout. Native editors
and collections contribute their own text, caret, selection, and editing
interfaces to the same window. On Wayland, the compositor owns global
window positioning and IME routing. Use window coordinates for accessible
geometry. [Shared accessibility contract](#text-input-and-accessibility) ? [AT-SPI interfaces](https://ubuntu.com/desktop/docs/en/latest/reference/accessibility/dbus/)

For the 32-bit Linux distribution build, `tezzc buildir --target hosted-c`
lowers the same TezzNative source to C for the system toolchain to link with
the target runtime. See the [GUI implementation plan](TEZZNATIVE_GUI_IMPLEMENTATION_PLAN.md)
for the platform work still open.

## Native Windows windows

The Windows framebuffer host uses Win32 and GDI from the operating system.
It requires no GUI toolkit. Run the [native window example](../TEZZ/examples/dx/native_window.tn)
from a checkout with a rebuilt compiler and matching runtime.

```powershell
tezzc buildexe TEZZ/examples/dx/native_window.tn native_window.exe --verify
.\native_window.exe
```

On 32-bit Windows, use the x86 SDK's `tezzc.exe` and matching `tnrt.dll`.
For a console-free app, add `--windows-gui` to `buildexe`. The compiler
stages the matching runtime beside the executable. On the x86 SDK,
`tezzc run` still defaults to bytecode. The x86 native emitter supports
the hosted Windows GUI and selected runtime imports used by the GUI
examples. Other native imports and function pointers to hosted x86
imports need bytecode.

Use `tzgui_native.window_init` for a single window and `window_close` to release
it. For independent windows on the same GUI thread, call
`tzgui_native.window_create(&window, title, width, height, dip)` with a
zero-initialized `TzWindow` for each one. Pass `dip=1` for 96-DPI units or
`dip=0` for pixels. Keep each window on its creating thread and call
`window_close` once you have finished reading its events. Each window has its
own framebuffer, edit controls, menus, and input events.

The window helpers select the supplied window. Call `window_select` explicitly
before calling low-level drawing, window, menu, or edit APIs on that window.
Selection directs subsequent calls and leaves Windows keyboard focus alone.
Read native events with `window_event_next`. It returns `1` for an event, `0`
when the queue is empty, and `-1` on invalid arguments. The closed event can be
read after Windows closes the window. Use `window_close` to release that handle.
The process-wide synthetic events from `gui_event_push_*` stay in the
`gui_event_next` path.

The [two-window example](../TEZZ/examples/dx/native_two_windows.tn) keeps either
window usable after the other closes. Use the `fb_window_*` calls directly
when working without `TzWindow`. `fb_window_create` returns a positive handle
and preserves the selected window. `fb_window_select(0)` selects the single
window opened by the legacy initializers. `fb_window_release` closes an open
managed window and discards its remaining events. Releasing the selected
window selects the legacy window. All three calls return `-3` on unsupported
platforms.

On Windows, `fb_pump_events` dispatches Win32 messages, including the
title-bar close request. Check `window_is_open` after pumping and call
`fb_wait_events` when the app is idle.
Use `gui_win.fb_wait_events_ms` when the app has periodic work. A timeout
returns 1. The Windows message pump services the entire owning thread,
including helper windows and thread messages.

Presentation scales the existing framebuffer to the client area during resize.
Call `window_sync_resize` to adopt the new pixel dimensions. A return of `1`
means the framebuffer was replaced and the overlapping image was copied.
Refresh retained layout and any copied `GuiSurface` before drawing again.
A return of `0` means the allocation is unchanged, including while minimized.
A return of `-1` indicates failure and leaves an existing allocation intact.
The framebuffer pointer expires when a resize replaces it or the window closes.

### Retained layers and frame pacing

Software is the default for each window. Use
`gui_win.fb_present_set_mode(TZ_PRESENT_HARDWARE)` to request hardware
and `fb_present_mode()` after presenting to check the active path. The
active mode is 1 for hardware and 0 for software. Linux can report 2 for
the software EGL test path when explicitly enabled with
`TEZZ_GUI_EGL_SOFTWARE=1`. Pass 0 to restore the default. The setter
returns 0 for an accepted request, `-1` for a closed window or invalid
mode, and `-3` if the hardware path is unavailable.

| Platform | Hardware path | Software and native controls |
| --- | --- | --- |
| Windows | Direct3D 11 presents the ordinary retained window through DXGI. Native editors and collections keep their own windows and stack above the GPU surface. | GDI handles invalid devices, interactive resize, and rounded overlays. Hardware is retried after one second. |
| X11 | Optional system EGL and OpenGL ES 3 blend damaged retained layers with cached textures. The composed region goes to the X11 drawable. | The software compositor blends the same premultiplied pixels. X11 child windows keep their native stacking and clipping. |
| Wayland | The same EGL compositor supplies the damaged region for `wl_shm` submission. | Wayland composes native editors and collections over the framebuffer and retains undamaged buffer regions for ordinary windows. |

The default Linux EGL compositor reads back only the damaged region and
retries context failures after two seconds. Systems without a usable driver keep
software rendering. PNG pixels, font shaping, and ordinary framebuffer
widget painting retain their CPU paths.
[DXGI dirty rectangles](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-1-2-presentation-improvements)
[Wayland core protocol](https://wayland.freedesktop.org/docs/html/apa.html)

#### Composite image layers

Image layers paint over the selected window's framebuffer. Create one with
`gui_win.fb_layer_create(width, height)` and keep the positive ID. A new
layer is transparent at the window origin, with z-order zero and opacity 255.
Use `fb_layer_place(id, x, y, z, opacity)` to move, reorder, fade, or hide it.
Coordinates are framebuffer pixels and may be negative. Higher z values
paint later. At equal z, newer layers paint later. Opacity ranges from
0 (hidden) to 255 (full source opacity).
`fb_layer_transform(id, x, y, width, height, z, opacity)` also changes the
destination size. The layer's source coordinates and source dimensions
continue to govern writes, clipping, and style.

`fb_layer_write(id, x, y, width, height, pixels, stride, capacity)` copies a
rectangle of straight-alpha `u32` pixels in `0xAARRGGBB` format. Its origin
is inside the layer. The stride and capacity count pixels, and stride may
include row padding. The runtime copies the pixels during the call so the
source buffer may be reused immediately. `fb_layer_remove(id)` frees the
layer. Closing the window frees all of its layers.

Writes and placement changes track both old and new visible bounds.
Managed windows submit this damage automatically. For direct presentation,
call `fb_present_rect` or `fb_present`. `fb_scene_damage` reports pending
damage as four integers in x, y, width, height order. Moves, opacity, and
z-order changes reuse texture contents. Raw framebuffer reads return the
base pixels. Native child controls appear above the retained layers.

Each window supports 32 layers and 64 MiB of layer pixel storage, with up
to 8,192 pixels per dimension. Layer operations return zero on success,
apart from creation, which returns an ID. They return `-1` for invalid
arguments, stale IDs, or the wrong window, `-2` when creation reaches a
resource limit or fails to allocate, and `-3` on unsupported platforms.
Use `TZ_GUI_CAP_RETAINED_LAYERS` to query support for a desktop window.
#### Render rounded panels

Use `fb_layer_shape(width, height)` for a procedural layer. Set its style
with `fb_layer_shape_style(id, radius, first, last, axis, border_width, border)`.
Colors use straight-alpha `0xAARRGGBB`. Pass the same color for both stops
for a solid fill, or choose `TZ_LAYER_HORIZONTAL` or `TZ_LAYER_VERTICAL`
for a gradient. Stops interpolate in premultiplied color space. Radius and
border width are in framebuffer pixels. The radius clamps to half the
shorter side. A border wider than the interior fills the shape.

Shape layers share the image-layer limits, placement, opacity, and z-order.
`fb_layer_write` accepts image layers. `fb_layer_shape_style` accepts shape
layers. Use `fb_layer_remove` with either kind. A new shape is transparent
until styled. Style changes invalidate the affected area for the next paint.

Direct3D draws the fill, rounded edges, and border from shader parameters.
The Linux and GDI paths use a cached raster, regenerated when the shape's
style changes. The
[two-window example](../TEZZ/examples/dx/native_two_windows.tn) places a
translucent gradient panel in Project. [HLSL interpolation](https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/dx-graphics-hlsl-lerp)

#### Composite text and clip layers

Use `fb_layer_text(width, height)` to create a transparent label layer, then
`fb_layer_text_set(id, text, color, size, weight, family)` to draw a label.
Text is one UTF-8 line with up to 8,192 bytes. The raster starts at the
layer's top-left and clips at its edges. Font size uses framebuffer pixels,
weight ranges from 100 to 900, and an empty or null family selects the
platform default.
Colors use straight-alpha `0xAARRGGBB`. Set an empty string to clear the
label. A text layer can be up to 4,096 by 1,024 pixels and shares the
window's layer storage limits.

The runtime rasterizes glyphs when text or style changes. Windows uses
DirectWrite or GDI. The Linux font-enabled build uses its host font stack.
Repeating identical settings reuses the raster. Placement and opacity
changes reuse it as well. The layer owns its text and font name, and the
caller may reuse its strings after the call. Invalid UTF-8, invalid
arguments, and failed draws leave the previous label available.
[Windows Unicode text drawing](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-exttextoutw)

`fb_layer_clip(id, left, top, right, bottom)` clips any layer to a rectangle
in its local pixel coordinates. Right and bottom are exclusive. Equal
edges hide the layer and the full bounds restore it. The clip moves with
the layer and preserves its content. For example, clipping the left half
of an image reveals the remaining half at its original position.

The [two-window example](../TEZZ/examples/dx/native_two_windows.tn)
composites a label over its gradient panel. Use native edit controls for
editable text.

#### Animate retained layers

Import `tzgui.scene` for `TzLayerVisual`, `TzLayerPose`, and
`TzLayerPaint`. Set a layer immediately with `scene.layer_set_visual`.
Use `tzgui.app.app_layer_transition` with the managed window, layer ID,
start and target visuals, duration in milliseconds, and a layer easing
value. A pose contains position, destination size, z-order, and opacity.
For shapes, set `shape` to true and give the colors, radius, border, and
gradient direction in the paint field. Z-order and gradient direction
take effect at the finish. Retargeting begins with the last rendered
visual, and `app_layer_cancel` leaves the layer at its current visual.
With reduced motion enabled, a transition applies its target immediately.

Call `fb_frame_info` with four integers to read the display period in
microseconds, the last timing sample on the monotonic clock, the ready
flag, and the timing source. Wayland exposes frame callbacks and the
output period. Win32 uses the monitor rate and a matching DWM timing
sample when available. X11 uses the active RandR mode's rate and a timer.
The managed loop uses these to schedule work and waits while the window
has a frame pending or is minimized.

Call `fb_window_limits(min_w, min_h, max_w, max_h)` to bound interactive
client resizing in 96-DPI units on Windows, X11 and Wayland. Zero disables the
corresponding application bound. Windows includes the frame and menu in
the outer-window constraints. X11 refreshes its pixel size hints when DPI
changes, including for windows opened with pixel dimensions. Wayland
passes logical limits to the compositor. `fb_window_title(title)` updates
the UTF-8 caption. Read or change the window state with
`fb_window_state()` and `fb_window_show(state)`. The supported values are
`TZ_WINDOW_NORMAL`, `TZ_WINDOW_MINIMIZED`, `TZ_WINDOW_MAXIMIZED`,
and `TZ_WINDOW_FULLSCREEN`.
[Microsoft window sizing documentation](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-getminmaxinfo)


`gui` is the low-level framebuffer layer. It provides clipped pixel, rectangle,
rounded-rectangle, outline, and RGB gradient operations. Rectangles write rows
directly into the framebuffer, avoiding a bounds check and function call for
every pixel. `gui_clip_set` and `gui_clip_reset` provide a temporary
screen-space clip for pixel and rectangle-based drawing; backend text remains
rendered by the platform text path. Styled GDI text respects the active clip.

`tzgui` is the retained UI layer. A `TzWidgetTree` stores widgets by stable ID,
tracks damage, paints by z-order, and now supports parent-relative absolute
layout, row and column flex layout, and grid layout. Flex containers support padding, gaps,
justify and cross-axis alignment; children support margins, grow, shrink, and
alignment overrides. `tree_hit_test` returns the topmost visible, enabled
hit-testable widget ID.

Widgets can use solid or vertical/horizontal gradient fills, rounded corners,
borders, shadows, text padding, and left/center/right text alignment. `tzcss`
can apply its shared box and flex properties to retained widgets with
`css_apply_widget` and `css_apply_layout`; its existing direct renderer still
provides the richer font and visual effects path.
Retained widget text is borrowed: keep a dynamic string alive until it is
replaced or the tree is deinitialized. Use `widget_add_text` when adding a
widget with text, then `widget_set_text` for updates. String literals have a
static lifetime and can be passed directly.
State colors cover hover, press, disabled, and focus feedback. Damage includes
the old and new drawing bounds when widgets change. Repainting those regions
in z-order preserves overlapping widgets without repainting the whole frame.
Use `focus_color = -1` to disable a widget's focus outline; RGB value `0` is
available for a black state color.

### Build responsive themes with TCSS

The SDK embeds a TezzNative design system. Put `@design;` before the first
rule to use its tokens and classes. An application can override those tokens
or supply its own.

```css
@design;
@tokens { --card-inset: 20dp; }
@theme contrast { @tokens { --card-inset: 24dp; } }

.surface {
    display: flex;
    flex-wrap: wrap;
    width: 100%;
    padding: var(--card-inset);
    gap: var(--space);
    overflow: hidden;
}

.surface .action {
    inline-size: max-content;
    min-inline-size: 120dp;
    max-inline-size: 100%;
    margin-inline-end: 4dp;
}

@media (max-width: 560dp) {
    .surface .action { width: 100%; }
}
```

The grammar accepts `/* comments */`, one class per rule, an optional
scope class separated by whitespace, and an optional state suffix on the last
class. Identifiers are case-sensitive ASCII and hold up to 31 bytes. Names in
`@tokens` and `var()` begin with `--` before the identifier. The caller supplies
the widget class list and its enclosing component scopes as whitespace-separated
strings. TCSS does not search arbitrary parents or interpret browser selectors.

Matching declarations override earlier declarations for the same property and
state, in source order. Scope, state, and conditional groups filter matches
without adding specificity. Declare a base token before its first use. The last
matching token value wins, and every variant must be valid for each property that
uses it. Tokens accept single scalars. Use separate longhand declarations for
multiple tokens or a border where both width and color are tokens.

Conditional groups support `@theme light|dark|contrast`, `@motion normal|reduce`,
and `@media (min-width: 560dp)` or `@media (max-width: 560dp)`. Width bounds are
inclusive. Nested conditions must all match. Pass the actual framebuffer width
and height, window DPI, theme ID (1 light, 2 dark, 3 high contrast), and reduced
motion flag in a `TzCssEnvironment`. Breakpoints use logical width at 96 DPI.
The host application supplies the theme and motion preference.

| Area | Supported declarations |
| --- | --- |
| Paint | RGB hex `background`, `color`, `border-color`, `border-width`, `border-radius`, and `border` shorthand |
| Typography and icons | `font-size`, `font-weight`, `font-family: system-ui\|sans-serif\|serif\|monospace\|emoji`, `text-align` including logical `start` and `end`, `text-wrap: wrap`, `icon-size`, and `icon-color` |
| Box | `width`, `height`, their min/max variants, equivalent `inline-size` and `block-size` forms, `padding`, `margin`, physical edges and inline start/end edges |
| Flex | `display: flex`, `flex-direction`, `flex-wrap`, `gap`, `justify-content`, `align-items`, `align-self`, `flex-grow`, and `flex-shrink` |
| Grid | `display: grid`, `grid-template-columns`, `grid-template-rows`, `grid-column`, `grid-row`, `gap`, `align-items`, and `align-self` |
| Flow | `direction: inherit\|ltr\|rtl`, `overflow: visible\|hidden\|auto`. `display: block` uses requested child positions. |
| States | `:hover` sets background and border color, `:active` sets background, `:disabled` sets background and foreground, and `:focus` sets the outline color. |

Zero-initialize `TzCssSheet` before first use and call `css_sheet_deinit` when
finished. Sheets allow up to 1 MiB of source, 4,096 rules, 1,024 token entries,
eight levels of conditional groups, and 63 bytes per token scalar.
`css_sheet_parse` and `tcss_load` report a byte offset and empty the rule set on
failure. `css_sheet_replace` and `tcss_reload` preserve the previous sheet on
failure and fill a `TzCssDiagnostic` with a zero-based byte offset and one-based
UTF-8 line and column. Status is `0` on success, `-1` for invalid arguments or
extension, `-2` for an invalid stylesheet or a rule-storage limit, and `-3` for
a read failure or the source byte limit.

Use `css_sheet_apply` for one-time application with default display metrics or
`css_sheet_apply_in` for one-time application with a supplied context. Apply
the styles, then call `tzgui.tree_layout`. For live restyling, capture the base
styles with `css_bind` after mounting the widgets. Call `css_refresh` for those
bindings on viewport, DPI, stylesheet, or preference changes. It restores the
baseline styling before applying the current cascade and runs layout once.
Widget IDs, text, enabled state, component payloads, and focus survive the refresh.
Keep class strings, scope strings, and baseline font names valid for the life
of their bindings.

Responsive lengths accept `px`, `dp`, and unitless zero where a zero value is
meaningful. Dimensions and Grid tracks also accept percentages against the
parent content axis. Fractional lengths support three decimal places and round
half up to device pixels. The one-time legacy path keeps proportional sizing
for whole-pixel rules when the stylesheet uses the original declarations alone.
Responsive styles retain their resolved font, spacing, and border sizes while
the window resizes. Refresh bindings with the new DPI when display scaling changes.

Use `fill` on `width`, `height`, `inline-size`, or `block-size` to fill available
space on that axis. A root widget fills the window. An absolute child fills
from its requested position within the padded viewport. A flex child shares
remaining main-axis space with other growing children and can stretch across
the cross axis. A grid child fills its assigned cell. Margins and min/max
sizes still apply.

```css
.workspace { display: flex; flex-direction: column; width: fill; height: fill; padding: 20dp; gap: 12dp; }
.toolbar { width: fill; height: 44dp; flex-shrink: 0; }
.content { width: fill; height: fill; overflow: hidden; }
```

For layouts authored in TezzNative, call
`tzgui.widget_set_fill(tree, widget_id, true, true)` to enable both axes,
followed by `tzgui.tree_layout(tree)` or an app layout request.
Text widgets can use `min-content` for the longest word and `max-content` for
the longest unwrapped line. Block intrinsic sizing measures wrapped text at the
assigned width. Text wraps at whitespace and falls back to Unicode grapheme
boundaries for long unbroken text, keeping emoji sequences and combining marks
together. Windows uses DirectWrite for shaping and Direct2D for drawing,
including color glyphs. Linux uses Pango/Cairo when available. Color emoji
depend on the installed fonts and renderer. Text exceeding its
content rectangle is clipped. Logical inline edges take precedence over the
corresponding physical edge.

Flex wrapping makes a new line when the next item, its margins, and the gap
exceed the available main axis. A Flex row with `height: auto` measures
its visible children at the available width. Its height includes the
tallest child on each line, child margins, gaps between lines, and the
row's top and bottom padding. A Flex column with `height: auto` sums
the children's base heights, margins, gaps, and padding. Grid places
spans and resolves columns before measuring wrapped labels and nested
panels for automatic rows. Use `grid-template-rows: auto` for content
and `1fr` to share space in a container with a defined height.
An intrinsic measurement chain is limited to 64 nested levels.
Use intrinsic or fixed child heights to avoid a percentage depending on
the height being measured. Grow and shrink respect min/max sizes and
redistribute an unused share. Grid accepts 16 explicit tracks per axis using
fixed lengths, `auto`, positive whole `fr` weights, and `minmax(min, max)`.
The lower limit is a length or automatic intrinsic size, and the upper limit
is a length or `fr`. Extra rows size automatically, up to 256 rows. Explicit
cells reserve space first. Grid and flex allocate fractional shares in source
order. RTL mirrors horizontal geometry while preserving widget identity,
tab order, and explicit grid numbering. Minimum sizes can cause overflow.
Responsive Flex and Grid containers clip descendants by default.
`overflow: hidden` also applies this clipping to absolute containers.
`overflow: visible` permits a child to extend beyond its container.
The window and scroll viewports bound painting, hit testing, focus, and
native input geometry. Retained text stays within its own padded content
box, including inside a container with `overflow: visible`. For oversized
content that needs to remain reachable, use `overflow: auto` on a
bounded container or set a content extent with `widget_set_viewport`.
Enable visible scrollbars with `widget_set_scrollbars`.
Flex and Grid size their tracks using the area inside the scrollbar gutters.
The Workspace and Notification Settings examples use vertical scrolling
for short windows and reflow their controls at narrow widths.
Overlapping explicit Grid cells and out-of-range placements return `-2`
from layout.

The design system supplies `.tz-surface`, `.tz-title`, `.tz-heading`, `.tz-body`,
`.tz-caption`, `.tz-code`, `.tz-emoji`, `.tz-icon`, `.tz-button`, and
`.tz-primary`. Semantic tokens cover typography,
spacing, outlines, palettes, and control states. Reduced motion makes retained
bounds animations complete immediately. Pass `css_collection_style` to
`tzgui_native.collection_set_style` to map semantic colors, row sizing and
typography to native collections. Native editors use platform chrome and
editing behavior. `css_rich_selection_style` applies the design text color and
size to a rich editor's current selection when the app explicitly requests it.

Resize [Notification Settings](../TEZZ/examples/dx/native_theme.tn) or switch
between English, German and Arabic, light, dark and high contrast, and normal
and reduced motion. Its [TCSS source](../TEZZ/examples/dx/native_theme.tcss)
uses `tz-toolbar` on a panel and `tz-button tz-compact` on each control.
The toolbar wraps with an 8 dp gap and 12 dp padding by default. The compact
variant has a 32 dp minimum height and grows for wrapped text. Regular
`tz-button` controls retain their 46 dp minimum. For a toolbar that adapts
to translated labels, bind the buttons with the panel's class in their scope.

```css
@design;
.preferences .tz-button {
    inline-size: max-content;
    max-inline-size: 100%;
    flex-grow: 1;
}
```

Run the example from the repository
or SDK root so it can load its stylesheet.

```powershell
tezzc buildexe TEZZ/examples/dx/native_theme.tn native_theme.exe --windows-gui --verify
.\native_theme.exe
```

## Controls, navigation, and large data

Build a retained screen from `tzgui.controls`, `tzgui.navigation`, and
`tzgui.data_view`. The [Workspace example](../TEZZ/examples/dx/workspace.tn)
opens a deterministic 100,000-record fixture and demonstrates the shared
control APIs on the same application loop used by Notification Settings.

### Retained controls and native editing

- Set the kind on an application-owned `TzControl` and call `control_mount`
  with a key and widget spec. Buttons, toggles, checks, radios, sliders, and
  progress controls support retained painting and TCSS styling. Point all
  members of an exclusive radio group at the same `TzRadioGroup`. Sliders
  support pointer and touch dragging and keyboard steps, Home, and End.
  Give a labeled range control enough height for a caption and a track.
  Track paint and pointer input share the same bounds, including in RTL.
- Read a value with `control_value` and assign it with `control_set`. User
  changes call the optional `changed` handler. Programmatic assignments update
  presentation without recursively invoking the handler.
- `text_input_open` places a native editor over a retained anchor.
  Keep its `TzTextInput` at a stable address while mounted. The app loop
  positions and clips the editor after layout, including after resize, DPI,
  and visibility changes. Removing the anchor closes the editor. Use
  `text_input_close` to close it earlier. Call `text_input_style_from_anchor`
  to apply the anchor's background, text color, and font to a supported native
  editor. The app loop routes Tab and
  Shift+Tab between retained widgets and native editors. Use
  `tzgui.app.app_focus` for explicit focus changes. Use native editing flags
  for multiline, read-only, password, and rich text where appropriate.
- Import `tzgui.retained_input` for a retained single-line field on a
  compositor-owned surface or inside a normal desktop widget tree.
  Keep its `TzRetainedInput` alive until the widget is removed. It owns the
  text and its undo history. Selection offsets count UTF-8 bytes and must
  fall on scalar boundaries. Use `retained_input_commit` for a complete
  multi-scalar input-method commit. `TzRetainedClipboard` lets the host
  provide synchronous clipboard read and write operations.
- `form_validate` takes text inputs, error label IDs and optional validators.
  It copies error messages into the labels and returns the first invalid
  input's anchor ID, zero for a valid form, or a negative error. Callers can
  move focus to the invalid anchor with `app_focus`.
- `menu_group`, `menu_item`, `message_dialog`, and `path_dialog`
  select the owning window and forward to desktop services. Handle commands
  through `TZ_EVENT_MENU`. Use the desktop capability query for provider
  availability and handle negative errors from the native service.
- `navigation_add` registers a keyed panel and an optional tab button.
  `navigation_tab` handles a tab activation. Use `navigation_show` with
  history enabled and `navigation_back` for a separate navigation flow.
  The navigation object supports 32 pages and 32 history entries. Keep its
  state and the mounted panel IDs valid for the lifetime of the navigation.
  A previously focused widget in a page can regain focus on return.

### Resizable split panes

Import `tzgui.split` and initialize a `TzSplitSpec` with `split_spec()`.
Pass the managed window, a component key, a `TzWidgetSpec` for the
container, the split specification, and a zero-initialized `TzSplitPane`
to `split_mount`. Mount content under `split.first` and `split.second`.
The container owns the two panels and the divider. Remove `split.widget`
to release the subtree. Keep the split record and accessible label alive
as long as it is mounted.

| Setting | Behavior |
| --- | --- |
| `axis` | `TZ_SPLIT_HORIZONTAL` arranges panes side by side. `TZ_SPLIT_VERTICAL` stacks them. Horizontal layouts follow the container's writing direction. |
| `minimum_first`, `minimum_second`, and `divider_size` | Measured in logical pixels at 96 DPI. When the window is too small, the panes share the shortage and their content stays clipped. |
| `stack_below` | A positive logical width at which a horizontal split switches to vertical. Zero keeps the requested axis. |
| `position` | The preferred size of the first pane in thousandths of the available space. A value of `500` divides it equally. |

Drag the divider with the mouse or a touch contact. Focus it with Tab
and use the arrow keys along its axis. Home and End move to the allowed
limits. Assistive technology can read and change the divider's range
value. `split_position` returns the preferred position for saving app
settings. Restore it with `split_set_position`, which schedules layout
and returns `1` for a change, `0` for the same value, or `-1` on error.
The preferred position survives a temporary size restriction.

Open **Collections** in the Workspace example to resize the Folders
and Bookmarks views. A narrow window stacks the same views and keeps
their selection and scroll state.

### Dockable tools and saved layouts

Import `tzgui.dock` to mount tabbed groups in a managed window. Initialize a
`TzDock` with `dock_init`, give each group and tool a stable positive key, then
use `dock_group_mount` and `dock_add`. A workspace supports eight groups and
sixteen tools. Call `dock_event` from the window's event handler and
`dock_prepare` from its prepare handler. Keep the dock record at the same
address until its windows close.

Tools have a mount callback and optional prepare and event callbacks. Moving a
docked tool preserves its tab, content widget IDs, and remembered focus.
Floating a tool mounts a view in an owned native window. Its callbacks receive
the floating flag so they can bind that view to the same app model. Closing a
floating window returns its tool to its remembered group. Closing the workspace
closes its owned windows.

Drag a tab into another group, drop it on a tab to insert before that tab, or
drag it outside the workspace to float it. With the tab focused, Ctrl+Left and
Ctrl+Right move it between groups, and Ctrl+Enter floats it. The floating view
provides a **Dock panel** button. An app can also use `dock_move`, `dock_float`,
and `dock_redock` from its own commands.

Import `tzgui.dock_layout` to capture the group order, selected tools, floating
sizes, and an optional split position. `dock_snapshot` returns caller-owned
versioned JSON for `dock_restore`. Restoration checks the complete document
before applying it. Unknown tools are skipped, and a tool whose group is absent
returns to its original group. Floating windows open under the current window
manager and size themselves against the workspace display when its dimensions
are available.

`dock_save` and `dock_load` offer file persistence for one workspace writer.
They alternate between the supplied path and its `.previous` checkpoint.
Loading selects the newest valid copy. The Workspace Tools example accepts a
layout path as its first program argument and uses `workspace-layout.json` in
the working directory by default.

### Searchable choices, dates, and property rows

`tzgui.property.property_row_mount` creates a responsive label and a field
container. Mount the input under `row.field` and give the input an accessible
name that describes the property.

`tzgui.choice.choice_mount` creates a searchable choice backed by a borrowed
array of labels. Use `choice_set` for a programmatic selection. In the popup,
filter the labels, select a result, and press Enter or choose **Select**.
The callback receives the zero-based option index.

`tzgui.calendar.date_picker_mount` creates a Gregorian date picker with
inclusive minimum and maximum dates. Dates are integers in `YYYYMMDD` form.
Use the arrow keys to move by days or weeks, Page Up and Page Down to change
months, and Enter to commit. The date callback runs after a user changes the
value. `date_picker_set` assigns a date from application code.

Call each control's event and prepare functions from its window handlers.
Popups keep focus within the control while open and return focus to the opener
on dismissal. The [Workspace Tools example](../TEZZ/examples/dx/workspace_tools.tn)
shows these controls in the docked and floating Inspector.

### Observable state and validated forms

Import `tzgui.observable` for models and `tzgui.binding` for managed-window
bindings. Initialize each model in its final storage and share its address
across views. `TzValue<T>` holds any sized value. Use `int_init`, `bool_init`,
`float_init`, and `text_init` for the built-in comparison rules, or give
`value_init<T>` a comparison function for a custom type. `text_init` owns a
copy of each accepted UTF-8 string. `value_get<str>` borrows that copy until
the next successful replacement or deinitialization.

`TzObservableList<T>` stores records by value. Use `list_read` to copy an
item and `list_insert`, `list_append`, `list_set`, `list_remove`, `list_move`,
or `list_clear` to edit the collection. Keep storage referenced by record
pointers live for as long as the list uses it. `value_watch` and `list_watch`
deliver changes synchronously in subscription order. They return a ticket
for `changes_unwatch`. An optional release callback runs once after the
subscription detaches and any active delivery returns.

Use `changes_begin` and `changes_end` on `value_changes` or `list_changes`
to deliver one notification for a batch, including nested batches. Reads
see the current model throughout the batch. Equal value assignments skip
delivery. A subscriber may write another model or remove subscriptions.
A write that changes the source during its own notification returns an
error. Delivery continues to the other subscribers if one callback fails.
The first callback error is returned to the caller after the committed
write, so callers can distinguish presentation failures from field validation.

| Target | Binding |
| --- | --- |
| Widget text, visibility, or enablement | `bind_text` takes a text value. `bind_visible` and `bind_enabled` take Boolean values. |
| Checkbox, toggle, slider, or progress | `bind_control_bool` drives a checkbox or toggle. `bind_control_int` drives a slider or progress indicator. Set `two_way` for an editable control. Use matching slider limits and steps across views of the same model. |
| Native text field | `bind_edit` takes an owned text value and `TzEditBindingOptions`. Commit modes include live changes, explicit submission, and a read-only mirror. Single-line and multiline text are supported. Multiline drafts commit with LF line endings. |
| Custom view or data source | `bind_view<T>` and `bind_list<T>` call a typed presentation function at mount time and after each committed change or batch. |

For a validated editor, supply an error label and set `required` or provide
a callback that returns an error message or an empty string. A rejected
draft stays in its editor, the error label is announced, and the committed
value remains visible in peer views. Use `edit_commit` from a form action
and `edit_reset` to reload the committed text. The commit result reports
accepted, unchanged, or rejected, with negative values for operational errors.
An update from another view replaces any pending draft with the shared value.

Keep model mutations on the UI thread. Workers produce results through
`tzgui.work.app_work`, and its completion callback can update shared models
on the UI thread. Bindings detach when the target widget is removed, the
window closes, or the source is deinitialized. `binding_remove` also detaches
a single property explicitly. A bound editor follows its widget's layout,
visibility and enablement, and closes when its binding detaches.

The [Profile Forms example](../TEZZ/examples/dx/profile_forms.tn) opens two
windows over one model. Apply a valid display name, change a reminder setting,
or load defaults in the background to see both windows update.

```powershell
tezzc buildexe TEZZ/examples/dx/profile_forms.tn profile-forms.exe --windows-gui --verify
.\profile-forms.exe
```

On Linux, build with `tezzc buildexe TEZZ/examples/dx/profile_forms.tn profile-forms --verify` and run `./profile-forms`.

### Virtual lists, trees, and tables

`TzDataSource` specifies the row count, cell count, and callbacks. Supply one
column for a list, multiple columns for a table, and a parent callback for
a tree. Parent row slots come before their children. A source without custom
keys uses row slot plus one. When supplying custom keys, also provide the
inverse lookup and keep the positive keys unique and stable across snapshots.

| Need | API and behavior |
| --- | --- |
| Format a cell | The `read` callback writes complete UTF-8 bytes into a caller-owned buffer and returns the byte count. The renderer reads up to 511 bytes per cell. |
| Sort | `data_sort` performs a stable sort, preserving source order for ties. Trees sort siblings within each branch. Supply `compare` for numeric or domain-specific order. The default compares displayed text. |
| Search | `data_filter` searches displayed cells with ASCII case folding and retains matching descendants' ancestors. Queries allow up to 256 UTF-8 bytes. An empty query restores the unfiltered projection. |
| Replace rows | `data_replace` validates a new snapshot before replacing the old index. It preserves surviving key selection and expanded branches. Both source contexts stay valid during replacement. Use `data_refresh` when values change within the same slots. |
| Edit | Supply `write` to enable an inline native editor. Return zero to commit, a positive value to reject while keeping the draft, or a negative error. Forward native edit events with `data_view_editor_event`. |
| Navigate | Use arrow and page keys, Home and End, the mouse wheel, touch, or the scrollbar. A signed viewport offset and an independent selected key keep scrolling separate from selection. |

Initialize `TzDataIndex` with `data_init`, then mount `TzDataView` with
`data_view_mount`. Set column headers and optional relative weights on the
view. Allocate up to 64 columns and one million model rows. The index uses
linear storage for row metadata. Painting and hit testing operate on
visible rows through a single retained canvas, with at most one native
editor open in the view. Remove the view with `data_view_remove` before
deinitializing its index. The window also closes its native editors when
the application loop tears it down. State changes and model callbacks run
on the GUI thread.

Call `component_on_paint` on a keyed retained widget to implement a chart or
custom control. The callback receives the full widget bounds and the
intersection of the widget, viewport, and dirty region. Use
`component_invalidate` when its model changes. The Workspace's chart changes
with the slider alongside an ordinary retained progress control.

From the repository root, run the Workspace by opening Records, Collections,
or Controls. Use Ctrl+F to search the generated fixture, click a header to
sort, and select a task name before pressing F2 or clicking **Edit name**.
Enter commits a valid edit. Fixture edits live in memory.

```powershell
tezzc buildexe TEZZ/examples/dx/workspace.tn workspace.exe --windows-gui --verify
.\workspace.exe
```

On Linux, use `tezzc buildexe TEZZ/examples/dx/workspace.tn workspace --verify`
and run `./workspace`.

### Large data grids and remote paging

Use `data_update` when existing flat rows change and `data_splice` after
inserting or removing a contiguous range in the backing source. Both reuse
the filter results for untouched rows and maintain the current sort. Implement
`key` and `locate` together when row identity must survive changes in source
position. `data_replace` also supports a new hierarchy or an entirely new
source. A tree's parent row precedes its children.

Call `data_view_filter`, `data_view_sort`, or `data_view_query` for an
interactive flat grid. Sort and filter work runs in short slices on the UI
thread, using the old projection for input and painting until the new one is
ready. A newer query supersedes an unfinished one. Changes to the source
invalidate the pending projection and restart it with current data.
`data_view_query_busy` reports pending work. Provide a source `compare` or
`matches` callback to sort and filter directly over application data.

| Grid behavior | API |
| --- | --- |
| Resize and reorder | Drag a header divider to resize. Drag the header body to reorder. `data_view_column_resize` and `data_view_column_move` accept the logical column. Ctrl+Shift+Left or Right resizes and Alt+Left or Right moves the selected column. |
| Navigate wide columns | Use the horizontal scrollbar, Shift+wheel, or arrow keys. Keyboard selection reveals the cell. Ctrl+Space sorts by the selected column. |
| Render and edit | `TzDataColumn` sets widths, read-only state, a clipped cell renderer, a native editor configuration callback, and validation. Enter or F2 opens the editor. Positive validation results keep the draft. Sort and reorder retain the editor's row key and logical column. |
| Accessible grid | Windows exposes cells and headers through MSAA and UI Automation. Linux exposes AT-SPI Table and TableCell interfaces. The providers report logical row counts and the current displayed coordinates of mounted cells. Headers and cells support actions for sort, selection, and editing. |

Use `tzgui.data_paged.paged_grid_mount` for a remote provider. The worker
receives the requested range, sort, direction, and filter in `TzPageRequest`.
It supplies the remote total, stable row keys, and UTF-8 cells through
`page_result_rows`, `page_result_key`, and `page_result_cell`. The cache keeps
between two and eight pages of up to 128 rows each. The viewport requests its
missing pages. `TzPageOptions.rows` is the estimate shown before the first
page establishes the total. New queries or viewport changes cancel obsolete requests.
The worker can check `task.cancelled` and bound its I/O with transport timeouts.
Completions for superseded queries are discarded. A negative
`paged_grid_status` reports a failed page and `paged_grid_retry` requests it
again. Removing the view cancels its worker and releases the provider context
after the worker exits.

The dense flat index uses four `int` arrays and two byte arrays for each
allocated row slot plus one sentinel. Tree indexes use eight `int` arrays
and two byte arrays. `data_index_bytes` reports the allocated array size.
A pending local projection temporarily needs another flat index. Page-backed
indexes use sparse cached rows instead of dense row arrays. Each cached
page owns its keys, cell offsets, and UTF-8 strings, with at most 511 bytes
of text per cell. Accessible identities are allocated for visited rows.
Accessibility publishes a viewport slice within the desktop bridge's
1,024-node window budget. Grid coordinate queries can retrieve mounted cells.

The [Inventory Grid example](../TEZZ/examples/dx/inventory_grid.tn) has 25,000
rows and 24 columns. Filter by item name or edit a value in the **Units** column.

```powershell
tezzc buildexe TEZZ/examples/dx/inventory_grid.tn inventory-grid.exe --windows-gui --verify
.\inventory-grid.exe
```

On Linux, use `tezzc buildexe TEZZ/examples/dx/inventory_grid.tn inventory-grid --verify` and run `./inventory-grid`.

## Localized interfaces and gestures

Open an application locale with `tzgui.locale.locale_open`, a BCP 47 tag,
and a collation strength. `TZ_COLLATE_BASE` ignores accent and case
differences. `TZ_COLLATE_ACCENTS` preserves accents and ignores case.
`TZ_COLLATE_EXACT` preserves both. `locale_direction` returns 1 for LTR and
2 for RTL. Pass the direction into the root style and use logical padding,
logical alignment, and wrapping for translated labels.

`locale_number` accepts decimal text so a 64-bit integer or a decimal
fraction retains its precision across the native boundary. Pass a decimal
scale, or `-1` to keep the supplied number of fraction digits. `locale_date`
accepts Unix milliseconds, a time zone such as `UTC` or
`Asia/Kolkata`, and independent date and time styles. Both return the UTF-8
byte count, with `-2` for an undersized output buffer. `locale_plural` uses
cardinal or ordinal rules and keeps visible decimal digits such as the
trailing zero in `1.0`.

`tzgui.catalog.catalog_parse` reads a UTF-8 JSON object. `catalog_load`
reads the same format from disk. Give each message a string or a plural
object with `other` and any applicable `zero`, `one`, `two`, `few`, and
`many` forms. For example, English can use the following catalog.

```json
{
  "results": { "one": "{count} result", "other": "{count} results" },
  "search": "Search inventory"
}
```

Pass named values as `TzMessageArg` records to `catalog_message`. Pass
decimal text for plural selection, and format the displayed count separately
with `locale_number`. Double braces produce literal braces. A fallback
catalog uses its own plural rules. Failed loads keep the previous catalog.
Release catalogs with `catalog_close`, then close their borrowed locales.

Assign the locale to `TzDataSource.locale` for language-sensitive default
sorting and substring filtering in dense grids. Custom `compare` and
`matches` callbacks take precedence. A paged provider applies the requesting
application's locale on the server. Keep the locale alive while a grid or
projection borrows it.

The runtime opens the Windows system ICU or a compatible system ICU on Linux
when an application requests a locale. `locale_open` returns `-1` if the
locale service is unavailable. Applications can still load plain catalog
messages and use the default grid behavior. [Windows ICU documentation](https://learn.microsoft.com/en-us/windows/win32/intl/international-components-for-unicode--icu-) ·
[Unicode collation](https://www.unicode.org/reports/tr35/tr35-collation.html)

### Styling controls and inspecting layout

With `@design;`, use `.tz-choice` for retained checks, toggles, and radio
buttons, and use `.tz-range` for sliders and progress indicators. Override
`accent-color`, `track-color`, `control-size`, and `track-thickness`.
The range indicator and left/right keys follow RTL direction. For choice
controls, use logical padding to leave room for the indicator. Both presets
use the active light, dark, or high-contrast palette.

`inspect_widget` reports screen-space bounds, the visible clip, resolved
minimum and maximum dimensions, direction, DPI, and the native editor
handle. `inspect_declarations` takes a stylesheet binding and environment
and reports the winning rule index and byte offset for each property.
Token offsets record whether they point into the SDK design or the
application's stylesheet. `sheet_property_index` resolves logical aliases.

The retained anchor keeps its TCSS painting. Native plain editors receive
the anchor's geometry, clip, visibility, and enabled state, and use the
platform's text control styling. `css_rich_selection_style` explicitly
applies the theme text color and body size to a rich-edit selection.
`css_collection_style` explicitly transfers theme colors, font size,
row height, and caption height to a native list or tree.

### Pinch, scrolling, and pen

`app_set_gestures` accepts a mask of gesture kinds and returns the supported
subset for the window. Its callback receives the client-space position,
movement, phase, and device-specific values. A touch pinch claims the two
contacts and cancels the first contact's retained press. Scale uses
thousandths of the start distance. Native trackpad updates report the
compositor's scale and rotation in thousandths. Pen samples report contact
IDs, pressure from 0 to 1024, and eraser and barrel flags. An input loss or
window close cancels the current gesture.

Use `TZ_GESTURE_SCROLL` for horizontal and vertical wheel deltas and
`TZ_GESTURE_WHEEL_ZOOM` for the Ctrl-wheel delivery used by some desktop
trackpads. Native trackpad pinch is available when Wayland advertises
the pointer gestures protocol or XInput 2.4 exposes pinch. Windows pen
events use the system's Pointer Input Messages. Applications can also pass
`GuiEvent` values to `gesture_feed` in their own event router.

The verification suite includes OS-injected Windows touch, X11 and Wayland
IME tests, and a live Weston protocol fixture that checks two-axis scrolling,
pinch updates, normal finish, and cancellation. [Gesture fixture](../TEZZ/tests/gui/wayland-gestures/run.sh) ·
[Locale contract](../TEZZ/tests/gui/localized_data.tn)

## Text, input, and accessibility

`tzgui.app` publishes the accessibility snapshot automatically on the
owning GUI thread after layout and the prepare callback. Widget mutations,
focus changes, and new paint damage refresh the snapshot. Native editors and
collections keep their platform text and selection interfaces. Use
`TZ_GUI_CAP_ACCESSIBILITY` to discover the bridge and inspect
`TzAppWindow.accessibility_status` for the last publication result.

| Need | API and behavior |
| --- | --- |
| Name and role | Set a visible label or use `widget_set_accessible_name`, then call `tzgui.accessibility.widget_set_semantics` to add an explicit role, state, or a description. Ordinary panels, labels, and buttons have defaults. |
| Inputs | `tzgui.controls.text_input_label` names an actual native field. The retained position anchor is omitted from the snapshot so the field appears once. |
| Actions | Retained buttons, toggles, checks, radio controls, tabs, and sliders expose actions. Integer ranges include current value, minimum, maximum, and step. Windows provides these through MSAA and the UI Automation bridge. Linux provides them through AT-SPI and ATK Value. |
| Virtual collections | Lists, trees, and tables publish their currently visible rows with stable IDs within a model snapshot, selected state, and expansion actions. Tables expose the other displayed cells in each row description. Filtering and scrolling update the exposed viewport. |
| Live announcements | Assign a status role to a label and call `widget_announce` after updating its text. Windows sends a UI Automation notification when available and a live-region event otherwise. Linux sends an AT-SPI announcement when supported and uses a visible-data change on older bridges. |
| Custom components | Use `access_child_provider`, `access_reserve`, and `access_publish_node` for bounded child semantics. A child can receive its routed action only while its owner remains mounted and in the active focus scope. |

A snapshot supports up to 1,024 retained nodes across the window. Virtualized
controls expose visible content within that bound. Names, descriptions, and
optional value text passed into retained setters must remain valid until
replaced. Apps with a custom event loop can still publish with
`tree_publish_accessibility` while the host window is selected and process
`TZ_EVENT_ACCESS` through the retained tree or their component routes.

Windows edit controls use the system ICU grapheme break service for arrow
movement and deletion at extended grapheme boundaries. The native edit first
determines the visual direction of caret movement. X11 and Wayland editors
use Pango's cursor stops and visual movement. The low-level selection APIs
still report UTF-16 offsets. Linux AT-SPI interfaces report Unicode character
offsets. Composition previews remain separate from committed editor text.
On Windows, native editors keep keystrokes during IME composition so that
window shortcuts cannot interrupt candidate selection. Shortcuts resume when
the composition ends. Plain-text editors preserve selected text during
composition and replace it in one undoable step when the user commits a
candidate. The Windows host test covers shortcut routing, and the Microsoft
Japanese IME check covers cancellation, replacement, and undo.
Password controls mask accessible text, suppress copy, cut, and undo, and
withhold surrounding text from the Wayland input method.

The Windows UI Automation and MSAA checks and the external Linux AT-SPI
clients exercise focus, roles, actions, selection, value changes, and form
validation. The tests cover combining marks, an emoji joined by a zero-width
joiner, clipboard round trips, and complex-script shaping. The Weston
protocol fixture verifies composition cancellation, UTF-8 replacement as one
undo step, and surrounding-text privacy. X11 also exercises XIM composition.
Wayland input methods depend on compositor support for `text-input-v3`. The
protocol fixture supplies a deterministic input method through Weston.
The Workspace form publishes both error and success notifications. AT-SPI
receives polite announcements on X11 and Wayland. Windows UI Automation
receives both messages and exposes the named native editor and its value
pattern. Live Narrator and Orca sessions spoke the Workspace name field label,
both validation messages, and items from the list and tree. Live Microsoft
Japanese IME on Intel Windows and Fcitx5/Mozc on X11 verified composition,
cancellation, selection replacement, and a single undo.
[ATK notification signal](https://gnome.pages.gitlab.gnome.org/at-spi2-core/atk/signal.Object.notification.html) · [Windows UI Automation events](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-eventsoverview)

Apps can use the built-in English TezzVoice through `import "tts"`.
`tts_set_rate(engine, 1.0)` sets the normal speaking rate. Values such as
`0.5` and `2.0` double or halve the duration and stay in effect when the
app changes the voice preset. `tts_speak_to_file` writes the same synthesized
PCM to a WAV file for playback or inspection. TezzVoice uses its own
pronunciation and synthesis rules. Narrator and Orca select their own voices.
Grouped numbers such as `1,024.50` are spoken as one decimal quantity in
TezzVoice.

```powershell
powershell -NoProfile -File TEZZ/tests/gui/semantics_windows.ps1 -Compiler <tezzc.exe> -SdkRoot <sdk> -Output build/gui-semantics
```

Pass `-NotificationProbe` with the compiled `TEZZ/tests/gui/uia_notification.c`
probe to verify Windows notification delivery and the native editor. Link the
probe with `ole32`, `oleaut32`, and `uuid`.

```sh
dbus-run-session -- python3 benchmarks/gui/semantics_atspi.py ./workspace
sh TEZZ/tests/gui/wayland-ime/run.sh /path/to/sdk/bin
sh TEZZ/tests/gui/xim_mozc.sh ./workspace
```

The AT-SPI check needs PyGObject and pyatspi in a graphical session with
the accessibility bus. The IME fixture needs Weston 14, libweston and
Wayland development files, the protocol XML, and a matching SDK runtime.

Run Workspace and Orca on the same accessibility bus to check spoken output.
In an isolated X11 session, Orca 50.3 with AT-SPI 2.60.4 uses the legacy
keyboard device to avoid XInput errors from the virtual display. Wait for
Orca to announce the Workspace window before running the probe. The
`script` command gives Orca a terminal so its debug log is written line by
line. Start Orca in one terminal and run the probe in another.

```sh
ATSPI_USE_LEGACY_DEVICE=1 script -q -f -c 'orca --debug --debug-file=/dev/tty' /tmp/tezz-orca.log
python3 benchmarks/gui/orca_workspace.py /tmp/tezz-orca.log
```

On Windows, use Workspace's Controls and Collections tabs to read the form,
both validation messages, and items in Folders and Bookmarks with Narrator.
For the IME check, enable Microsoft Japanese IME and switch to Hiragana.
Select existing text in the Workspace name field, type a phrase such as
`kyou`, and use Space to convert it. Cancel the composition and check that
the original text is still there. Repeat the conversion, commit it with
Enter, and press Ctrl+Z once to restore the original text.
[Microsoft Japanese IME](https://support.microsoft.com/en-gb/windows/hardware/input-devices/microsoft-japanese-ime) · [Narrator commands](https://support.microsoft.com/en-us/accessibility/windows/narrator/appendix-b-narrator-keyboard-commands-and-touch-gestures)

## Fonts, icons, and presentation

On Windows, `gui_text_style` and `gui_text_measure` share the GDI font and
size selection path. Both require an open window. Pass a UTF-8 string, a size
in pixels, and a weight from 100 to 900. The default face is Segoe UI.
Specify another installed face through `TzWidgetStyle.font_family`. The basic
`gui_text` and `gui_text_ex` calls still use the built-in ASCII bitmap font.
Retained widgets center styled text and system icons using their visible
glyph bounds. Dirty redraws use the same bounds to clear and repaint text.

Retained widget icons use Segoe Fluent Icons on supported Windows systems.
Fallbacks include Segoe MDL2 Assets and framebuffer line drawing.
Attach an icon with `widget_set_icon` or add a widget with `widget_add_icon`.
For custom artwork, see [SVG support](SVG_UI.md).

On the Windows host, `tree_present_dirty` presents the union of damaged
widget regions. `fb_present_rect` clips the rectangle, maps it to the current
client area, and redraws through Win32 paint handling. The renderer uses
CPU drawing and GDI. Applications can opt into frame pacing.

### Windows clipboard

With a window open, call `gui_win.fb_clipboard_set_text(text)` on the GUI
thread to copy NUL-terminated UTF-8 text to the Windows clipboard. Use
CRLF line endings for Windows multiline text. The call returns `0` on success.

Call `gui_win.fb_clipboard_get_text(buffer, capacity)` to paste into a
caller-owned buffer. The result is the number of UTF-8 bytes written before
the terminating NUL. Pass `(0 as *char, 0)` to query the current byte count,
then allocate one extra byte for the terminator. The clipboard can change
between calls, so handle a short buffer on the read. [Microsoft Win32 clipboard documentation](https://learn.microsoft.com/en-us/windows/win32/dataxchg/using-the-clipboard)

| Result | Meaning |
| --- | --- |
| `-1` | Invalid argument, window closed, clipboard busy, or OS error |
| `-2` | Read buffer too small. The buffer receives an empty string. |
| `-3` | Clipboard backend unavailable |
| `-4` | Clipboard contains no text |

### Native text fields on Windows, X11, and Wayland

With a regular host window open, call
`gui_win.fb_edit_add(x, y, width, height, flags, text_limit)` from its GUI
thread. It returns a positive control ID. Use flags `0` for a single-line
field, `TZ_EDIT_MULTILINE` for a word-wrapped field with a vertical
scrollbar, `TZ_EDIT_READONLY` to allow selection without edits, and
`TZ_EDIT_PASSWORD` to mask a single-line field. Flags can be combined
except for multiline and password. Masking limits on-screen exposure. The
owning application can still read the password as text.

Both backends use child windows above the framebuffer and handle the caret,
selection, clipboard shortcuts, and IME input. The font tracks the window DPI.
Linux builds with Pango and Cairo’s Xlib backend support word wrapping,
bidirectional caret movement and grapheme deletion. Position the controls with
`fb_edit_bounds(id, x, y, width, height)` in framebuffer coordinates. When
the app stretches its framebuffer, the fields follow that scaling.
Recompute layout after synchronizing the framebuffer size. Use
`fb_edit_state(id, visible, enabled, readonly)` for state changes,
`fb_edit_focus(id)` to focus a field, and `fb_edit_focus(0)` to return
focus to the canvas. `fb_edit_remove(id)` destroys a field. Closing
the parent destroys all its fields and invalidates their IDs.
[Microsoft Win32 edit controls](https://learn.microsoft.com/en-us/windows/win32/controls/about-edit-controls)

Pass UTF-8 to `fb_edit_set_text`. Multiline setters normalize line
endings to CRLF. The limit counts UTF-16 units, so supplementary
characters use two units. `fb_edit_get_text(id, buffer, capacity)`
returns the number of UTF-8 bytes excluding its NUL terminator. Pass a
null buffer with zero capacity to query the size, then allocate one
extra byte for the terminator. The functions return `-1` on invalid
arguments, closed controls, or host errors, `-2` for a text or buffer
limit, and `-3` on hosts without native edit support. Other operations
return `0` on success, apart from `fb_edit_add` returning an ID.

X11 text fields accept up to 1,048,576 UTF-16 units per field. The plain-text
selection API uses UTF-16 offsets, counts CRLF as two units, and rejects
positions inside a surrogate pair or line ending. X11 supports undo and redo
through `fb_edit_history` and keyboard shortcuts in ordinary editable fields.
Password fields suppress copy, cut, and undo history. [Pango bidirectional cursor movement](https://docs.gtk.org/Pango/method.Layout.move_cursor_visually.html)

Drain `TZ_EVENT_EDIT` through the usual GUI event loop. The event's
`data` holds the control ID. The `key` identifies `TZ_EDIT_CHANGED`,
`TZ_EDIT_FOCUSED`, `TZ_EDIT_BLURRED`, `TZ_EDIT_LIMIT`,
`TZ_EDIT_SUBMIT` (Enter in a single-line field), or
`TZ_EDIT_TAB` (Tab or Shift+Tab). Handle Tab by moving focus to the
appropriate field or canvas widget. Consecutive change notifications
may coalesce. Read the current text when handling a change. Explicit
`fb_edit_set_text` calls leave change notifications to the caller.

The [native form example](../TEZZ/examples/dx/native_form.tn) demonstrates
Unicode text, single-line and multiline fields, resizing, tab order,
and submit handling.

```powershell
tezzc buildexe TEZZ/examples/dx/native_form.tn native_form.exe --windows-gui --verify
.\native_form.exe
```

### Rich text on Windows and Linux X11

Create a multiline rich text field with
`TZ_EDIT_MULTILINE | TZ_EDIT_RICH`. Use the existing text setter and getter
for plain UTF-8. On X11, build TEZZC with Pango and Cairo’s Xlib backend.
Both backends support styled selections, format-on-type, and undo and redo.

- `fb_edit_select(id, start, end)` selects a half-open range in native
  UTF-16 units. Use `-1` for the end of the document. Rich Edit counts
  a paragraph break as one unit on both backends. `fb_edit_selection(id, range, 2)`
  writes the selection start and end to a caller-owned integer array.
- `fb_edit_format(id, effects, mask, color, points)` applies bold,
  italic, underline, or strike-through to the selection or typing format.
  The mask selects which effects to change. Use `-1` for an unchanged
  color and `0` for an unchanged point size.
  `fb_edit_format_get(id, fields, 4)` returns the effects, uniform-effect
  mask, RGB color (`-1` for mixed or automatic), and size (`0` for mixed).
- `fb_edit_history(id, action)` queries or executes undo and redo using
  the `TZ_RICH_*` history constants. It returns `1` for available or
  performed and `0` otherwise. Formatting and performed history
  operations emit a change event.
- `fb_edit_export_rtf(id, buffer, capacity)` writes RTF without embedded
  objects. Pass a null buffer and zero capacity to query the byte count.
  Allocate one extra byte for the NUL. An undersized buffer returns
  `-2` and receives an empty string.
- `fb_edit_import_rtf(id, bytes, length)` loads RTF text and formatting
  from up to 32 MiB of document data. It accepts RTF 1 with balanced groups.
  Binary data, pictures, embedded objects, and embedded file tables are
  outside this import format. The editor keeps the current text, selection,
  and undo history if import fails. A successful load starts a fresh undo
  history and keeps the field ID, bounds, focus, and enabled state.
  Return codes are `0` on success, `-1` for invalid RTF or a host error,
  `-2` for a document or text limit, and `-3` on unsupported hosts.

X11 imports Windows-1252 text and Unicode escapes, paragraph breaks, tabs,
and the character styles listed above. It uses the platform font instead
of importing font families. X11 supports up to 65,536 distinct formatting
runs and 256 nested RTF groups. The clipboard offers `text/rtf` alongside
plain text. AT-SPI exposes styles, size, and explicit foreground color as
text attributes. [Microsoft text formatting and RTF](https://learn.microsoft.com/en-us/windows/win32/controls/about-text-object-model)

The Rich Notes example combines formatting shortcuts, undo and redo, RTF
open and export, and guarded close. It uses an accessible toolbar on X11
and a system menu on Windows. [Rich Notes example](../TEZZ/examples/dx/native_rich_notes.tn)

### File drops on Windows

Call `fb_drop_enable(1)` on the GUI thread of a regular window to accept
files dropped from Explorer. The window and its hosted edit fields receive
the same `TZ_EVENT_DROP` notification. The `data` field reports batches
the host discarded because its drop queue was full.

On notification, call `fb_drop_read(buffer, capacity)` until it returns
`0`. Each successful read removes a path and returns its UTF-8 byte count,
excluding the NUL. Query the next path's length with a null buffer and zero
capacity. A short buffer returns `-2` and leaves the path available to
retry. The host delivers paths in drop order. Disable drops with
`fb_drop_enable(0)` to discard queued paths.
[Microsoft file-drop notifications](https://learn.microsoft.com/en-us/windows/win32/shell/wm-dropfiles)

### Native menus and document dialogs on Windows

Create a menu with `gui_win.fb_menu_group(0, "&File")`. The positive
result is a group ID. Pass it as the parent of another group to create a
submenu. Add commands with `fb_menu_item(group, command, label)` using
unique IDs from 1 to 61439. Pass command zero and a null label for a
separator. Ampersands select menu access keys. A tab in a label displays
shortcut text. Register the shortcut itself with
`fb_menu_shortcut(command, virtual_key, modifiers)`. Modifiers use
Shift (1), Ctrl (2), and Alt (4). Pass zero for both key and modifiers
to remove the shortcut.

Use `fb_menu_state(command, enabled, checked)` to update commands as the
app state changes. `fb_menu_clear()` removes the whole bar and its
shortcuts. Closing the window also releases them. A menu can change the
client area, so sync the framebuffer size before placing document
controls. Menu commands arrive as `TZ_EVENT_MENU` with the command ID
in `key` and `data=1` when invoked by a registered shortcut.
[Microsoft Win32 keyboard accelerators](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-translateacceleratorw)

`fb_dialog_path(mode, title, label, pattern, extension, buffer, capacity)`
opens an owned Windows dialog for `TZ_PATH_OPEN`, `TZ_PATH_SAVE`, or
`TZ_PATH_FOLDER`. Titles and filter strings are UTF-8. Use a null filter
label and pattern for folder selection. For file dialogs, the optional
pattern can list multiple extensions, such as `"*.txt;*.md"`. The save
dialog can append a default extension such as `"txt"`, and Windows
prompts before selecting an existing file for overwrite.

The file-dialog result is the length of the selected UTF-8 path in bytes,
excluding its trailing NUL. A result of `0` means the user cancelled.
Use a caller-owned buffer with space for the longest path your app
accepts. A short buffer returns `-2` and an empty string. The dialog
selects a path. Use `io` to read or write the file. The hosted file-open,
size, read, and write operations accept UTF-8 filenames on Windows.
[Microsoft Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog)

`fb_dialog_message(title, text, kind)` displays an information, error,
OK/Cancel, or Yes/No dialog. It returns `1` for OK or Yes and `0` for
No or Cancel. Decision dialogs default to the non-destructive answer.
The menu and dialog APIs use `-1` for invalid arguments or host
errors and `-3` on hosts without those features.
[Microsoft Win32 message boxes](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-messageboxw)

Call `fb_close_guard(1)` on a regular window to receive
`TZ_WINDOW_CLOSE_REQUEST` in place of automatic close. Process queued
edits before answering, then call `fb_close_reply(1)` to close or
`fb_close_reply(0)` to keep the window open. Direct `fb_close()` is
available once your app has already confirmed the operation.

The [native editor](../TEZZ/examples/dx/native_editor.tn) uses these APIs
to open and save UTF-8 text and protect unsaved changes. It writes to a
temporary file beside the destination and replaces the destination after
the write succeeds.

```powershell
$env:TEZZ_SDK_ROOT = (Get-Location).Path
.\TEZZC\tezzc.exe buildexe TEZZ/examples/dx/native_editor.tn native_editor.exe --windows-gui --verify
.\native_editor.exe
```

The retained tree also owns common input state: hover, primary-button capture,
focus order, keyboard activation, and inherited disabled/hidden state. Buttons
are focusable and hit-testable by default. `tree_process_event` routes one
`GuiEvent` and returns the activated widget ID on pointer release or Enter/
Space. Tab advances focus; Shift+Tab moves backward; arrow keys also move
through the focus order. `widget_set_focus_order` sets stable tab ordering,
while `widget_set_focusable` and `widget_set_enabled` control participation.
Hiding, disabling, or removing a subtree clears focus and pointer capture that
would otherwise point into it.

### Windows input events

Call `gui_pump_input()` and then drain `gui_event_next()` on the window's
owning thread. `GuiEvent.kind` and the window event codes are defined in the
`event` module. The common pointer coordinates are framebuffer pixels.
Coordinates outside the framebuffer indicate that the pointer left it.

| Event | Fields |
| --- | --- |
| `TZ_EVENT_KEY`, `TZ_EVENT_KEY_UP` | `key` is the Windows virtual-key code. `mods` holds Shift (1), Ctrl (2), Alt (4), and Windows key (8). `data` is 1 for a repeated key-down. |
| `TZ_EVENT_EDIT` | `key` is a `TZ_EDIT_*` notification, `data` is the field ID, and `mods` reports key modifiers for Tab and submit. |
| `TZ_EVENT_MENU` | `key` is the command ID. `data` is 1 for an accelerator and 0 for a menu selection. |
| `TZ_EVENT_DROP` | Drain the file paths with `fb_drop_read`. `data` is the number of dropped batches that exceeded the queue capacity. |
| `TZ_EVENT_TEXT` | `key` is a Unicode scalar value. Text entry uses these events, including numpad digits produced by the active keyboard layout. |
| `TZ_EVENT_POINTER`, `TZ_EVENT_BUTTON` | `buttons` is a bitmask for left (1), right (2), middle (4), and the two side buttons (8, 16). |
| `TZ_EVENT_SCROLL` | Horizontal delta is in `mods` and vertical delta is in `data`, in signed Windows wheel units. |
| `TZ_EVENT_TOUCH` | `key` is the contact ID. `buttons` holds down (1), move (2), or up (3). Windows reports no pressure through this event path. |
| `TZ_EVENT_IME` | `key` is 1 while composing and 0 at the end. `mods` and `data` hold the cursor offset and composition length in UTF-16 units. Committed characters arrive as text events. |
| `TZ_WINDOW_RESIZED` | For `TZ_EVENT_WINDOW`, `x` and `y` are the new client pixel dimensions. `data` is 1 when minimized. |
| `TZ_WINDOW_DPI_CHANGED` | For `TZ_EVENT_WINDOW`, `x` and `y` are the new horizontal and vertical DPI. Read the current DPI through `gui_win.fb_dpi()` and choose widget and font sizes for that display. |
| `TZ_WINDOW_INPUT_CANCEL`, `TZ_WINDOW_CLOSED` | For `TZ_EVENT_WINDOW`, cancel clears hover and pressed state without activating a widget. A cancel with `data=1` reports discarded events after input queue overflow. Close remains available after the window is destroyed. |
| `TZ_WINDOW_CLOSE_REQUEST` | For `TZ_EVENT_WINDOW` with the close guard enabled, acknowledge the request with `fb_close_reply`. |

Windows supplies a suggested window position and size on per-monitor DPI
changes. The backend applies that rectangle. Use `fb_sync_resize` after
processing the queued input and refresh layout for the new framebuffer.
Native collection captions keep their DPI-scaled height during the
transition. The managed `tzgui.app` loop runs layout and repaints on a
DPI change even when the framebuffer dimensions stay the same.

The [Windows touch check](../TEZZ/tests/gui/native_touch_windows.ps1)
injects a contact through Windows on an interactive desktop. It verifies
down, move, and up with a stable contact ID, one widget activation, and
suppression of the corresponding mouse button events.

The [Xwayland touch check](../TEZZ/tests/gui/xwayland_touch_session.sh)
uses Weston 14 to send two contacts through XInput. It also checks native
editor focus, cancellation on focus loss, the overlay grip during a DPI
change, and file drops to an independent XDND target. Set
`TN_X11_DRAG_LANGUAGE=1` to verify
the native and bytecode API with the same touch fixture. Pass the
directory containing `libtnrt-native.so` and run with permission to create
mount and network namespaces. The fixture uses an isolated X server.

```tn
import "gui"
import "tzgui"

event:GuiEvent
if gui.gui_event_next(&event) != 0:
  activated_id:int = tzgui.tree_process_event(&tree, &event)
  if activated_id > 0:
    // Dispatch the application's action for this widget.
```

```tn
import "gui"
import "tzgui"

tree:TzWidgetTree
tzgui.tree_init(&tree, 800, 600)

root:TzWidgetSpec
root.parent = 0
root.kind = tzgui.TZ_WIDGET_PANEL
root.x = 24
root.y = 24
root.w = 360
root.h = 80
root.z = 0
root.visible = 1
root.bg = 0x172033
root.fg = 0xF8FAFC
root.text = 0 as str
root_id:int = tzgui.widget_add(&tree, &root)

layout:TzWidgetLayout
tzgui.widget_layout_init(&layout, tzgui.TZ_LAYOUT_ROW)
layout.gap = 12
layout.align = tzgui.TZ_ALIGN_CENTER
layout.pad_left = 16
layout.pad_right = 16
tzgui.widget_set_layout(&tree, root_id, &layout)

button:TzWidgetSpec
button.parent = root_id
button.kind = tzgui.TZ_WIDGET_BUTTON
button.x = 0
button.y = 0
button.w = 128
button.h = 40
button.z = 0
button.visible = 1
button.bg = 0x3546A8
button.fg = 0xFFFFFF
button.text = 0 as str
button_id:int = tzgui.widget_add_text(&tree, &button, "Continue")

style:TzWidgetStyle
tzgui.widget_style_init(&style, 0x3546A8, 0xFFFFFF)
style.gradient_axis = tzgui.TZ_GRADIENT_VERTICAL
style.gradient_color = 0x5268E8
style.shadow_size = 4
tzgui.widget_set_style(&tree, button_id, &style)
tzgui.tree_layout(&tree)
```

Root widget bounds use framebuffer coordinates. A child of an absolute parent
uses `x` and `y` as offsets from that parent. Row and column containers compute
child positions from requested sizes and flex properties. A parent ID must
refer to a widget already in the tree. Layout setters update the layout and
damage state. Call `tree_layout` after building or changing a widget hierarchy;
the `tzcss.css_apply_*` helpers perform that layout pass for you.
`tree_render_dirty` paints pending regions;
`tree_present_dirty` also presents the surface.

### Scrollable viewports

For a form or settings page, let the layout engine calculate the scroll range.
Give each section `flex-shrink: 0` to preserve its height in a short window.

```css
@design;
.page {
    display: flex;
    flex-direction: column;
    width: fill;
    height: fill;
    overflow: auto;
    padding: var(--inset);
    gap: var(--space);
}
.page .section { width: fill; height: auto; flex-shrink: 0; }
```

`overflow: auto` measures visible direct children of absolute, Flex, Grid
and custom layouts. It includes trailing margins and panel padding.
If a scrollbar takes up space, the panel lays out its children again with
the narrower or shorter viewport. Both gutters disappear when the content
fits. RTL Flex and Grid layouts can scroll to the leftmost controls.

After layout, `tzgui.widget_scroll_range(&tree, panel_id, &max_x, &max_y)`
returns the maximum offsets in pixels. Zero means the content fits on that
axis. The managed app loop remeasures labels with intrinsic sizes after
text changes. In a standalone tree, call `tree_layout` before querying
the new geometry. See [Desktop Starter](../TEZZ/examples/dx/desktop_starter.tn)
and [Notification Settings](../TEZZ/examples/dx/native_theme.tn).

#### Custom layouts and virtual collections

Use `tzgui.component.component_on_arrange(tree, id, arrange)` on a keyed
panel with `overflow: auto`. The callback receives the tree, parent slot,
padded area, visible child slots, count and component state. Place each
child in unscrolled tree coordinates using `component_place`. The engine
may call the callback up to three times as scrollbars take space. Keep
the callback deterministic and leave the tree structure unchanged.
Only the final positions are committed. A negative return cancels this
panel's placements.

```tn
fn arrange(tree:*TzWidgetTree, parent:int, area:*TzRect, children:*int, count:int, context:*char) -> int:
    unsafe:
        i:int = 0
        while i < count:
            if tzgui.component.component_place(tree, children[i], area[0].x, area[0].y + 40 * i, area[0].w, 36) < 0: ret -1
            i += 1
    ret 0
```

For a panel that paints its own fixed-size items, call
`tzgui.widget_set_virtual_grid(tree, id, count, columns, width, height)`.
Supply the number of items and cell strides in pixels including spacing.
Use zero columns for automatic wrapping, or one column and zero width
for a full-width list. Update the count when the model changes. Zero items
clears the virtual content. The limit is one million items. The engine
reserves space even when no child widgets are mounted.

After layout, `tzgui.widget_virtual_window(tree, id, &first, &end, &columns)`
returns a zero-based, half-open item range covering all intersecting rows,
including partial rows. Use `widget_scroll_get` to translate custom drawing.
The [collection test](../TEZZ/tests/gui/collection_viewport.tn) covers
wrapping, scrolling to the last item, shrinking and clearing.

For a list of different row heights, give the panel `overflow: auto` and
pass the heights in pixels. The panel copies the measurements and owns
the index until you replace it or remove the panel.

```tn
fn show_last(tree:*TzWidgetTree, panel:int) -> int:
    unsafe:
        heights:[int;4] = [32, 80, 48, 64]
        if tzgui.widget_set_virtual_rows(tree, panel, &heights[0], 4) < 0: ret -1
        if tzgui.tree_layout(tree) < 0: ret -1
        ret tzgui.widget_virtual_reveal(tree, panel, 3)
```

`widget_set_virtual_row_height(tree, id, row, height)` updates one row.
Changing a row entirely above the visible area keeps the leading row in
place. Construction takes linear time. Each update and visible range
query takes logarithmic time. The index stores one integer per row plus
one sentinel. Fixed-size grids skip this allocation. Rows must have a
positive height and the sum must fit within 1,073,741,824 pixels.

After layout, `widget_virtual_item_bounds(tree, id, index, &box)` returns
the item's rectangle in panel coordinates including padding. Subtract
the scroll offsets for drawing. `widget_virtual_reveal(tree, id, index)`
scrolls the panel to show the requested item. Both work for fixed grids
and variable lists. See [variable row tests](../TEZZ/tests/gui/virtual_rows.tn)
for updates and right-to-left placement.

Mounted `TzDataView` lists, trees and tables already know their model size.
Use `widget_scroll_range`, `widget_scroll_get` and `widget_scroll_to` directly
on `view.widget`. The data view accounts for its header and tracks. Vertical
pixel offsets round down to whole rows. The existing `data_view_scroll`
continues to take a row index. Range queries do not load any rows.
Call `data_view_invalidate` after changing a data index to refresh the display.

For explicitly sized content, omit `overflow: auto`. The most recent
manual extent is restored when a stylesheet turns automatic sizing off.
Call `tzgui.widget_set_viewport(&tree, panel_id, content_width, content_height)`
to clip the panel's descendants to its bounds. Content dimensions and scroll
offsets are framebuffer pixels. A zero dimension disables scrolling on that
axis. Two zero dimensions disable the viewport. Place children in content
coordinates through the normal absolute or flex layout.

Call `widget_scroll_to` to set an offset and `widget_scroll_get` to read it.
The offset is clamped to the space between the viewport size and the content
size. Window wheel events move the viewport under the pointer. When an inner
viewport cannot move in the requested direction, the event tries its parent.
Touch dragging pans the viewport and cancels the initial button press when
the gesture crosses its movement threshold. A tap still activates a button.
Painting, pointer hit testing and keyboard focus all respect ancestor clips.
Update the content dimensions if the application scales them on window resize.

Tab and Shift+Tab scroll nested viewports to reveal the next enabled
control, allowing room for the focus outline and panel padding. To restore
keyboard focus after a layout change, use
`tzgui.tree_focus_reveal(&tree, widget_id)`. It checks that the control
is reachable before scrolling. Use `tree_focus_set` when the control must
already be visible and scrolling would be disruptive.

Call `widget_set_scrollbars(&tree, panel_id, 12)` to enable scrollbars with a
12-pixel gutter on each overflowing axis. Pass zero to hide the bars. The
viewport reserves gutter space before clipping its content and computing its
scroll range. Drag either thumb with the mouse or touch, or click the track
to move one page. Canceling a pointer gesture releases the scrollbar.

Page Up, Page Down, Home, and End scroll the viewport containing keyboard
focus. Hold Shift to scroll horizontally. Make the viewport itself a tab
stop with `widget_set_focusable(&tree, panel_id, 1)` to scroll even when
there are no visible focusable descendants.

### Retained text fields

Use `tzgui.retained_input` for a renderer-owned single-line field on a
caller-provided framebuffer. Selection offsets are UTF-8 byte indices and
must land on Unicode 17 extended grapheme boundaries. Keyboard movement,
selection and deletion keep combining sequences and joined emoji together.
The committed value and undo history stay intact while preedit is active.

With a shaped font provider, Left, Right, Home, and End follow visual
positions. Selection uses the full layout for each grapheme and can draw
separate highlights on a mixed-direction line. The editor preserves which
edge of a directional boundary was clicked or reached from the keyboard.
Pass an optional `edges` callback in `GuiSurfaceFont` to supply the same
geometry on a compositor-owned surface. The callback fills two `i32` pixel
positions for each caller-provided UTF-8 offset and returns the line advance.
Bitmap surfaces use grapheme editing with prefix measurement by default.

A compositor obtains a focus token from `retained_input_host_target`, then
passes it to `retained_input_host_preedit`, `retained_input_host_commit`, or
`retained_input_host_cancel`. The token expires when the field loses
focus. Preedit anchor and caret offsets are relative to its UTF-8 text.
Commit replaces the original selection in a single undo step.
`retained_input_caret_rect` returns the caret in framebuffer pixels for
positioning the platform's candidate window. The optional
`tzgui.retained_input_native` module connects the editor to Win32 IMM,
X11 preedit callbacks, and Wayland text input where the provider is
available. Set `TzRetainedInputOptions.ime` to
`retained_input_native_ime_source()` for each editable field and call
`retained_input_native_ime_enable(&window, true)` on the managed window.
Bound Win32 fields accept whole commits as one edit. Native EDIT children
continue to use their platform input method.
[Unicode grapheme boundary rules](https://www.unicode.org/reports/tr29/tr29-47.html)

Win32 binds the active field's focus token and caret to the native window.
The candidate UI follows the caret. Preedit, commit, and cancel arrive
in queue order. When polling Win32 directly, keys
`TZ_IME_OWNED_PREEDIT`, `TZ_IME_OWNED_COMMIT`, and `TZ_IME_OWNED_CANCEL`
carry the focus token in `data`. For a preedit, `x` and `y` give the
highlighted range and `mods` gives the caret. These are UTF-8 byte offsets.
`buttons` gives the payload byte count. Read `fb_ime_preedit_text` before
the next native poll. The managed adapter handles the binding and read
lifetime. [Win32 IME composition messages](https://learn.microsoft.com/en-us/windows/win32/intl/wm-ime-composition)

The [retained Unicode example](../TEZZ/examples/dx/retained_unicode_input.tn)
demonstrates native composition, selection, clipboard, and undo in a
resizable window.

Import `tzgui_edit` to use platform text fields in a retained tree.
Initialize a zeroed `TzEditView` with `view_init(&view, &tree, &window)`.
`field_add(&view, &spec, flags, text_limit, initial_text)` returns a retained
widget ID and creates its native edit control. The field uses the spec's
parent, bounds, and visibility. The flags and UTF-16 text limit are the same
as for `gui_win.fb_edit_add`. A null initial value opens an empty field.

- Pass window events to `view_process_event` in place of
  `tzgui.tree_process_event`. Tab and Shift+Tab move between retained widgets
  and text fields. For bound `TZ_EVENT_EDIT` events, `data` becomes the
  retained widget ID. Use `view_focus` when moving focus from code.
- Call `view_sync` after layout, scrolling, and visibility or enabled-state
  changes, before presenting the tree. It clips native fields to ancestor
  viewports, keeps their text when hidden, and removes their controls when
  their retained widgets are removed.
- Use `field_control` to select the owning window and get the native control
  ID for the existing text, formatting, and selection APIs. The view owns the
  control's bounds, visibility, and lifetime. Native fields are drawn above the
  framebuffer, so give them dedicated regions in the layout.
- Call `view_deinit` before releasing the tree. Keep the tree, view, and
  window on the same GUI thread, and create one view per tree.

The [retained notes example](../TEZZ/examples/dx/retained_notes.tn) uses a title
field and a rich text field inside a scrollable panel. Run it from a checkout
with `tezzc run TEZZ/examples/dx/retained_notes.tn --bc`. Build a native
Windows executable with `tezzc buildexe` and `--windows-gui`.

### Windows accessibility for retained widgets

Call `tzgui.tree_publish_accessibility(&tree)` after layout, viewport, text, or
focus changes with the tree's host window selected. The Windows accessibility
tree exposes labels, buttons, and named panels, including clipped bounds,
disabled state, and keyboard focus. Each retained node appears under its
nearest named panel. Unnamed layout panels carry their children through to
the next named ancestor or the window. Hidden subtrees are omitted. Native
child controls appear under the window through their Windows providers.

Displayed text supplies the widget's name by default. Pass a UTF-8 name to
`widget_set_accessible_name` for an icon-only control or a different spoken
label. Keep the string alive while the tree uses it. The backend copies names
when it publishes the snapshot and supports up to 1,024 UTF-16 units per name.
Pass null to restore the default.

Pass `TZ_EVENT_ACCESS` through `tree_process_event` or
`tzgui_edit.view_process_event`. `TZ_ACCESS_FOCUS` moves retained focus.
`TZ_ACCESS_PRESS` returns the button's widget ID through the same path as a
click. The provider declines actions on disabled or offscreen widgets.

The [notification settings example](../TEZZ/examples/dx/accessibility_demo.tn)
demonstrates the Windows UI Automation and Microsoft Active Accessibility
bridge. It publishes a named panel inside another named panel and supports
focus and invocation on the nested button. The provider keeps the last
published tree if a snapshot fails validation.
[Microsoft UI Automation and Active Accessibility](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-msaa)

### Lists and trees on Windows, X11, and Wayland

Use `tzgui_native.collection_create(kind, &bounds, name)` while the owning
window is selected. `TZ_COLLECTION_LIST` and `TZ_COLLECTION_TREE` provide
single selection. `TZ_COLLECTION_LIST_MULTI` enables Ctrl and Shift
selection. `TZ_COLLECTION_TREE_CHECK` adds independent checkboxes to tree
items and keeps a single keyboard selection. `TZ_COLLECTION_TREE_MULTI`
enables tree row multi-selection. `TZ_COLLECTION_TREE_MULTI_CHECK` enables
both row multi-selection and independent checkboxes. The name appears above
the control and serves as its accessible label. Bounds include
the caption and use framebuffer coordinates.
`tzgui_native.collection_place` updates bounds after layout or resize.
All three backends support keyboard navigation, tree expansion, row selection,
and independent checkboxes. The Linux backends share Pango text layout and
Cairo drawing, with Unicode labels, DPI-aware font sizing, a draggable
scrollbar, and AT-SPI roles, selection, and actions. On Wayland, the controls
are drawn over the app's framebuffer at presentation time. Windows UI
Automation can add and remove list
selections and toggle tree checkboxes. The Windows list provider can return a false
`CanSelectMultiple` value even when item-level selection actions work.
For multi-select trees, TezzNative exposes the full set through the UI
Automation Selection pattern. Assistive clients can select a single row,
add or remove individual rows, and track selection and keyboard focus
independently. The provider also exposes branch expansion, checkboxes,
and offscreen descendants. The legacy MSAA tree provider reports the
native caret.
[Windows UI Automation Selection pattern](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-implementingselection)
[Windows list boxes](https://learn.microsoft.com/en-us/windows/win32/winauto/list-box) ·
[Windows tree views](https://learn.microsoft.com/en-us/windows/win32/winauto/tree-view-control)

| Operation in `gui_win` | Behavior |
| --- | --- |
| `fb_collection_add(control, parent, text)` | Appends a UTF-8 label and returns a positive item ID. Use parent `0` for list rows and top-level tree nodes. |
| `fb_collection_remove(control, item)` | Removes a row or an entire tree branch. Pass item `0` to clear the control. |
| `fb_collection_select(control, item)` | Replaces the selection with the given item. Pass `0` to clear selection. |
| `fb_collection_selected(control)` | Returns the first selected item ID or `0` for an empty selection. |
| `fb_collection_selection(control, items, capacity)` | Copies selected IDs up to capacity and returns the total count. Lists use display order and trees use insertion order. |
| `fb_collection_set_selected(control, item, selected)` | Adds or removes one item in a multi-select list or tree without moving keyboard focus. |
| `fb_collection_checked(control, items, capacity)` | Copies checked tree item IDs in insertion order up to capacity and returns the total checked count. |
| `fb_collection_set_checked(control, item, checked)` | Checks or unchecks one tree item independently of the other items and the keyboard selection. |
| `fb_collection_expand(control, item, expanded)` | Expands or collapses a tree branch. |
| `fb_collection_focus(control)` | Moves keyboard focus to a visible, enabled control. |
| `fb_collection_state(control, visible, enabled)` | Sets the visibility and enabled state of the control and its label. |
| `fb_collection_close(control)` | Destroys the control early. Closing the host window frees its controls automatically. |

Use each control ID with its owning window. Item IDs are local to the
control and survive changes to row positions. Mutating operations return
`0` on success, and invalid operations return `-1`. Unsupported hosts
return `-3`. Each control supports up to 65,536 items, with up to 1,024
UTF-16 code units per caption or item name.
Use a null buffer with capacity zero to query a count without copying IDs.
Collapsed tree branches retain their checkboxes. Removing a branch removes
its checked descendants from the checked set.
Ctrl+click toggles a tree row. Shift+click or Shift+arrow selects a range of
expanded rows from the selection anchor. Ctrl+arrow moves the caret within
the tree, and Ctrl+Space toggles the row under the caret. In the combined
mode, Space on its own toggles the checkbox. Collapsing a branch preserves
selected descendants. Removing a branch removes those descendants from the
selection.

Listen for `TZ_EVENT_COLLECTION` in the window event loop. Its `data` field
holds the control ID, `x` holds the item ID, and `key` identifies selection,
activation, expansion, collapse, or Tab. The `mods` field identifies
Shift+Tab. Use the Tab event to route focus among the controls in your layout.
For `TZ_COLLECTION_SELECTION_CHANGED`, `x` is the first selected ID or zero
and `y` is the selection count. A count of `-1` indicates that the runtime
could not capture the event snapshot. Query the selection to read the current
state. For `TZ_COLLECTION_CHECK_CHANGED`, a positive `x` identifies the
changed item and `y` is its new check state. If a deletion changes the checked
set, `x` is zero and `y` is the remaining checked count.
The notification settings example shows native list and tree events alongside
retained button activation. [Notification settings example](../TEZZ/examples/dx/accessibility_demo.tn)

#### Style native collections

Start with `tzgui_native.collection_style_default()`, change the fields you
need, and pass the style to `collection_set_style(control, &style, family)`.
The palette covers row backgrounds, text, selected rows, disabled text,
captions, and tree connector lines. Colors use `0xRRGGBB`. Use `-1` for a
system color. Windows high contrast takes priority over the custom palette.

Font size, row height, caption height, and list padding use 96-DPI units.
Font size, row height, and caption height accept zero for their defaults.
Zero list padding gives edge-to-edge text placement. Font weight accepts
1–1,000 or zero for the default. Pass a UTF-8 Windows font family name or
null for the platform default. X11 uses Pango to draw and fit text to each row.

```tn
style:TzCollectionStyle = tzgui_native.collection_style_default()
style.background = 0x1D2B38
style.text = 0xE7EFF7
style.selection_background = 0x21695E
style.selection_text = 0xF0FFF9
style.row_height = 24
style.list_padding = 8
tzgui_native.collection_set_style(channels, &style, "Segoe UI")
```

Pass a null style to restore the default colors, font, and sizing. Live style
changes preserve items, focus, selection, and expansion. The native controls
continue to provide keyboard input and accessibility while using the app's
palette. [Windows list box drawing](https://learn.microsoft.com/en-us/windows/win32/controls/about-list-boxes) · [Windows tree custom draw](https://learn.microsoft.com/en-us/windows/win32/controls/nm-customdraw-tree-view)

Headless Mutter 50.1 and KWin 6.6.7 join Weston and Sway in the Wayland
regression matrix. The virtual-output checks cover retained bidirectional
input and direct EGL presentation. KWin also verifies layer-shell overlays,
native text and collection controls, and fullscreen restore.
Run the fixtures with `dbus-run-session sh TEZZ/tests/gui/desktop-session.sh`
followed by `mutter` or `kwin` and the fixture command.
Open work includes full desktop integration across compositor families and the deferred
macOS backend.

Run the [retained widget example](../TEZZ/examples/dx/tzgui_core_demo.tn)
with `tezzc run TEZZ/examples/dx/tzgui_core_demo.tn --bc` from the repository
root, or compile it with `tezzc buildexe`. The
[calculator](../TEZZ/examples/dx/tzcalculator.tn) uses the same input and
painting path, with a layout sized for the monitor's DPI. Build and launch its
native executable from a checkout with the rebuilt compiler and runtime.

```powershell
$env:TEZZ_SDK_ROOT = (Get-Location).Path
.\TEZZC\tezzc.exe buildexe .\TEZZ\examples\dx\tzcalculator.tn .\calculator.exe --verify
.\calculator.exe
```

`gui_win.fb_init_dip` takes dimensions in 96-DPI units and fits the window
to the monitor's work area. `fb_init_ex` takes framebuffer pixels.

### Rendering and animation

`tzgui.widget_animate_bounds` schedules a bounds transition for a managed
window. The app loop advances elapsed time on a monotonic 60 Hz frame clock
and suspends its animation wakeups when no transitions remain. It uses the
widget's reduced-motion preference. Apps that operate a widget tree directly
can continue to call `tzgui.tree_animate_tick`.

Retained windows paint the damaged regions in stacking order and retain any
additional invalidation requested during painting for the next step.
Call `tzgui.app.app_set_gpu_drawing(&window, true)`
to opt in to retained GPU drawing, or pass `--gpu` to an interactive
component preview. Direct3D 11 on Windows and EGL on Linux execute the
ordered and clipped shape and text commands. The host font stack shapes
and rasterizes Unicode into cached textures for GPU composition. The default
Linux path draws and reads back the bounding rectangle of the changed
regions. Set `TEZZ_GUI_EGL_WINDOW=1` to request direct EGL presentation on
X11 together with retained GPU drawing, or `TEZZ_GUI_EGL_WAYLAND=1` for
compatible ordinary Wayland windows. `TZ_GUI_CAP_GPU_DIRECT` reports the
direct path. Wayland presents the retained content in an EGL subsurface and
uses the parent for the window chrome and input. Direct presentation keeps
a complete retained scene for expose and recovery. Explicit CPU
framebuffer reads synchronize pixels on demand. Wayland native editors,
collections, overlays, and unavailable EGL paths use shared-memory
presentation. X11 native child windows preserve their clipping.
Use `app_gpu_drawing` to check whether the last frame used hardware. The
renderer falls back to a software frame on device loss and retries hardware
as it becomes available. Linux acceleration uses the system EGL and GLES
libraries. The Qualcomm driver under ARM WSL uses software rendering
because its graphics driver can hang during shutdown.
[DXGI device recovery](https://learn.microsoft.com/en-us/windows/uwp/gaming/handling-device-lost-scenarios)

On Windows, set `TEZZ_GUI_DWRITE_GPU=1` before opening the window to use
DirectWrite measurement and layout for eligible single-line text. With
retained GPU drawing enabled, Direct2D rasterizes ordinary text, color
glyphs, and emoji into retained textures. The GPU compositor applies
opacity to premultiplied texture color and alpha together. Measurement,
GPU drawing, and software captures use the same layout. The renderer
caches text formats and reuses one Direct2D context and brush per
presenter. Device-loss recovery rasterizes the layout on the CPU.
[DirectWrite color fonts](https://learn.microsoft.com/en-us/windows/win32/DirectWrite/color-fonts)

On Linux, set `TEZZ_GUI_EGL_TEXT=1` before opening the window to rasterize
eligible outline text through EGL. Pango supplies the same shaped glyphs for
measurement and the outline path. EGL uses a four-sample mask, resolves it
into a premultiplied texture, and retains the texture for reuse. Bitmap and
color glyph runs, large outlines, and missing GPU capabilities use the normal
upload path. Software replay uses the platform font renderer.

Custom components can register `component_on_gpu_paint` when they draw using
`gui` primitives or call `gui_sync_pixels` before working directly with
the framebuffer. Ordinary paint callbacks use software. Native Win32
editors and collections can coexist with the retained GPU surface in an
ordinary window. Parent snapshots can replay the retained content while
the active GPU frame stays available. Changing paths preserves paint order
and calls each paint handler once per painted region. Win32 clips native
edit repainting to its visible region on initial presentation, during GDI
fallback, and after hardware recovery.

Set `window.measure_frames = 1` to read `window.frame_timing` after each
app step. Paint includes native text work. Presentation includes the CPU
upload and submit durations reported by the backend. These times measure
the application's work through submission. Wayland can queue a frame
until a buffer is available, and the compositor controls when it displays.
[Wayland surface frame callbacks](https://wayland.freedesktop.org/docs/html/apa.html#protocol-spec-wl_surface-request-frame)

From the repository root, use a matching SDK and runtime to reproduce the
Workspace scroll trace and compare Calculator and Network Meter:

```powershell
python benchmarks/gui/render_profile.py $env:TEZZ_SDK_ROOT build/scroll --width 1920 --height 1080 --frames 96 --runs 4 --present software --trace
python benchmarks/gui/desktop_baseline.py "$env:TEZZ_SDK_ROOT/bin/tezzc.exe" build/desktop --backend win32 --samples 3
```

The trace records actual framebuffer dimensions after DPI scaling, first and
subsequent launch times, peak process working set, and per-stage frame
statistics. Record other processes running during the measurement when
comparing p95 results.

### Network meter

The [network meter](../TEZZ/examples/dx/network_meter.tn) uses one TezzNative
application for Windows and Linux. The topmost overlay samples native interface
counters once per second for the adapter selected by the routing table. Drag
the overlay by its body. On Windows, right-click its notification-area icon
or the overlay itself and choose **Exit**. On Linux, right-click the overlay
to exit.

The overlay is 148 × 30 at 96 DPI. Its liquid-glass capsule keeps the center
clear and bends nearby screen detail at the rim. Highlights shift as the
overlay moves. Its tint follows Windows app light or dark mode. It uses an
opaque palette when Windows transparency is disabled and switches to
high-contrast colors when Windows high contrast is active.

The Windows MSI includes the prebuilt Network Meter and its matching
`tnrt.dll`. Open **TezzNative Network Meter** from Start or run
`network_meter.exe` from the SDK's `bin` directory.
The [standalone application](../application/README.md) also has Windows MSI
and Linux DEB packages for ARM64, x64, and x86.

Build with `--windows-gui` to launch the overlay without a console window.
Keep the generated executable and its accompanying `tnrt.dll` together.

```powershell
$env:TEZZ_SDK_ROOT = (Get-Location).Path
.\TEZZC\tezzc.exe buildexe .\TEZZ\examples\dx\network_meter.tn .\network_meter.exe --windows-gui --verify
.\network_meter.exe
```

## Timing and software drawing

- `gui_win.fb_time_us()` and `gui_win.fb_time_ms()` read a monotonic clock.
- `gui_win.fb_frame_sync(fps)` waits for the remaining frame budget using a
  Windows waitable timer and returns the elapsed milliseconds. Timing depends
  on the OS scheduler and rendering workload.
- `gui_win.fb_vsync()` waits for the Desktop Window Manager to process
  outstanding compositor work. Check its return code before relying on it.
- `tween.TzSpring` integrates position and velocity in short time steps.
  Retained widgets also support eased bounds transitions with
  `widget_animate_bounds` and `tree_animate_tick`.
- The software framebuffer supports clipped rectangle fills, antialiased rounded corners,
  RGB gradients, alpha compositing, pixel readback, and overlapping blits.
  GDI uses direct `BitBlt` presentation when framebuffer and client sizes match.

