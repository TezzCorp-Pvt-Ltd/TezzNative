# Changelog

Entries are grouped by SDK version. A release entry documents format and feature
coverage. Experimental features and source-build measurements carry their own
support notes.

## v1.0.0

**Current SDK release.** Release channel `release`, SDK API `v1`.

### Desktop, runtime and bootstrap checks

- Direct shared-library calls now exchange records with floating-point
  fields and borrowed pointers. Generated adapters can register named
  callbacks that accept and return records.
- Linux audio uses the system ALSA library on demand. The default PCM
  device handles mono playback and capture. No audio library is loaded
  during compiler startup.
- The [bootstrap compiler](TEZZ/compiler/README.md) now resolves relative
  imports, checks typed calls and records, and emits C11 for its own source.
  Two successive standalone builds reproduced the same C and matching
  executables per target across five Windows and Linux configurations.
  The full SDK still uses the production C compiler.
- Machine-wide Windows rollback passed on ARM64. The [desktop test record](docs/DESKTOP_SPEECH_CHECKS.md)
  covers Windows, X11 and Wayland and documents speech limitations.

### Direct C library imports

- `tezzc run --native` and `tezzc buildexe` accept
  [`--link symbol=library`](docs/C_ABI.md#direct-shared-libraries) on Windows
  x86, x64 and ARM64 and Linux x64 and ARM64. Native executables can call
  shared libraries with scalars, borrowed pointers and plain integer records.
- The compiler checks exports and provider conflicts on every linked build.
  Windows rebuilds can reuse a locked runtime DLL when its contents match
  the SDK. A different locked DLL still fails the build.

### Windows networking and native calls

- The x86 compiler uses the shared C signature inventory and consumes
  floating-point results from the x87 stack. HTTP and WebSocket records
  preserve TezzNative field offsets on 32-bit Windows.
- Schannel clients can restrict trust to one self-signed endpoint for a
  dedicated process. See [TLS setup](docs/TLS.md) and the
  [platform checks](docs/NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging).
- Added HTTP/2 and HTTP/3 session recovery tests after a timeout,
  response limit or rejected pin.

### TCSS Designer and Nova desktop

- The Designer palette includes toggles, checkboxes, radio options,
  sliders, and progress indicators. Preview components export the
  configured values, groups, ranges, and steps as TezzNative source.
- Nova supports minimizing, maximizing, and restoring windows using
  the title bar, keyboard, and taskbar.
- Added structural editing and TezzNative source export for preview
  components. Add, move, or remove widgets and edit captions with their
  own undo history.
- Added Nova window resizing with a live outline, Escape cancellation,
  and retained text when the framebuffer surface changes size.
- The TCSS Designer navigates the mounted widget hierarchy and can edit
  the active media rule for a selected widget.
- Added headless KWin checks for native controls, layer-shell overlays,
  fullscreen restore, and direct EGL presentation.
- Nova accepts USB boot keyboards and mice connected after boot and
  releases held input when a device is unplugged.
- Resize a selected project widget by dragging its corner in the TCSS
  Designer. Releases save both dimensions to the current edit history as
  one step. Escape cancels the preview, and Save writes the stylesheet.
- Added headless Mutter coverage to the Wayland test runner for retained
  bidirectional input and direct EGL presentation.
- The separate x64 TEZZ-OS Nova release adds overlapping Notes and System
  windows, title-bar dragging, Alt+Tab and taskbar switching, and isolated
  input focus for each window.

### TEZZOS reference desktop and text rendering

- Added a freestanding TEZZOS reference desktop for x64 and ARM64. It
  accepts firmware keyboard and pointer input and can take over the
  framebuffer and native seat on the tested QEMU boards after boot services end.
- Retained single-line text fields follow visual caret positions in mixed
  writing directions. Windows uses DirectWrite and Linux uses Pango for
  hit testing, keyboard movement, and selection ranges.
- Linux EGL can rasterize supported outline text with multisampling on the
  GPU. Textures retain translucent coverage, and routine context recovery
  can replay from the CPU font renderer.

### Desktop printing and service discovery

- The Windows print dialog initializes its paper size from the TezzNative
  document when the default printer supports a matching form. Printer defaults
  stay intact between jobs.
- Print preview announces page changes, cancellation, and successful submission
  through UI Automation and AT-SPI. Windows checks returned page ranges before
  opening a spool job and distinguishes the print driver's cancellation result.
- Added physical page sizes, reusable pagination, native-font page rendering,
  a navigable preview, and PDF export that commits after the document is complete.
- Added print submission through the Windows standard print dialog and the Linux
  XDG Print portal. Applications can tell cancellation, service absence, and
  output failure apart.
- Linux file and print dialog capability flags follow the portal interfaces
  available in the current session. The SDK includes a printable report example.

### Live GUI tools and tests

- Renderer-owned text fields can opt into Windows IMM composition. Each
  queued preedit or result carries its own text and focus token. Commits
  apply as one undoable edit. The SDK includes a retained Unicode input example.
- Managed framebuffer apps now link and run without a C runtime or desktop
  libraries. The SDK includes the caller-owned heap and bitmap font providers.
- Retained text fields edit by Unicode 17 grapheme clusters and accept
  compositor IME preedit, commit, and cancellation. The native snapshot adapter
  supports compatible Linux input methods.
- Win32 native editors repaint inside their clipped region on the first
  frame and during hardware fallback and recovery.
- Added project-widget selection and scoped width, height, and Grid placement
  editing to the TCSS Designer. Layout validation keeps the last working view.
- Added a retained single-line UTF-8 editor with selection, undo and redo,
  host clipboard callbacks, and input-method commits for custom surfaces.
- Added replaceable font callbacks for managed surfaces and a freestanding
  XRGB fill and bitmap text contract.
- The visual TCSS Designer can render a project's preview component with
  unsaved stylesheet edits. The full-app preview can wait for the first
  rendered frame and open the app's live inspector.
- Added a managed framebuffer interface for compositor-owned surfaces, with
  caller-supplied memory, input, clock, and damage reporting.
- Reworked the TCSS Designer and audio controls preview with responsive
  panels, clearer typography, and scrollable content. The preview discovers
  companion TCSS automatically, and new GUI projects include that stylesheet.
- Native text inputs now follow retained layout, clipping, and DPI changes.
  Sliders and progress indicators reserve separate space for their captions,
  and slider pointer handling uses the painted track in both writing directions.
- Added opt-in GPU drawing of retained widget geometry and native text
  textures with software recovery on Windows and Linux.
- Component previews now exercise the standard retained controls. Whole-app
  preview runs native editors, menus, data grids, and custom components.
- Added a visual TCSS editor with responsive preview, validated edits,
  undo and redo, and conflict-aware saves.
- Component preview reflows at the current window size, applies TCSS classes
  and responsive Grid rules, and watches additional project files. Valid
  stylesheet edits keep component state and invalid edits keep the last
  usable appearance.
- Preview detects edits, removal, and recreation of large watched assets.
  File checks run on a worker and read filesystem metadata.
- Added a live desktop inspector with widget picking, overflow diagnostics,
  resolved TCSS provenance, repaint regions, and frame history.
- Added `tezz gui preview` with compatible TezzNative code reload,
  host-owned component state, and an explicit restart for schema changes.
- Added `tezz gui test` with a manual clock, synthetic input, widget
  assertions, and deterministic PPM comparison. New GUI projects include
  a preview component, a widget suite, and commands for running both.

### Retained layers and frame pacing

- Windows retained GPU drawing can use Direct2D for ordinary and color
  text at any opacity, with shared measurement and software recovery.
- Added opt-in direct EGL presentation for ordinary Wayland windows, with
  compositor frame callbacks and shared-memory fallback for native controls.
- Added opt-in direct EGL presentation on compatible X11 windows, with
  on-demand CPU synchronization and software recovery.
- Ordinary Win32 windows can keep native editors and lists above the
  retained Direct3D 11 surface. Parent snapshots preserve the live GPU frame.
- Linux retained GPU drawing and readback are limited to the changed region.
  A matched Workspace benchmark measures software and GPU paths with a
  100,000-row data model.
- Retained widget lookup uses an ID index with stable handles across storage
  growth and slot reuse. Large stacking and layout orders use merge sorting,
  and nested clipping reuses the ancestor scroll translation.
- Added image, rounded shape, and UTF-8 text layers to X11 and Wayland, with
  clipped scaling, retained textures, and software compositing.
- Added optional EGL layer composition on Linux and retained Direct3D 11
  rendering on Windows with fallbacks for device failure.
- Added display-paced layer transitions for opacity, position, scale, and
  color. Managed windows follow the system reduced-motion preference.
- Reduced Wayland shared-memory updates by reusing untouched buffer
  regions during ordinary retained repaints.

### Responsive controls, localization, and input

- Added TCSS control presets, resolved layout and clipping inspection, and
  winning declaration and theme token locations.
- Added UTF-8 message catalogs, plural and ordinal rules, precise decimal
  formatting, time-zone-aware dates, and locale-aware grid sorting and search.
- Added gesture callbacks for touch pinch, trackpad pinch and scroll, and
  Windows pen strokes with pressure, eraser, and cancellation events.
- Preserved virtual grid cell identity and retired stale MSAA providers
  when ordinary retained controls are removed.

### Windows GUI SDK refresh

- Added native Win32 windows and console-free GUI executables, retained
  layout and scrollbars, reusable CSS class styling, Unicode text fields,
  and a draggable tray-based network meter.
- Added native menus and keyboard shortcuts, Unicode file and folder
  pickers, guarded window closing, and DPI-aware resize limits.
- Added native Rich Edit fields with selection, character formatting,
  undo and redo, and RTF export.
- Added transactional RTF open and Explorer file drops for native
  Windows windows and text controls.
- Added independent Windows top-level windows with their own framebuffers,
  controls, menus, resize events, and close handling.
- Added native retained text fields that follow layout, scrolling, inherited
  state, and keyboard focus order.
- Added Windows accessibility for retained labels, buttons, and named panels,
  including nested groups, names, states, focus, and button activation.
- Added native Windows list and tree controls with keyboard navigation,
  selection, expandable branches, and Windows UI Automation.
- Added extended list selection and tree checkboxes with stable item IDs,
  selection queries, and change events.
- Added tree row range selection, independent of optional checkboxes, with
  Ctrl and Shift gestures and a programmatic selection API.
- Added live colors, fonts, row sizing, and caption styling for native
  Windows lists and trees, with system palette support in high contrast.
- Exposed the full tree row selection to Windows UI Automation,
  including additive selection, selection change events, and collapsed rows.
- Added optional Direct3D 11 framebuffer presentation with dirty-rectangle
  uploads and GDI fallback for native child controls and unavailable hardware.
- Added per-window image layers with partial pixel writes, z-order, opacity,
  and Direct3D 11 compositing with a GDI fallback.
- Added procedural GUI layers for GPU-rendered rounded panels, gradients,
  and borders with live style changes and a cached GDI fallback.
- Added cached UTF-8 text layers for Windows GUI compositing and local
  clipping for image, shape, and text layers.
- Made Network Meter narrower with a rounded translucent background that
  follows Windows appearance. The MSI includes its executable, runtime,
  and Start menu shortcut.
- Added a clear liquid-glass center with a refracting rim to Network Meter.
  Standalone packages are available for Windows and Linux on ARM64, x64,
  and x86.
- Added `.tcss` themes with retained Flex and Grid layout. The Linux X11
  framebuffer backend now builds Network Meter from the shared TezzNative source.
- Enabled independent windows, live desktop DPI, resize limits, and guarded
  closing on Linux X11 through the shared TezzNative window API.
- Enabled Linux styled Unicode text with native fonts and X11 input-method
  commits. Added a TezzNative demo for entering and drawing Unicode text.
- Added optional complex-script shaping and bidirectional text, X11 IME
  composition callbacks, UTF-8 clipboard interoperability, XDG file selection,
  and AT-SPI support for retained panels, labels, and buttons.
- Added X11 message dialogs with guarded-close confirmation and color emoji
  rendering when a compatible Pango build and color font are available.
- Added X11 per-monitor DPI with RandR, including logical window resizing,
  fixed pixel dimensions, and live monitor changes.
- Added X11 editable text fields with Unicode input, clipboard, selection,
  password masking, and undo and redo for plain text.
- Added X11 lists and trees with single and multiple selection, branch
  expansion, independent checkboxes, and the shared collection style API.
- Exposed X11 edit fields, lists, and trees through AT-SPI, including
  accessible text editing and masked password values.
- Added X11 rich-text editing with character styles, formatting undo, styled
  clipboard transfers, RTF import and export, and accessible format runs.
- Added a native Linux Wayland backend for ordinary windows, with
  framebuffer presentation, output scaling, and guarded close.
- Added native Wayland text controls for single-line, multiline, password,
  and rich-text editing, with styled clipboard transfers and AT-SPI.
- Added native Wayland lists and trees with single and multiple selection,
  independent checkboxes, keyboard navigation, shared styles, and AT-SPI.
- Added touch support for native Wayland text fields, lists, and trees,
  including caret placement, text selection, row activation, and scrolling.
- Added surrounding text and Unicode-aware input-method replacements for
  native Wayland editors, with one-step undo and password privacy.
- Added native Wayland overlays with layer shell, including Network Meter's
  rounded translucent body, desktop appearance, and mouse or touch dragging.
- Documented the TezzNative desktop API version and added per-window capability
  discovery for Win32, X11, and Wayland. Added reproducible desktop checks and
  a reference-app performance baseline.
- Added keyed GUI components with growable widget storage, owned text and
  state, focus scopes, and pointer capture. Calculator and Notification
  Settings now use the shared application loop with coalesced resize and paint.
- Added window-scoped and component-scoped timers, UI-thread worker completion,
  and custom painting for ordinary windows and overlays.
- Fixed native Linux x64 code generation across syscall-backed calls and
  corrected the pointer arguments for print calls lowered through hosted C.
  Wayland now submits resized buffers without waiting on an old frame and
  restores the previous window size when the compositor leaves it unspecified.
- Added Windows color emoji rendering for styled framebuffer text and native
  text layers through DirectWrite and Direct2D.
- Enabled native Windows x86 GUI executables with the matching 32-bit SDK.
- Changed the formatter default to four spaces per block. Existing
  two-space source remains supported.

### Language and compiler

- Added the indentation-based core with functions, typed declarations and
  inference, booleans, fixed-width numeric types, arrays, structs, enums,
  imports, and compile-time size and alignment queries.
- Added static name, type, and arity checks, diagnostics with source locations,
  explicit casts, and scoped unsafe memory operations.
- Added class inheritance and virtual dispatch, generics, traits, and scoped
  ownership checks as beta extensions.
- Added `async fn`, `await`, typed futures, async methods, cancellation, and
  blocking-operation offload on supported runtime paths.
- Added bytecode execution and native PE and ELF builds on verified targets.
  C ABI support includes extern functions, header generation, structured ABI
  manifests, and verification. The CPython wrapper generator covers selected
  primitive and borrowed-buffer signatures.
- Added the TezzNative bootstrap lexer. The production compiler is the C
  implementation in TEZZC.

### SDK and developer tools

- Added the `tezz` project CLI and `tezzc` compiler workflow for checking,
  bytecode execution, native builds, formatting, lint, diagnostics, and local
  web serving.
- Added installed SDK module lookup, project version pins, shared package
  caching, first-party package checksums, dependency locks, and release manifests.
- Added Windows x64, x86, and ARM64 MSI distribution and Linux x64 and ARM64 SDK
  archives with SHA-256 verification. Published Linux SDKs require glibc 2.41+.
- Added VS Code syntax, snippets, `.tn` file icons, and LSP integration.
  The extension has separate versioning.

### Standard library and networking

- Added core math, text and UTF-8 operations, collections, JSON, file and
  directory I/O, paths, subprocesses, and time utilities.
- Added TCP, UDP, TLS, HTTP/1.1–3, and WebSocket APIs on tested targets.
  HTTP/2 and HTTP/3 depend on the matching runtime provider.
- Added in-process actors with mailbox matching, restart supervision, and
  OTP-style application helpers.
- Added platform-specific GUI and systems APIs, plus prototype native
  speech synthesis and recognition.

### Experimental AI and accelerator work

- Added typed tensors, runtime shapes, strided views, mixed precision,
  autograd, optimizers, and dense, convolutional, recurrent, and attention layers.
- Added selected CPU, CUDA, CPU/GPU training, Direct3D 12, DirectML, and ONNX
  inference paths. Coverage is operator-, model-, and device-specific.
- Added selected GGUF import paths, dense decoder archives, routed-expert
  caching, quantized weights, and checkpoint workflows. These capabilities and
  their benchmarks are documented in [local AI verification](docs/LOCAL_AI_VERIFICATION.md).
  Recent source-build features can require building the compiler and providers
  from source.

### Known limits

- Hosted Windows x86 projects use bytecode by default. Native x86 has a
  freestanding profile. macOS output has cross-build coverage only.
- Distributed actor scheduling and hot module replacement remain open.
- Token agreement varies with the model and backend. The December 6 source-build
  benchmark excluded native Intel x64 WSL after a prompt-token mismatch.
- NPU training and same-host multi-CUDA verification are deferred. NPU and
  integrated GPU smoke tests cover separate inference and tensor paths.
- Full self-hosting and production-scale LLM serving remain in development.

[Install v1.0.0](https://tezznative.org/download/) ·
[Release history](https://tezznative.org/versions/) ·
[Platform support](docs/PLATFORM_SUPPORT.md)
