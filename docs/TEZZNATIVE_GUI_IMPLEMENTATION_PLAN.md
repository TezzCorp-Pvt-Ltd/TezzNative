# TezzNative GUI implementation plan

TezzNative will ship a first-party desktop UI stack. Applications write components,
state, and event handlers in `.tn`, and use `.tcss` for visual design and layout.
TezzNative owns the component API, layout, styles, event routing, accessibility
semantics, and developer tools. TEZZC's C runtime adapts that stack to operating
system windows, input methods, graphics, fonts, and assistive technologies.
The Linux backend already uses platform libraries where available, including
Wayland or X11 and optional Pango, Cairo, and GLib. The app author uses
TezzNative APIs and can build with the TezzNative SDK.

## Initial GUI audit · December 11, 2026

| Area | Working today | What remains |
| --- | --- | --- |
| Desktop host | Win32, Linux X11, and native Wayland windows. Independent windows have their own framebuffers and input. Close guards, resize, and event waits exist. | One public window and capability contract. Backend selection, focus, lifecycle, popups, and platform fallbacks need consistent documentation and verification. The macOS GUI backend remains open. |
| App structure | `tzgui` supplies a retained tree, widget identity, focus, events, damage tracking, and some geometry animation. Examples also use `gui_win` or `tzgui_native` directly. `tzui`, `tnui`, and `tezzui` expose other app and control APIs. | One recommended framework with typed component composition, reusable local state, event routing, app lifecycle, and UI-thread dispatch. The current retained tree uses 256 slots and 96 bytes per widget for copied text storage. |
| Styles and layout | The retained engine handles absolute, Flex row and column, and Grid placement and spans. TCSS supports class rules, interaction states, colors, typography, spacing, and source-order overrides. | The on-disk sheet is limited to 64 rules, 64 KiB, and whole-pixel lengths. Add scalable rule storage, design tokens, responsive constraints, intrinsic text sizing, RTL, and source-aware diagnostics. Generic themes must also define which styles native child controls support. |
| Controls and data | The retained core exposes panels, labels, and buttons. Other APIs provide more basic controls. Windows, X11, and Wayland share public APIs for text editing and lists and trees with selection and checkboxes. | Integrate controls into the same app, style, focus, and accessibility workflow. Add scalable data models, virtualized lists, trees and tables, forms, tabs, and menus. Existing controls should be reused wherever their behavior fits. |
| Text and accessibility | Styled Unicode and color emoji have Windows and enabled Linux paths. Native edits cover Unicode selection and clipboard, rich text and RTF, and password fields. Linux has XIM or compositor-dependent IME support and AT-SPI. Windows has UI Automation and MSAA. | Join native and retained focus and semantics. Cover all first-party controls, value and selection changes, high contrast and reduced motion, grapheme-safe editing, bidi and RTL, and multiple real IMEs and screen readers. |
| Rendering | CPU framebuffer rendering and dirty rectangles are in use. Windows has opt-in Direct3D 11 presentation and GPU layer primitives. Wayland uses shared-memory buffers. | The retained render loop scans widget slots and sorts intersecting widgets per dirty rectangle. Direct3D presentation uploads CPU-painted pixels. Profile this pipeline before adding accelerated retained rendering. Add frame pacing, cache budgets, and a deterministic software test renderer. |
| Desktop integration | Native file and folder pickers are available through Windows or a Linux portal. Editors and lists can handle desktop input directly. Network Meter has a Wayland overlay when the compositor supports layer shell and viewporter. | Verify service behavior across installed desktop sessions. Exercise fractional DPI and mixed-scale moves with virtual outputs. |
| Tools and distribution | The TezzNative VS Code extension handles `.tn` and `.tnx`. Build and package paths exist for GUI programs. Network Meter has Windows MSI and Linux DEB build scripts for ARM64, x64, and x86. | Add TCSS language support, a component catalog, an inspector, stylesheet reload, a project scaffold, and general-purpose app packaging. Document supported Linux dependency baselines and verify published artifacts. |

Source entry points are the [public retained API](../TEZZ/lib/tzgui.tn),
[widget storage](../TEZZ/lib/tzgui/state.tn), [retained renderer](../TEZZ/lib/tzgui/render.tn),
[TCSS parser](../TEZZ/lib/tzcss/stylesheet.tn), [desktop runtime](../TEZZC/src/host_gui_backend.c),
[editor configuration](../tezznative-vscode/package.json), and [backend guide](GUI_CORE.md).

### Verification before Phase 6

- Repository compiler checks passed for Calculator, Network Meter, Notification
  Settings, Rich Notes, Retained Notes, Two Windows, and the accessibility demo.
  Bytecode regressions passed for TCSS Grid, retained viewports, and the retained tree.
- Windows host smoke tests passed on ARM64 and under x64 and x86 emulation.
  Linux X11, X11 compositor scaling, and both portal smoke tests passed.
  Headless Weston passed the Wayland window, editor, and collection tests in kiosk
  mode. The packaged x64 Network Meter passed overlay placement, two-step drag,
  close, transparency, and theme-change tests under Sway with x64 emulation.
- The default WSL Wayland run failed its maximize-state assertion once and
  passed when run again. Repeat the test on controlled compositor sessions and
  track the request and configure events before using it as a stable release gate.
- Physical x64 and x86 Windows and Linux retesting, real touch and assistive
  technology coverage across desktops, and GUI performance on low-end hardware
  remain open. macOS testing is deferred until suitable hardware is available.
- The latest Network Meter packages exist locally. The last publication attempt
  authenticated to Hostinger, then the server returned `/sbin/nologin` for shell
  commands and closed SFTP. The public manifest still identifies the previous
  build. Verify the manifest and artifact hashes after publication.

### Framework references

