# TezzNative GUI implementation plan

TezzNative applications define the widget tree, layout, interaction, rendering policy, and application logic in `.tn`. `.tcss` styles retained widgets through the standard library. The TEZZC runtime provides reusable operating-system primitives for windows, input, presentation, fonts, and native services.

| Phase | Work | Acceptance |
| --- | --- | --- |
| 1. Stylesheet contract | Adopt `.tcss`, document supported syntax and diagnostics, and convert the theme example. | A TezzNative app loads the theme from disk. Invalid input returns an error with a byte offset. Existing flex classes continue to work. |
| 2. Layout | Keep the retained row and column Flex layout and add Grid in TezzNative. Implement track sizing, gaps, explicit placement, spans, and deterministic automatic placement. | A single example nests Grid and Flex. Tests cover geometry, cascade, overflow, and resize. |
| 3. Shared desktop backend | Move Linux display services into the reusable hosted GUI runtime. Build Network Meter from one `.tn` entry point on each supported architecture. | Windows and Linux packages run the same TezzNative app. Verify theme, input, active adapter counters, window presentation, and exit. |
| 4. Application framework | Extend reusable controls, theming, text and IME, dialogs, clipboard, accessibility, and multi-window support through the shared API. | Run representative TezzNative apps and accessibility checks per supported backend. Publish platform capabilities and limitations. |
| 5. Distribution | Package matched native runtimes and application assets. Publish only verified artifacts with checksums. | Fresh Windows MSI and Linux package installs launch from desktop menus. Keep installed SDK and standalone packages independently usable. |

## Current status

### Phase 1 complete

`.tcss` is the on-disk stylesheet format. The loader bounds input and reports
read or syntax errors. The SDK stages `.tcss` with the examples.

### Phase 2 complete for the documented TCSS subset

Grid track sizing, placement, spans, and nested Flex run in TezzNative. Tests
check cascade order, invalid placement, sizing, resize, and pointer interaction
in the themed notification settings example.

### Phase 3 complete for Windows and the Linux X11 baseline

Network Meter shares one `.tn` source across both operating systems. The
Linux desktop runtime supplies framebuffer presentation, input, resize,
overlay appearance, and native adapter counters. The standalone C application
has been retired. XWayland uses a reflective rim without desktop sampling.

### Phase 4 · Shared desktop features and platform gaps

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

Broader Wayland compositor coverage, cross-output overlay movement, and
the macOS backend remain open. macOS verification is deferred.

### Phase 5 standalone distribution verified

The Windows and Linux packages carry the matched runtime. The Linux 32-bit
package uses hosted C lowering from the same `.tn` entry point. Complete Phase
4 platform gates before promoting those APIs in a full SDK release.
