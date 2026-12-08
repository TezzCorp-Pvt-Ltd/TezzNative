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

### Phase 4 in progress

Linux X11 now supports independent windows on the same GUI thread. Each
window owns its framebuffer, input queue, resize state, and close guard.
The desktop DPI is read from XSETTINGS or `Xft.dpi`, with live notifications
and framebuffer resize for windows created in logical units. The runtime
test exercises these behaviors, and the two-window TezzNative example uses
the same API on Windows and Linux.

Linux X11 now renders styled UTF-8 text through Fontconfig and FreeType when
available. The X11 input method delivers committed Unicode scalars to the
focused window. The Unicode input example exercises that same event and text
API in TezzNative.

Next gates are complex-script shaping, application-drawn IME preedit,
clipboard and file dialogs, and accessibility. Native Wayland, macOS, and
per-monitor scaling require their own platform gates.

### Phase 5 standalone distribution verified

The Windows and Linux packages carry the matched runtime. The Linux 32-bit
package uses hosted C lowering from the same `.tn` entry point. Complete Phase
4 platform gates before promoting those APIs in a full SDK release.