| Reference | What TezzNative should take from it | TezzNative direction |
| --- | --- | --- |
| C++ with Qt Quick | Reusable visual components, models and views, and a scene graph that supports animation. [Qt Quick](https://doc.qt.io/qt-6/qtquick-index.html) | Reuse the retained tree. Keep component logic and bindings in `.tn`. |
| Java with JavaFX | A defined scene graph and clear UI behavior for nodes, layouts, and controls. [JavaFX scene graph](https://openjfx.io/javadoc/25/javafx.graphics/javafx/scene/package-summary.html) | Use `.tcss` as an authored TezzNative format with documented rules and a shared design system. |
| Flutter | Component composition, state that survives appropriate rebuilds, a portable rendering model, and tools that expose layout and repaint costs. [Flutter architecture](https://docs.flutter.dev/resources/architectural-overview) · [Flutter Inspector](https://docs.flutter.dev/tools/devtools/inspector) | Provide typed components over stable retained handles, style reload, and a native inspector. Keep platform adapters for desktop services. |

## Implementation phases

Phases 1–5 delivered the desktop foundation below. Each subsequent phase
has a scoped acceptance gate. Desktop promotion is per
backend and architecture, with physical hardware, emulation, and headless
verification recorded explicitly.

### Phase 6 · Public API and desktop baseline

**Status** · Complete for the Windows and Linux desktop baseline. The
[desktop contract](GUI_CORE.md#desktop-application-contract) documents
ownership, per-window event ordering, and backend-dependent services.
The capability query works through bytecode, direct native binaries, and
hosted C.

The Linux x64 baseline exposed a compiler bug. ELF syscall stubs can change
RSI and RDI, and the shared x64 emitter had treated them as preserved across
calls. The ELF allocator now keeps live values out of those registers.
The Two Windows benchmark exercises the regression by logging frame readiness
and then closing one window while using the other.

The i386 run also exposed a hosted C calling-convention bug. Compiler-lowered
print calls now identify pointer arguments explicitly so the i386 native
runtime reads the correct values. On Wayland, a configured resize can submit
its buffer while the previous frame is pending. Weston maximize and restore
passed on ARM64 and Intel, including confirmation of the restored size.
The Sway gate exercises layer shell and regular windows.

- Define `tzgui` as the public app framework entry point and `tzcss` as
  the style API. Document how advanced use reaches `gui` and `tzgui_native`,
  how existing `gui_win` and other UI imports continue to work, and how current
  app authors migrate. Align the README, inventory, and GUI guide.
- Establish semantic versions and contracts for windows and widget handles,
  resource ownership, thread affinity, input ordering, and feature discovery.
  Turn backend differences into queryable capabilities and documented results.
- Make Win32, X11, Weston, and Sway smoke runs reproducible from the repository.
  Record start-to-first-frame time, idle CPU and memory, event-to-present
  latency, repaint work, and test hardware for the current apps. Investigate the
  intermittent maximize result before treating it as deterministic.

**Acceptance** · Calculator and a small two-window app run in bytecode and
packaged native modes for each claimed target. The existing examples and
imports still work. Publish the capability matrix and reproducible baseline.

**Verification** · December 11, 2026. Win32 host smoke tests and the
unmodified Calculator and Two Windows examples passed on Snapdragon X Elite
ARM64 and on Intel Core i5-12400F Windows x64 and x86. The Intel x86
executables ran on the 64-bit Windows desktop. Under WSL on the Intel PC, the
Linux x64 and i386 native paths passed the X11 and Weston gates. Linux i386
uses hosted C for the executable and the x64 compiler for bytecode. Linux
ARM64 passed the X11, Weston, and Sway gates under WSL. These Linux runs used
headless compositors. Sway also passed the Network Meter overlay interaction
and appearance checks. Physical touch, broader desktop coverage, and
macOS verification have their own later gates.

#### Phase 6 performance baseline

Times are medians of three runs unless indicated. First frame measures
process launch to the first app present, including bytecode compilation
when using the VM. Calculator's digit timing starts at the application
event handler. These timings exclude display scanout.

| Hardware and desktop session | Calculator first frame, native / bytecode | Calculator digit to present, native | Calculator native working set |
| --- | ---: | ---: | ---: |
| Intel Windows x64 | 39.9 / 155.4 ms | 1.93 ms | 16.4 MiB |
| Intel Windows x86 | 52.7 / 182.0 ms | 1.79 ms | 14.3 MiB |
| Intel WSL X11, Linux x64 | 55.2 / 107.7 ms | 0.30 ms | 26.2 MiB |
| Intel WSL X11, Linux i386 | 58.0 ms / x64 VM | 0.94 ms | 23.1 MiB |
| Intel WSL Weston, Linux x64 | 36.6 / 105.2 ms | 0.80 ms | 26.7 MiB |
| Intel WSL Weston, Linux i386 | 43.4 ms / x64 VM | 1.00 ms | 23.9 MiB |
| Snapdragon Windows ARM64 | 59.0 / 118.8 ms | 1.93 ms | 21.1 MiB |
| Snapdragon WSL Weston, Linux ARM64 | 36.3 / 235.1 ms | 0.58 ms | 27.0 MiB |
| Snapdragon WSL Sway, Linux ARM64 | 39.7 / 229.5 ms | 0.85 ms | 27.2 MiB |

On Intel Windows x64, Calculator submitted one dirty region covering
34,200 pixels for the digit update. Its native idle CPU use was below the
sampling resolution over the measured interval. Native Network Meter
presented its first frame in 116.4 ms, used 11.2 MiB, and averaged 0.88% of
one core over the sample. It called present 11 times in two seconds.
The [benchmark runner](../benchmarks/gui/desktop_baseline.py) records both
execution modes, present counts, dirty bounds, and idle CPU and memory in
JSON. [Verification commands](GUI_CORE.md#reproduce-desktop-checks)

### Phase 7 · Components, application state, and event loop

**Status** · Complete for the Windows and Linux desktop baseline. The GUI
API is now `0.2.0`. Component keys are scoped to a parent. Handles, state,
and focus survive a move, and unmount releases owned state. The retained
tree grows from 32 to 32,768 slots. Child order feeds layout, and is the
default for focus traversal and painting within the same tab or z order.

- Build typed `.tn` composition with stable keyed handles, owned text and
  callbacks, scoped component state, and allocator-backed tree storage. Define
  how state and focus survive updates, and what is disposed on unmount.
- Provide one application event loop with timers, focus scopes, pointer
  capture, and UI-thread task dispatch. Coalesce resize and repaint work and
  cancel pending callbacks when a window or component closes.
- Drive Calculator and Notification Settings through the public app API.
  Provide a custom paint surface for apps such as Network Meter.

**Acceptance** · A tree beyond the old 256-slot limit can add, move, and remove
keyed components safely. Reordering preserves the intended focus and state.
Background work, idle waits, two-window lifetimes, and shutdown pass tests.
The reference apps compose their UI without direct framebuffer or manual
event-queue code in each screen.

**Verification** · The framework regression mounts 555 widgets, lays out a
550-item Grid, reorders focused components, captures the pointer outside a
widget's bounds, and checks that an idle custom canvas stays idle. It also
checks overlay painting where supported and timer cancellation on unmount.
A separate regression verifies background completion, cancellation, and
payload disposal while two windows have independent lifetimes.

Calculator and Notification Settings use the shared app loop. Their
bytecode and native checks cover input dispatch, painting, and clean exit.
Testing ran on Intel Windows x64 and x86 and Snapdragon Windows ARM64.
Linux used headless X11 and Weston under WSL on Intel x64 and i386, plus
X11, Weston, and Sway under WSL on Snapdragon ARM64. The i386 native path
uses hosted C and its bytecode checks use the x64 VM. macOS remains
deferred. [Framework contract](GUI_CORE.md#components-and-the-application-loop) · [Regression runner](../benchmarks/gui/desktop_baseline.py)

### Phase 8 · Responsive TCSS and TezzNative design system

**Status** · Complete on the verified desktop targets. The SDK embeds the
TezzNative design system and ships the responsive Notification Settings
example in English, German, and Arabic.

A shared contract checks transactional reload, UTF-8 diagnostics, 1,000-rule
stylesheets and the 4,096-rule limit, scoped cascade, 96 and 144 DPI geometry,
compact and wide layouts, RTL, bounded Grid tracks and spans, focus retention,
reduced motion, and palette contrast. The hosted Notification Settings probe
also preserves a draft and selection in a native editor during a live theme
switch. Windows ARM64, x64, and x86 and Linux X11 and Wayland on ARM64,
x86-64, and i386 ran the desktop checks. macOS is awaiting hardware.

The application supplies theme and motion preferences. Native controls retain
their platform behavior, with explicit design-token mapping for collections and
rich-text selections. [TCSS guide](GUI_CORE.md#build-responsive-themes-with-tcss)

- Specify the TCSS grammar and cascade. Add named design tokens, theme
  variants, scoped component styles, and line-and-column diagnostics.
  Preserve accepted existing stylesheets and remove fixed rule storage subject
  to explicit resource limits.
- Extend Flex with wrapping and intrinsic sizing. Add min and max constraints,
  percentage and logical units, responsive breakpoints, and Grid track
  constraints. Define deterministic handling of overflow, fractional pixels,
  content measurement, spanning, and RTL.
- Ship a coherent default style with typography, scalable icons, spacing,
  interaction states, dark and light palettes, high contrast, and reduced
  motion. Define which values map onto native text and collection controls.

**Acceptance** · Notification Settings adapts to compact and wide windows,
mixed scaling, longer translated strings, and RTL. All existing styles load.
A larger sheet and live theme switch preserve widget and input state.
Geometry and contrast checks cover the supported themes.

### Phase 9 · Controls, navigation, and large data

**Status** · Complete on the verified desktop targets. The shared APIs
provide retained controls, native text input and dialogs, form validation,
tab and history navigation, and a reusable component canvas.

The Workspace opens a deterministic 100,000-row fixture with 29 retained
widgets across the application. The table paints only the visible rows and
uses one native editor for inline edits. The desktop gate checks searching,
stable sort and selection, edit rejection and commit, model replacement,
tree expansion and ancestor filtering, keyboard navigation, native-to-retained
Tab focus, form validation, and control value changes. It runs in bytecode
and native output on Windows ARM64, x64, and x86 and on Linux X11 and Wayland
on ARM64, x86-64, and i386. macOS is awaiting hardware.

Fixture edits live in memory. Production applications supply the model,
its comparison and write policies, and any persistence they need.
[Control and data guide](GUI_CORE.md#controls-navigation-and-large-data)

- Ship retained buttons, toggles, checks, radio groups, sliders, progress,
  text inputs, menus, dialogs, tabs, navigation, and form validation through
  the shared API. Wrap the existing native controls where their editing or
  platform behavior is appropriate.
- Add model-backed lists, trees, and tables with viewport virtualization,
  selection, sorting, filtering, inline editing, and stable identity.
  Keep a reusable canvas for charts and custom controls.

**Acceptance** · A reference workspace can open, search, sort, and edit a
100,000-row fixture while creating only visible row controls plus bounded
overscan. Keyboard shortcuts, selection, inline editing, dialogs, and labels
work when moving between retained and native controls.

### Phase 10 · Text, input, and accessibility parity

**Status** · Complete on the tested Windows and Linux desktops. Live
Narrator and Orca sessions verified the Workspace form label, validation
messages, list selection, and tree navigation. External UI Automation and
AT-SPI checks verify the same accessibility interfaces. Microsoft Japanese
IME on Intel Windows and Fcitx5/Mozc on X11 verify composition,
cancellation, selection replacement, and a single undo. The Windows host
regression also verifies that window shortcuts resume after composition.

Labels and table cells clip to their content boxes. Responsive Flex and Grid
clip descendants by default and preserve explicit `overflow: visible`.
Workspace and Notification Settings reflow and scroll in compact windows.
Desktop gates exercise pixel clipping, hit testing, keyboard scrolling, and
native editor focus in a compact window.

The built-in TezzVoice keeps the requested speaking rate when an app changes
presets. Speech tests cover duration at half and double speed, English
pronunciation in context, grouped decimals, version numbers, and initialisms
used in UI text. Screen readers use their configured speech engines.

The app loop publishes retained roles, names, range values, states, virtual
rows, and live status. Native text controls expose their own editing
interfaces and accept application labels. External MSAA and AT-SPI clients
complete the Workspace form and list/tree flows. The desktop suites cover
Windows ARM64, x64, and x86 and Linux X11 and Wayland on ARM64, x86-64, and
i386. Windows and Linux tests verify grapheme-safe deletion, caret movement,
and clipboard behavior. The Weston protocol fixture verifies composition and
cancellation, atomic replacement, undo, and password privacy. X11 tests
exercise XIM composition. macOS is awaiting hardware.

AT-SPI tests use a real accessibility bus. Native Wayland IME availability
depends on compositor support for `text-input-v3`. The Weston fixture drives
that protocol deterministically. [Text and accessibility guide](GUI_CORE.md#text-input-and-accessibility)

- Unify the semantics contract across retained and native controls. Define
  roles, names, values, state changes, focus, live announcements, and actions.
  Publish semantics automatically from the app rather than requiring callers
  to manually synchronize every view.
- Test grapheme selection, logical and visual caret positions, international
  shaping, fallback fonts and emoji, composition, and clipboard round trips.
  Keep password text and preedit context private. Cover keyboard-only use,
  pointer capture, focus restoration, touch cancellation, and text scaling.

**Acceptance** · External accessibility clients and manual Narrator and Orca
sessions can complete the reference form and List/Tree workflows. IME tests
cover composition, cancellation, replacement, and undo with real input
methods where available. Test and document any compositor-specific limitation.

### Phase 11 · Rendering, animation, and low-end performance

**Status** · Complete. The Windows, Linux, and older 1080p laptop gates passed.

- Measure layout, paint, text, upload, and presentation separately with
  repeatable traces. Cache ordered render candidates and layout and text
  results where profiling shows repeated work. Preserve clipping and correct
  the invalidation of old and new bounds.
- Use a display list with a deterministic software path, reusable asset and
  glyph caches, frame-clock animations, and capability-based hardware
  acceleration where measured to help. Verify fallback after a graphics
  device or compositor connection is lost.

**Acceptance** · Compare Calculator startup and first frame, Network Meter
idle use, and workspace scrolling against Phase 6 on physical ARM64 and Intel
hardware. On a documented older laptop at 1080p, target a p95 frame time within
16.7 ms for continuous reference scrolling on a 60 Hz display. Verify that a
static window does not repaint continuously. Record cold and warm results,
memory peaks, and the software fallback separately.

#### Verification · December 11, 2026

The retained renderer caches paint order until the widget hierarchy, visibility,
or stacking order changes. Each damaged frame resolves candidate geometry and
ancestor clips once. Tests cover invalidation during a paint callback, old and
new pixels when overflowing children move, and clean idle steps between
updates. Managed windows schedule bounds animations on a monotonic 60 Hz clock,
honor reduced motion, and return to an event wait when the last animation ends.
The Windows software path caches text ink metrics by font and text, fills the
opaque part of rounded corners as spans, and reuses the existing image and
rasterized text layers. The Direct3D presenter reuses layer textures. An injected
DXGI device loss verified software presentation and hardware recovery.

| Windows native workload | Snapdragon X Elite ARM64 | Intel Core i5-12400F x64 |
| --- | ---: | ---: |
| Calculator first frame, Phase 6 → Phase 11 | 59.0 → 40.7 ms | 39.9 → 84.3 ms |
| Calculator first frame, same-session Phase 10 → Phase 11 | 40.6 → 40.7 ms | 89.7 → 84.3 ms |
| Calculator digit to present, Phase 6 → Phase 11 | 1.93 → 1.58 ms | 1.93 → 1.33 ms |
| Network Meter first frame, Phase 6 → Phase 11 | 55.3 → 56.4 ms | 116.4 → 91.7 ms |
| Network Meter presentations per two seconds, Phase 6 → Phase 11 | 11 → 5 | 11 → 5 |
| Network Meter idle working set | 14.4 MiB | 11.3 MiB |
| Workspace scroll p95, Phase 10 → Phase 11 | 19.08 → 14.79 ms | 11.07 → 8.58 ms |
| Workspace first launch / median subsequent launch | 134.7 / 87.2 ms | 236.2 / 150.9 ms |
| Workspace peak working set | 52.1 MiB | 44.0 MiB |

Workspace used the GDI software path at actual framebuffer sizes of
2616×1438 and 2370×1308, respectively. Phase 6 did not record its scroll
distribution. The ARM64 trace covers 380 warm scroll frames and the Intel trace
covers 285. On ARM64, median paint fell from 16.59 to 12.60 ms, with native
text work inside paint falling from 9.54 to 5.64 ms. One ARM64 run taken
during concurrent verification work reached 18.43 ms p95. Both Windows
sessions sampled 0% of one core during the short native Network Meter idle
interval. Small CPU times are sensitive to Windows process timing granularity.

The older-device gate used an HP Pavilion Gaming Laptop 15-ec2xxx with a
Ryzen 5 5600H and integrated Radeon display controller. With the physical
1920×1080 panel at 60 Hz, both releases used the same 1730×948 Workspace
framebuffer and GDI software presentation. Across 380 warm scroll frames per
release, p95 improved from 4.91 to 3.06 ms, within the 16.7 ms budget.
Phase 11 reached its first frame in 332.9 ms on the first launch and 96.8 ms
on the median subsequent launch. Peak working set fell from 32.0 to 29.8 MiB.
Frame timings end at application submission and exclude panel scanout.

The Linux ARM64 suite passed in headless X11 and Sway sessions under WSL.
Stopping a nested Weston compositor closed the Wayland window safely.
A new process selected X11 with an unavailable Wayland socket. The extracted
Linux ARM64 and x64 desktop SDKs built and ran the animation and overflow
checks under X11. macOS is outside this hardware run.
The repeatable commands are in the [rendering guide](GUI_CORE.md#rendering-and-animation).

### Phase 12 · Native desktop services and display parity

**Status** · Desktop services and compositor checks implemented. Physical
mixed-DPI monitor moves and physical touchscreen verification are deferred.

- Finish capability-backed menus, transient windows, drag and drop,
  notifications, tray, and clipboard integration. Test both usable fallbacks
  and unsupported results. Honor native window decorations and OS accessibility
  preferences.
- Cover fractional scaling, output hot-plug, virtual mixed-scale output moves,
  and pointer and touch. For Wayland overlays, implement cross-output movement
  where the compositor exposes the required capabilities. Keep normal windows
  usable on compositors that offer no overlay protocol.

**Acceptance** · Verify core flows on Windows, X11, and representative Wayland
desktops. Use compositor fixtures for protocol edge cases and physical
multi-monitor and touch devices for UX verification.

#### Verification · December 11, 2026

Windows and Linux share modeless window ownership, file-drop reads, tray
events, desktop notification requests, and display-change events. The
retained context menu supports keyboard, pointer, touch, and accessible
activation on each hosted desktop. Windows also supplies its native menu bar.
Linux tray and notification availability follows the session D-Bus services.

X11 passed direct and incremental XDND file transfers, UTF-8 path decoding,
short-buffer retry, and native maximize, minimize, and restore under Openbox.
The Wayland fixture moved a window between 125% and 150% outputs, then
dragged an overlay to a second output and removed that output. The overlay
resumed on the original output and kept its framebuffer contents.
Weston passed both the normal-window fallback without layer shell and
touch-only focus, selection, scrolling, contact cancellation, and capture.
The XDG portal and D-Bus fixture covered file pickers, notification submission,
and tray activation. Windows checked transient ownership, tray activation,
display-change events, and existing GUI behavior.

The compositor checks use virtual outputs and injected input. Physical
mixed-DPI monitor moves and physical touchscreen verification are deferred. XInput 2.2 now provides raw touch events to retained X11 windows and
draggable overlays. The Xwayland checks cover two contacts, editor focus,
focus cancellation, and overlay movement on ARM64 and Intel.
See the [desktop services and display checks](GUI_CORE.md#desktop-services-and-display-changes).

Windows, X11, and Wayland now expose desktop color, contrast, and motion
preferences. The Desktop Starter reapplies TCSS to a running window when the
appearance or motion value changes. Linux reads and watches the Settings portal
through the desktop event loop.
[Desktop preference API](GUI_CORE.md#desktop-color-contrast-and-motion-preferences)

The public clipboard API now transfers PNG and HTML on Windows, X11, and
Wayland. Windows also exchanges native bitmaps and retains alpha for supported
DIBV5 images. The tests exercise independent clipboard clients, Unicode
fallback text, bounded reads, and large transfers.
[Clipboard API and test commands](GUI_CORE.md#exchange-images-and-html-on-the-clipboard)

Wayland client-side frames now support compositor-aware minimize, maximize,
restore, window menus, and edge resizing. Mouse and touch share release-based
controls and respect the app's close guard. The frame follows desktop color and
contrast preferences while preserving window content bounds and input coordinates.
[Wayland support and regression command](GUI_CORE.md#native-linux-wayland-windows)

Native Wayland receives file-drop lists through the desktop event loop. Slow
sources keep the GUI responsive, move-only offers leave files untouched, and
accepted drops report the pointer position in the receiving client area.
The regression covers ordinary and delayed copies, malformed or oversized
offers, timeout, and cancellation when a receiver disables drops or closes.
[Wayland file-drop contract](GUI_CORE.md#desktop-services-and-display-changes)

The public desktop API can start an outbound copy drag on native Wayland
from a pointer press or touch gesture. It reports delivery or cancellation,
encodes absolute UTF-8 paths, and supports app cancellation. The compositor
Display changes keep X11 resize limits in 96-DPI units. Windows collection
captions and bodies stay aligned through live resize and DPI-only changes.
The XWayland touch fixture verifies that overlays stay under the finger
when DPI changes mid-drag. The managed app loop repaints retained widgets
and custom canvases even when a DPI change leaves the framebuffer size
unchanged.
[Display and input behavior](GUI_CORE.md#windows-input-events)

Windows, X11, and Wayland expose the current display through
`window_display_info`. Apps can read output dimensions and effective DPI,
and check flags for a global rectangle and usable work area. Display
changes include output moves and work-area updates on Windows and X11.
[Desktop display query](GUI_CORE.md#desktop-services-and-display-changes)

Display changes keep X11 resize limits in 96-DPI units. Windows collection
captions and bodies stay aligned through live resize and DPI-only changes.
The XWayland touch fixture verifies that overlays stay under the finger
when DPI changes mid-drag. The managed app loop repaints retained widgets
and custom canvases even when a DPI change leaves the framebuffer size
unchanged.
[Display and input behavior](GUI_CORE.md#windows-input-events)

tests verify a separate drop target, and the language contract exercises the
native and bytecode entry points.
[File drag API and test commands](GUI_CORE.md#desktop-services-and-display-changes)

X11 and XWayland can start copy drags from a primary pointer press or a
single XInput2 touch contact. The
backend negotiates XDND 3 through 5, supports proxy targets and incremental
file lists, and handles cancellation, selection changes, and slowly
responding targets. The X11 fixture checks the native and bytecode entry
points.
[X11 file-drag fixture](GUI_CORE.md#linux-x11-windows)

Win32 can start copy drags from a primary mouse press or a single touch
contact through OLE. It
publishes Unicode file lists, respects target rejection and cancellation,
and receives OLE drops through the shared file-drop queue. The Windows
fixture covers an independent drop target and a TezzNative receiver.
Synthetic touch runs cover copying, cancellation, and touch-to-mouse
handoff. Physical mixed-DPI monitor moves and physical touchscreen verification
are deferred.
[Desktop file-drag contract](GUI_CORE.md#desktop-services-and-display-changes)

Desktop windows support fullscreen requests and confirmed state events on
Win32, X11, and native Wayland. The tests exercise restored bounds,
framebuffer contents, and native menu restoration on Windows, plus
capability handling on X11 and Wayland.
[Fullscreen API](GUI_CORE.md#desktop-services-and-display-changes)

### Phase 13 · Tooling, packaging, and desktop release

**Status** · Implemented in the SDK. The VSIX passed its installed editor
checks. Windows x64 and x86 passed install, runtime loading, upgrade, repair,
downgrade rejection, and removal on Intel in both MSI scopes. ARM64 passed
the same checks with the current-user MSI under a standard account. Its
all-users MSI passed extraction, launch, asset reload, and inspector checks.
Testing all-users installation, upgrade, and removal still requires an
elevated ARM64 Windows session. Linux amd64, i386, and ARM64 passed
installation, runtime resolution, asset upgrade, and removal.

- `tezz tcss check` and VS Code 2.2.0 share the runtime stylesheet parser.
  VS Code adds rule outlines, contextual suggestions, token definitions,
  and navigation from a TezzNative stylesheet path.
- `tezz init --template gui` creates a retained GUI with responsive TCSS and
  a caption asset. **Reload assets** keeps the running counter and widget
  state. **Inspect** captures layout, focus, applied style fields, and frame
  repaint and timing metrics. The [component catalog](GUI_COMPONENT_CATALOG.md)
  links working examples.
- SDK [package builders](../application/README.md#package-a-desktop-project)
  accept application metadata and assets for MSI and DEB output. Existing
  Network Meter build commands use the same entry points.
- The Windows desktop builder can target the current user. It packages the
  runtime and assets under the user's profile and checks upgrades within
  that scope.
- The [package lifecycle checks](../application/README.md#verify-a-desktop-package-release)
  exercise two versions of the same starter. The native Linux x64 SDK was
  built on Intel and checked on Debian 13. The i386 package was tested with
  32-bit runtime libraries on Ubuntu 26.04.
- Native code hot reload remains a separate milestone.

- Add TCSS syntax support, validation, completion, and source navigation to
  the VS Code extension and language tooling. Add a widget and style inspector
  with layout bounds, focus, repaint, and timing diagnostics.
- Ship a GUI app template, a browsable component catalog, and style and asset
  reload that preserves app state. Treat native code hot reload as a separate
  milestone after component ownership and debugging are stable.
- Generalize the verified MSI and DEB workflow to arbitrary TezzNative GUI
  apps. Include assets and matched runtimes, define the supported Linux
  distribution baseline, and test installation, upgrade, uninstall, runtime
  resolution, and public checksums on each released architecture.

**Acceptance** · A developer can start from the SDK template, edit `.tn` and
`.tcss`, inspect the running app, and package the same project for the
supported Windows and Linux targets. A clean system can install and launch
each published package without the source tree.

### Phase 14 · macOS desktop backend

**Status** · Deferred pending macOS hardware. The public desktop contract applies.

Implement an AppKit platform adapter for windows, event dispatch, text and
IME, menus, dialogs, clipboard, accessibility, and presentation. Keep
component and application logic in `.tn`. Add installation and upgrade checks
once macOS testing is possible. Mobile and web would need separate target
plans because their windowing, input, packaging, and lifecycle differ.

**Acceptance** · The same reference desktop apps pass the shared contract
and platform checks on a real Mac, including VoiceOver, multiple displays,
and the packaged app launch.

## Desktop framework parity roadmap · December 12, 2026

These phases build on the released Windows, X11, and Wayland desktop
foundation. New controls and application logic use TezzNative. The runtime
continues to implement the platform adapters. Track completed behavior and
the verification scope under the phase that ships it.

### Phase 15 · Workspace controls and layout persistence

**Status** · Implemented for the Windows and Linux desktop baseline.
Phase 21 records deferred physical mixed-DPI and touchscreen verification.

- Add horizontal and vertical split panes with minimum sizes, responsive
  orientation, pointer and touch capture, keyboard resizing, and accessible
  value actions. Use the control in the Workspace example.
- Build dockable, floating, and tabbed tool panels. Save and restore layouts
  with stable keys and recover from missing panels or displays.
- Add searchable selection controls, date pickers, and reusable property
  editor rows using the shared theme, input, and accessibility contracts.

Verify small, restored, and mixed-scale windows, nested panels, preserved
focus and component state, and complete keyboard operation. Use Qt's
[dockable windows](https://doc.qt.io/qt-6/qdockwidget.html) as a behavior reference.

The split-pane contract checks nesting, clipping, pixel-precise dragging,
touch cancellation, keyboard limits, accessible range actions, DPI changes,
and RTL movement. It passes in native and bytecode builds on Windows and
on Linux X11, Weston, and Sway. An external AT-SPI client resized the
Workspace divider and confirmed the selected folder stayed selected.
[Split pane API](GUI_CORE.md#resizable-split-panes)

Workspace Tools exercises tab moves, floating native windows, automatic
redocking, layout restoration, searchable selection, and calendar editing.
Native and bytecode contracts cover tab order, floating-window ownership,
missing groups, corrupt layout recovery, Gregorian leap dates, and popup
focus and cleanup. On Linux, an external accessibility client used the
actual tool window to drag a tab, filter a choice, select a date, float
the Inspector, and restore a saved layout.
[Docking and saved layouts](GUI_CORE.md#dockable-tools-and-saved-layouts) ·
[Workspace Tools source](../TEZZ/examples/dx/workspace_tools.tn)

### Phase 16 · Observable state and forms

**Status** · Implemented for the Windows and Linux desktop baseline.

- Add typed observable values and collections. Bind model properties to
  text, values, visibility, and enablement across views.
- Provide one-way and two-way bindings with validation, batched changes,
  feedback-loop prevention, UI-thread delivery, and automatic cleanup when
  the window or component closes.

Verify two open views of one model, rejected edits, worker results, and
subscription lifetime through removal and window closure.
[WPF data binding](https://learn.microsoft.com/en-us/dotnet/desktop/wpf/data/)

`tzgui.observable` supplies typed values and lists with nested batches,
ordered subscriptions, owned UTF-8 text, and safe removal during delivery.
`tzgui.binding` covers labels, visibility, enablement, native edit controls,
sliders, toggles, progress, and custom collection presentations. Native fields
support live validation, explicit submission, and read-only mirrors. Bound
widgets detach when removed, when the window closes, or when the model closes.
Background results update the model through the UI-thread work completion API.

Native and bytecode checks on Windows ARM64, x64, and x86 and on Linux ARM64
X11, Weston, and Sway cover shared values, rejected drafts, Unicode and line
endings, batched records, and disposal. The hosted Linux i386 contract passes
under X11 and Weston. A separate Linux accessibility client submitted valid
and invalid text to the Profile Forms example, observed updates in the peer
window, and verified the background task's shared result and enablement.
Phase 17 tracks incremental model changes, remote paging, and accessible grids.
[Observable state and validated forms](GUI_CORE.md#observable-state-and-validated-forms) ·
[Profile Forms source](../TEZZ/examples/dx/profile_forms.tn)

### Phase 17 · Large data and accessible grids

**Status** · Implemented for the Windows and Linux desktop baseline.

- Add incremental model changes and cancellable page requests for remote
  data. Keep painting and input responsive during sort and filter operations.
  Make column limits and index memory costs explicit and test wider tables.
- Add reusable cell renderers and editors, interactive column resizing and
  reordering, and stable selection and edit state across model changes.
- Publish individual accessible table cells, column headers, coordinates and
  actions. Keep accessibility identities stable as visible rows change.

Verify a wide table, a paged model with delayed results, and keyboard and
screen-reader navigation while filtering, sorting, editing, and scrolling.
[JavaFX tables](https://openjfx.io/javadoc/26/javafx.controls/javafx/scene/control/TableView.html) ·
[Qt accessible tables](https://doc.qt.io/qt-6/qaccessibletableinterface.html)

Flat grids accept incremental cell updates and row splices. Interactive sort
and filter work yields between slices and publishes a complete projection.
Page-backed grids keep a bounded cache, cancel superseded work, and reject
stale completions. A delayed loopback HTTP fixture covers retry, empty results,
keyboard navigation into unloaded pages, and shutdown during a request.

The 64-column contract covers horizontal clipping, pointer resizing and
reordering, custom cell rendering and validation, responsive queries, and
selection and draft preservation. Independent Windows UI Automation and Linux
AT-SPI clients verified table counts, column headers, cell coordinates and
actions, editing, filtering, and identity. The GUI guide records dense index
memory, page cache limits, and the viewport accessibility budget.
[Large data grids and remote paging](GUI_CORE.md#large-data-grids-and-remote-paging) ·
[Inventory Grid source](../TEZZ/examples/dx/inventory_grid.tn)

### Phase 18 · Responsive styling, localization, and input

**Status** · Implemented for the Windows and Linux desktop baseline.

- TCSS styles retained choices, sliders, and progress indicators. The
  inspector reports resolved constraints, clipping, and winning
  declarations and theme tokens.
- UTF-8 message catalogs support named values, fallback languages, and
  cardinal and ordinal plurals. Applications can format decimals and
  zoned dates, and dense grids can sort and filter with a chosen locale.
- The shared gesture router supports cancellable touch pinch, trackpad
  pinch and scroll, Ctrl-wheel zoom, and Windows pen events. Native
  trackpad phases are available through Wayland pointer gestures and
  XInput 2.4. Retired MSAA controls stay detached after ID reuse, and
  virtual table cells keep their identities.

Native and bytecode contracts cover long RTL labels, emoji, clipping,
DPI-scaled styles, edited text, input cancellation, and localized grid
behavior. OS-injected Windows touch, Windows UI Automation, Fcitx5/Mozc
on X11, and the live Weston IME and pointer-gesture fixtures exercise
platform delivery. Physical pen and trackpad checks remain open. macOS
verification remains deferred.
[Localized interfaces and gestures](GUI_CORE.md#localized-interfaces-and-gestures)

### Phase 19 · Retained rendering and frame pacing

**Status** · Implemented on Windows and Linux.

- Share the retained image, shape, and UTF-8 text layer model across Win32,
  X11, and Wayland. The compositor tracks old and new bounds, scales and
  clips the source layer, and preserves native child controls. Texture and
  pixel storage are bounded per window.
- Add a replayable software composition path, Direct3D 11 presentation,
  and optional EGL composition for Linux damage regions. The device and
  context loss tests check fallback and recovery. Wayland retains
  unchanged regions in each shared-memory buffer.
- Animate placement, scale, opacity, and colors through the managed
  event loop. Wayland uses compositor frame callbacks, Win32 uses the
  monitor rate and a matching DWM clock, and X11 uses the RandR refresh
  rate. The loop follows the system reduced-motion setting and settles
  to idle after the transition.

Windows ARM64, x64, and x86 passed native and bytecode contracts. Linux
ARM64, x64, and i386 were exercised with X11 and Wayland. A Sway fixture
migrated an animated window with a native editor between 125% and 150%
outputs. Direct3D 11 ran on the Snapdragon Windows GPU. The EGL test ran
with Mesa software rendering and WSL's D3D12-backed renderer. Physical
low-end Intel frame pacing still needs wider coverage. Physical mixed-DPI
monitor moves and macOS verification are deferred.

[Retained layers and pacing guide](GUI_CORE.md#retained-layers-and-frame-pacing)
[Matched Windows desktop fixture](../benchmarks/gui/desktop_compare/README.md#snapdragon-x-elite-results)

### Phase 20 · Live GUI tools and reusable tests

**Status** · Implemented on Windows and Linux.

- The live inspector selects widgets from the tree or inside the app window.
  It shows clipped bounds, layout and text overflow, computed styles, TCSS
  declaration and token offsets, repaint regions, and recent frame timings.
- The component preview recompiles saved TezzNative source in a worker and
  preserves widget identity and model state across compatible edits. Bad
  edits and incompatible schemas leave the last working preview active.
  Dependencies can be reloaded manually, and restarting accepts a new
  state schema. TCSS and caption asset reload remain available in the starter.
- The widget test runner shares the desktop layout, paint, and input paths.
  Suites can control time, inject pointer and keyboard events, assert widget
  state, and compare PPM screenshots. The desktop mode also exercises the
  hosted window and platform fonts.

The SDK starter ships a component preview and a widget suite with layout,
paint, and input regressions that can be enabled individually. The preview
protocol covers retained panels, labels, and buttons with an explicit state
schema. Desktop integration tests cover platform controls through the native
backend. macOS verification remains deferred.

[Live inspector, preview, and tests](GUI_CORE.md#live-inspector-preview-and-tests)

### Phase 21 · Desktop services and release verification

**Status** · Print, accessibility, and package verification passed on the
available Windows and Linux targets.

- Shared TezzNative pagination uses physical page dimensions and margins.
  The preview, PDF export, and native print paths call the same page renderer.
  PDF export commits after rendering the requested pages.
- The Windows dialog initializes its orientation and matching paper form
  from the document. The driver supplies the initial paper for unsupported
  forms. The app checks returned page ranges and reports cancellation
  separately from spool errors. Preview status is announced through Windows
  UI Automation and Linux AT-SPI.
- Windows ARM64 and emulated x64 and x86 submitted and cancelled A4 jobs
  through the Microsoft Print to PDF driver. Poppler checked one-page output
  and measured the saved A4 dimensions. ARM64 also verified landscape A4,
  Letter, Legal, and unmatched custom dimensions with a Letter fallback.
  The printer's configured default remained Letter. On Linux, the GTK
  Print portal saved the requested page and Orca spoke the page change,
  cancellation, and submission in an isolated desktop session. The manual
  Windows Narrator session spoke "Page 2 of 2" when the preview advanced.
- PDF checks render portrait and landscape output, verify page selection and
  clipped previews, and check that cancellation and render errors preserve an
  existing output file. X11, Weston, and Sway tests cover portal discovery,
  early replies, owner loss, notifications, file transfer, and overlay
  capability. Sway moves a window between 125% and 150% virtual outputs.
- Release gates verify matched runtimes in the SDK and application packages.
  The Windows current-user MSI gate passed installation, upgrade, repair,
  downgrade rejection, and removal on ARM64, x64, and x86. The elevated
  all-users ARM64 test passed the same lifecycle with an isolated app ID.
  Linux ARM64 and x64 verify the DEB lifecycle. Linux i386 uses a separate
  dependency sysroot and install root.

Physical mixed-DPI monitor moves, physical touchscreen verification, and
macOS verification are deferred. Desktop checks continue to use virtual
mixed-scale outputs and synthetic touch. Phase 14 tracks the macOS backend.

[Printing and print preview](GUI_CORE.md#printing-and-print-preview)
[Package lifecycle gates](../application/README.md#verify-a-desktop-package-release)

### Phase 22 · Desktop production hardening

**Status** · Retained widget scaling and responsive preview authoring are
implemented. The active verification targets are available ARM and Intel
hardware. Phase 21 records the deferred physical checks.

- Retained widgets use an indexed ID lookup across tree growth and slot
  reuse. Stacking and large layout orders use merge sorting. Nested viewport
  clips reuse the resolved scroll translation. Native and bytecode contracts
  cover recycled IDs, descendant removal, hit testing, and scrolled painting.
- Component preview recomputes its layout at the current client size. It
  supports 256 widgets, TCSS class styling, responsive Flex and Grid, and
  reloads explicitly watched project files. Source and stylesheet updates
  apply after validation. Errors keep the last working session available.
- File watching queries filesystem identity and timestamps on a worker. It
  detects same-length edits, removal, and recreation of large assets while
  the last valid preview stays interactive.
- The Windows ARM64 and physical Intel desktop gates exercised retained
  trees, viewport clipping, docking, forms, data grids, overflow, keyboard
  and pointer input, and reactive preview reloads. Intel ran x64 and x86.
  Linux ARM64 and Intel x64 WSL exercised the X11 gates. Both Windows
  systems had a single active display.

| Native Windows workload | Snapdragon X Elite ARM64 | Intel i5-12400F x64 |
| --- | ---: | ---: |
| Allocate 4,096 widgets, median | 14.31 → 6.65 ms | 21.31 → 11.50 ms |
| 200,000 widget lookups, median | 698.92 → 1.31 ms | 1,293.54 → 2.18 ms |
| Sort 4,096 widgets in reverse stacking order, median | 20.21 → 0.18 ms | 35.37 → 0.35 ms |
| Workspace scroll through submission, p95 | 13.91 → 14.22 ms | 6.15 → 4.80 ms |

The widget benchmark uses five native runs per SDK. The Workspace trace
contains 381 warm scroll frames per SDK and machine. The ARM64 framebuffer
was 2048×1261 and Intel was 1463×900. The native child editors use GDI when
sharing the window with retained content, so this Workspace trace measures
the software presentation path.

- Retained drawing submits ordered, clipped shape and text commands to
  Direct3D 11 on Windows and EGL on Linux. Host fonts supply cached Unicode
  textures. Device loss and native child windows retain a software path.
  Direct GPU outline rasterization remains open.
- Isolated preview mounts the standard retained controls with stable keys
  and typed input. Full-app preview exercises the application's own native
  controls, data models, and custom handlers, and keeps the previous process
  available if a replacement fails during startup.
- The visual TCSS editor previews responsive layout and theme conditions,
  validates edits, supports undo and redo, and checks for external changes
  before saving. A project component can replace the built-in specimen and
  react to unsaved style changes. Failed specimen reloads preserve the last
  working session.
- Full-app preview can wait for an application's first rendered frame and
  open its live inspector. Workspace and Desktop Starter use the bridge.
- Linux EGL draws and reads back only the bounding rectangle of changed
  regions. Pixel checks cover layer ordering and callback fallback. In a
  1200 × 800 test with 160 × 96 damage, median draw and readback took 1,449 µs for a
  full frame and 378 µs for partial damage on Intel's WSL hardware path.
  ARM64 WSL software EGL measured 2,194 µs and 562 µs respectively.
- A managed GUI can borrow a compositor-owned XRGB framebuffer and return
  its dirty rectangles. The host supplies input and time, can swap or resize
  the backing buffer, and can wait for the next scheduled update. This is
  the integration point for TEZZOS. A freestanding kernel build and system
  providers remain part of that OS integration.

The paired Workspace benchmark uses a 100,000-row model with the same
retained scene in both modes. Each mode runs four times. The GPU path was
active on all 1,012 measured frames on each PC. Times below end at
application presentation and memory is the host working set.

| Workload | Snapdragon X Elite ARM64 software → GPU | Intel i5-12400F / RTX 3060 software → GPU |
| --- | ---: | ---: |
| Scroll, p95 | 10.980 → 6.546 ms | 1.859 → 0.793 ms |
| Visible cell update, p95 | 8.404 → 2.612 ms | 1.666 → 0.503 ms |
| Split resize, p95 | 7.128 → 2.399 ms | 1.719 → 0.364 ms |
| Median startup | 76.024 → 110.792 ms | 200.361 → 377.770 ms |
| Peak working set | 37.820 → 146.543 MiB | 27.855 → 54.656 MiB |

[Workspace benchmark command](../benchmarks/gui/README.md)

[Retained GPU drawing](GUI_CORE.md#rendering-and-animation) ·
[Visual TCSS authoring](GUI_CORE.md#visual-tcss-authoring) ·
[Host-provided framebuffers](GUI_CORE.md#host-provided-framebuffers)

[Widget benchmark](../benchmarks/gui/widget_index.tn) ·
[Responsive component preview](GUI_CORE.md#live-inspector-preview-and-tests)

### Phase 23 · Compositor surfaces and visual layout authoring

**Status** · Portable surface primitives, retained input, project widget
selection, and direct X11 presentation are implemented and verified on the
available ARM and Intel systems. The physical deferrals in Phase 21 apply.

- A compositor can register font measurement and clipped paint callbacks
  for each managed surface. A portable XRGB renderer and the shared bitmap
  font provider link with no C runtime or desktop libraries. The
  freestanding test also checks hosted-C lowering of a managed GUI program.
- A retained single-line editor adds UTF-8 text, caret and selection,
  bounded history, and optional clipboard callbacks to compositor-owned
  surfaces. A host can deliver a complete input-method commit as one edit.
- The visual TCSS Designer selects live project widgets, edits scoped width
  and height, and changes Grid placement. It preserves the working view and
  history when an authored layout fails validation.
- With `TEZZ_GUI_EGL_WINDOW=1`, compatible X11 surfaces present a complete
  retained EGL scene directly. The runtime synchronizes its CPU backing
  only when software access or recovery requires it. Native X11 children
  preserve their clip boundaries. The default path keeps damage-region
  readback for small updates, and Wayland continues to use shared memory.
- In a 1000 × 700 Xvfb comparison on the Intel RTX 3060, a full direct
  update took 4.13 ms and the offscreen readback path took 4.02 ms. This
  establishes direct presentation and exact output in that session.
- Ordinary Win32 windows can present retained Direct3D 11 content under
  native edit and collection windows. The mixed-window contract exercises
  child placement, focus, text selection, parent snapshots, and DXGI loss
  recovery.

[Surface and font contract](GUI_CORE.md#host-provided-framebuffers) ·
[Project layout authoring](GUI_CORE.md#visual-tcss-authoring)

### Phase 24 · Managed compositor execution and input

**Status** · The managed framebuffer contract runs without a C runtime.
Unicode grapheme editing, compositor IME and direct Wayland presentation
are implemented. Native checks cover the available ARM and Intel systems.

- Static AArch64 and x86-64 regression executables run `TzApp` with a
  caller-owned heap, borrowed XRGB surfaces and a manual clock. The
  fixture tests input, layout, damage, surface replacement, frame traces and
  font callbacks. The SDK ships the platform-independent runtime sources.
- Retained single-line editing follows Unicode 17 extended grapheme
  boundaries. Preedit replaces the selected range visually, then commits as
  one undoable edit or cancels. Focus tokens reject delayed compositor
  events. The same editor regression runs in the static framebuffer profile
  on AArch64 and x86-64. The Unicode conformance test covers all 766 official
  vectors.
- With `TEZZ_GUI_EGL_WAYLAND=1`, compatible ordinary windows submit retained
  frames through EGL, with compositor frame callbacks and on-demand CPU
  synchronization. The ARM session verified presentation and fallback with
  software EGL. The Intel RTX 3060 session confirmed hardware presentation.
- The clipped Win32 editor regression checks the first GPU frame, an
  independent native edit repaint during GDI fallback, and recovery. Both
  Windows hosts passed the hardware suite at their current display scale.
- With `TEZZ_GUI_DWRITE_GPU=1`, Win32 retained GPU drawing rasterizes
  compatible opaque color text and emoji through one Direct2D context per
  presenter. Cached textures are reused. Software capture and DXGI loss
  recover from the same text layout.

The cold-frame test generates 16 new text runs in each of 96 frames. These
are the median times across paired runs. Warm cache performance was similar
in both modes.

| Hardware | CPU raster and upload | Direct2D GPU raster |
| --- | ---: | ---: |
| Snapdragon X Elite ARM64 | 8.07–8.33 ms | 5.09–5.37 ms |
| Intel x64 with RTX 3060 | 24.10–26.13 ms | 14.42–14.68 ms |

[Managed framebuffer contract](GUI_CORE.md#host-provided-framebuffers) ·
[Retained editing and IME](GUI_CORE.md#retained-text-fields)

### Phase 25 · Windows shaped text and retained IME

**Status** · Ordinary and translucent retained text uses the opt-in
Direct2D path on Windows. The IMM transport is available for renderer-owned
fields and has controlled message coverage on the available Windows systems.

- DirectWrite supplies shared measurement and layout for single-line
  text. Direct2D rasterizes opaque and translucent text, emoji, and
  shaped runs. Tests compare framebuffer opacity, clipping, cache reuse,
  software replay, and recovery after injected device loss.
- Each Win32 IME preedit or result owns its UTF-8 payload. The runtime
  preserves packet order, binds input to the current focus token, and
  positions native candidate UI from the retained caret. A committed
  result becomes one undoable edit. Native EDIT children keep their own IME.
- Controlled Win32 messages and the retained editor suite cover independent
  caret and selection offsets, late results after focus changes, duplicate
  suppression, bounded queue loss, and ordinary keyboard delivery.
- The SDK includes a resizable retained Unicode input app with native
  clipboard and the optional composition provider.

The matched benchmark draws 16 new mixed ordinary and emoji text runs per
frame, including half-opacity runs. In two cold runs per renderer setting,
the median frame times were as follows. Warm medians stayed within 0.21 ms.

| Hardware | CPU raster and GPU upload | Direct2D raster |
| --- | ---: | ---: |
| Snapdragon X Elite ARM64 | 5.17–5.98 ms | 3.57–3.61 ms |
| Intel x64 with RTX 3060 | 12.68–13.76 ms | 8.02–8.09 ms |

Live Windows language-engine validation needs an active IME profile on
the test system. Phase 26 covers shaped visual editing and the TEZZOS
reference. The hardware deferrals in Phase 21 still apply.

[Retained editing and IME](GUI_CORE.md#retained-text-fields) ·
[Rendering and animation](GUI_CORE.md#rendering-and-animation)

### Phase 26 · TEZZOS boot desktop and cross-platform text

**Status** · The reference desktop boots in firmware mode and after
`ExitBootServices` on QEMU ARM64 and x64. Mixed-direction retained editing
and Linux EGL outline rendering are implemented on their hosted paths.

- The reference uses ordinary TezzNative widgets and a
  freestanding surface. The firmware adapter handles buffered GOP scanout,
  keyboard input, pointer input, and timers. The raw driver validates
  pitches, color channels, allocation sizes, and write bounds.
- The QEMU x64 profile uses the native i8042 keyboard and mouse controller.
  ARM64 uses VirtIO MMIO input queues with the RAM framebuffer. The tests
  drive the same visible editor and controls before and after handoff.
- DirectWrite and Pango expose distinct visual edges at a directional
  boundary. Retained controls use those edges for navigation, pointer
  selection, highlighting, and IME preedit geometry.
- The opt-in EGL outline path generates four-sample GPU coverage for
  compatible Pango text. Raster tests cover hollow glyphs, translucency,
  clipping, cache reuse, software replay, and context recovery.

Physical TEZZOS board support still needs kernel device enumeration,
memory ownership and interrupt-driven drivers. Live Windows language-engine
validation still needs an active IME profile. macOS, touchscreen verification,
and physical mixed-DPI monitor moves remain deferred.

[TEZZOS build and driver verification](TEZZOS_GUI.md) ·
[Retained editing and IME](GUI_CORE.md#retained-text-fields) ·
[Rendering and animation](GUI_CORE.md#rendering-and-animation)

## Desktop foundation · Phases 1–5

| Phase | Work | Acceptance |
| --- | --- | --- |
| 1. Stylesheet contract | Adopt `.tcss`, document supported syntax and diagnostics, and convert the theme example. | A TezzNative app loads the theme from disk. Invalid input returns an error with a byte offset. Existing flex classes continue to work. |
| 2. Layout | Keep the retained row and column Flex layout and add Grid in TezzNative. Implement track sizing, gaps, explicit placement, spans, and deterministic automatic placement. | A single example nests Grid and Flex. Tests cover geometry, cascade, overflow, and resize. |
| 3. Shared desktop backend | Move Linux display services into the reusable hosted GUI runtime. Build Network Meter from one `.tn` entry point on each supported architecture. | Windows and Linux packages run the same TezzNative app. Verify theme, input, active adapter counters, window presentation, and exit. |
| 4. Application framework | Extend reusable controls, theming, text and IME, dialogs, clipboard, accessibility, and multi-window support through the shared API. | Run representative TezzNative apps and accessibility checks per supported backend. Publish platform capabilities and limitations. |
| 5. Distribution | Package matched native runtimes and application assets. Publish only verified artifacts with checksums. | Fresh Windows MSI and Linux package installs launch from desktop menus. Keep installed SDK and standalone packages independently usable. |

### Foundation delivery notes

#### Phase 1 complete

`.tcss` is the on-disk stylesheet format. The loader bounds input and reports
read or syntax errors. The SDK stages `.tcss` with the examples.

#### Phase 2 complete for the documented TCSS subset

Grid track sizing, placement, spans, and nested Flex run in TezzNative. Tests
check cascade order, invalid placement, sizing, resize, and pointer interaction
in the themed notification settings example.

#### Phase 3 complete for Windows and the Linux X11 baseline

Network Meter shares one `.tn` source across both operating systems. The
Linux desktop runtime supplies framebuffer presentation, input, resize,
overlay appearance, and native adapter counters. The standalone C application
has been retired. XWayland uses a reflective rim without desktop sampling.

#### Phase 4 · Shared desktop features and platform gaps

Linux X11 now supports independent windows on the same GUI thread. Each
window owns its framebuffer, input queue, resize state, and close guard.
X11 uses RandR monitor geometry for per-window DPI, anchored to the desktop
preference from XSETTINGS or `Xft.dpi`. Moving between monitors or changing
the topology updates the DPI and resizes windows created in logical units.
Tests cover fixed-pixel windows, framebuffer preservation, and monitor removal.
Network Meter was tested by dragging it between mixed-density virtual displays.
XWayland keeps the desktop DPI so the compositor handles display scaling.

Linux X11 supports styled Unicode text and optional Pango shaping. Tests cover
Arabic joining, Devanagari bounds, and mixed writing directions. The X11 input
method delivers committed Unicode scalars and can expose preedit snapshots to
TezzNative when the active input method offers callbacks. The Unicode input
example draws those snapshots and supports copying and pasting UTF-8. A
controlled XIM server verified that Japanese composition is drawn separately
and becomes committed text. Desktop IME compatibility still needs broader
testing.

The X11 clipboard interoperates with other clients, including incremental
transfers for large copies. The optional XDG portal provides file open, save,
and folder selection. AT-SPI exposes retained panels, labels, and buttons. An
external accessibility client verified the hierarchy, control names and bounds,
activation, and live label updates.

X11 message dialogs use the shared framebuffer and event loop. Tests cover
safe defaults, guarded-close confirmation, and input isolation from the
owner. Pango builds preserve color emoji alongside styled text, with matching
measurements and clipped compositing.

X11 plain-text controls now share the Windows-facing `fb_edit_*` and
`tzgui_edit` APIs. They support single-line, multiline, read-only, and password
fields, Unicode selection, clipboard shortcuts, and bounded undo and redo.
The native form and retained notes examples exercise the shared text controls.

X11 lists and trees now use the shared collection API for all six modes.
Tests cover keyboard and mouse selection, branch expansion, independent
checkboxes, style updates, and removal of deeply nested branches.

AT-SPI exposes the X11 editors and collection rows. Assistive clients can
read and edit Unicode text, move the caret, change selections, activate list
items, expand branches, and toggle checkboxes. Password fields expose
masking glyphs. Live tests use the TezzNative notification settings example
and a form with both regular and password fields.

Windows styled text and native text layers render color emoji through
DirectWrite and Direct2D. The framebuffer test checks the rendered glyph
colors, clip bounds, and consistent measurement, and the layer test checks
color on a translucent text layer.

X11 rich-text fields share the Windows-facing edit API for formatting,
typing styles, undo and redo, and RTF import and export. The X11 backend
preserves supported styles on the clipboard and exposes formatting runs
through AT-SPI. Rich Notes uses an accessible TezzNative toolbar on X11
and the native menu on Windows.

Native Wayland supports ordinary desktop windows without XWayland.
The framebuffer runs through XDG shell and Wayland shared memory.
The backend integrates native input, retained accessibility, clipboard,
and dialogs. Native Wayland uses the shared Linux editor for single-line,
multiline, password, and rich-text controls. Rich Notes supports keyboard
navigation, accessible formatting, undo and redo, and RTF exchange.
The native Wayland editor checks pass on Linux ARM64, x86-64, and i386.
Rich Notes also passes native executable and bytecode checks under Weston
with keyboard and styled clipboard input from separate clients.

Wayland also uses the shared Linux collection controls for all six list and
tree modes. The Notification Settings example exercises pointer and keyboard
selection, Tab focus, branch expansion, and independent checkboxes under
Weston in native and bytecode runs. AT-SPI exposes the controls and their rows.

Wayland routes touch to native editors, lists, and trees. Taps move the
caret or select a row, drags select text, and vertical swipes scroll these
controls where applicable. Weston tests cover a touch-only seat, gesture
cancellation, and raw touch events outside native controls.

The native Wayland editor exchanges UTF-8 surrounding text with input
methods that use `text-input-v3`. It validates deletion boundaries and
applies replacement batches as one undo step. Password fields withhold
surrounding text. The Weston protocol fixture checks Unicode replacements,
selection and formatting preservation, serial ordering, and password privacy.

Network Meter supports native Wayland overlays through layer shell and
viewporter. It uses a translucent body with a reflective rim and accepts
mouse and touch drags within its selected output. X11 and XWayland provide
the fallback on desktops without the required Wayland protocols.

Broader Wayland compositor coverage remains open. Physical mixed-DPI
monitor moves, touchscreen verification, and the macOS backend are deferred.

#### Phase 5 standalone distribution verified locally

The Windows and Linux packages carry the matched runtime. The Linux 32-bit
package uses hosted C lowering from the same `.tn` entry point. The current
Linux Network Meter packages require glibc 2.43 or newer. Broader SDK packaging
and release promotion are tracked in Phase 13.
