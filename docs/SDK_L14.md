# TezzNative development kit 1.0.0-r17-l14

Private Windows x64 preview for authorized developers. Build and test TEZX applications offline. The SDK targets TEZZOS x86-64 ABI 1.0 and services 1.1. The included SDK VM is a disposable test system with a small set of capabilities. It cannot install an application on a laptop.

Rebuild applications that use `core.state` or `GuiKitPaint`. Store and change records carry a private delivery number. Pass the original change from each poll to `finish`, including on retries. The painter now caches built-in glyph runs between frames. Call `gui.kitpaint.invalidate` when dropping a cached record. This invalidates presentation and hit testing until the next successful preparation. The compiler and TEZX service ABI are unchanged.

For localized labels, import `core.messages`. Supply a zero-initialized `MessageTable` per selected locale, then add NUL-terminated UTF-8 strings with a nonnegative integer key and layer `MESSAGE_DEFAULT`, `MESSAGE_LANGUAGE` or `MESSAGE_REGION`. A successful `lookup(key)` returns an owned copy of the most specific entry, including an intentionally empty translation. Check the result before reading it. Each table holds 32 entries with up to 127 bytes of text each. Duplicate key/layer pairs and invalid UTF-8 fail without replacing prior entries. The application selects and loads the resources. This portable API does no file access, plural selection or locale detection.

For a Windows glass window, keep distinct source, prepared and display buffers. Pass the changed source area and the independently invalidated controls to `gui.hostglass.prepare_frame`. Set `allow_device` only for a warmed device. Check the result before using its damage rectangle and setting `style.prepared` on the drawing call. An exposed window can have full foreground damage and empty background damage. Report both the old and new positions of moving content. Reset the record when replacing buffers at the same address. Use the opaque or contrast path directly when transparency is disabled.

## First project

The Windows gallery calls `offload(gui.hostglass.warm_surface(392,272))` and `gui.hostglass.refresh_ready` to keep drawing CPU tiles during setup. On a large surface, check `gui.hostglass.warm_before_content`, start the same job with the real width and height, prepare the background on its owner, then join on the renderer before calling `refresh`. Pass only dimensions to the job. Avoid waiting on a UI event handler. Join before closing the shared renderer. A real device failure triggers CPU repaint and suspends acceleration for the surface until recovery. Portable apps use `gui.kitbatch.refresh_glass`. See the [TEZZOS porting checklist](docs/TEZZOS_PORTING.md) for integration boundaries and acceptance tests.

This kit adds Bengali glyph recipes, modal accessibility semantics, stricter borrow checks and TEZX task cleanup. The compiler omits task stacks when the only scheduler operation is sleep. Absolute deadlines use nanosecond units while actual timer resolution depends on the guest. Rebuild the app and its dependencies together and use the paired runtime.

Use Python 3.11 or newer, the Microsoft Visual C++ x64 runtime and Windows with x64 execution support. Put qemu-system-x86_64 on PATH for guest tests. The kit supplies TEZZC, the TezzNative libraries, the Windows runtime and the test guest. No checkout, C toolchain or registry connection is required. The tools compile and run code locally. Use trusted projects.

Compare the archive's SHA-256 with the maintainer's copy before opening it. Extract the whole archive into a fresh directory. Keep output and project files outside TEZZOS-SDK. From the extracted kit's parent in PowerShell, run the following commands. For an additional integrity check, supply the separate inventory hash with `doctor --pin HASH`.

~~~powershell
$dev = (Resolve-Path .\TEZZOS-SDK\tezz-dev.cmd).Path
& $dev doctor
& $dev new "Queue demo" --template panel --id local.queue
Set-Location "Queue demo"
& $dev diagnostics main.tn --target tezzos-x86_64 --json
& $dev build . --optimize --repro-check
& $dev test . --optimize --event 1004 --svg playing.svg
& $dev package . --optimize --repro-check
& $dev inspect out/app.unsigned.tez
~~~

The panel starts paused. Event 1004 activates Play. Expect two frames, one consumed event, a Playing status and a Pause button. The event changes only application state. The headless guest records validated controls. Its SVG is an approximation of the last frame.

## Edit, run and debug

~~~powershell
& $dev preview component.tn --width 392 --height 360 --watch
~~~

Open `build/preview/preview.html` and edit the heading in `component.tn`. The host and TEZX app share this component. Stop the watcher with Ctrl+C, then run `& $dev test .` to compare the changed guest labels. The kit renderer and the OS display-list presenter share geometry but use different styles. The example bridge supports labels and buttons. See [live preview](docs/SDK_PREVIEW.md).

~~~powershell
& $dev debug model.tn --break-line 6 --watch total --json
& $dev profile model.tn --runs 5 --json
& $dev diagnostics model.tn --json
$symbols = Get-Content out/app.tezdbg -Raw | ConvertFrom-Json
& $dev resolve out/app.tezx --rva $symbols.ranges[0].start_rva
~~~

The independent hosted exercise `model.tn` computes 42. Use `--interactive` for a line probe that pauses. Hosted measurements include process launch. See [editor diagnostics, probes and profiling](docs/SDK_INSPECT.md). The TEZX guest supports matching image and source-map inspection. Interactive kernel debugging and TEZX instruction stepping remain separate work.

## Templates and package handoff

| Template | What the guest checks |
|---|---|
| panel | TezzKit layout, focus, Tab, reverse Tab, Enter and click commands. Window mode is automatic. |
| window | A minimal direct display list. Use `--event 1002` to change its greeting. |
| console | Exact standard output and exit 42. |
| threads | Child thread creation and join with exit 42. |
| service | Readiness and bounded shutdown with simulated service grants. |

`build` emits `out/app.tezx` and `out/app.tezdbg`. `package` also writes an unsigned TEZ2 draft. Keep the source map paired with its image. A draft is neither an OS update nor an installation grant. Review the app ID, manifest, resource list and requested rights. Change the expectations in `tezz.json` when the program's expected output changes. Use `test` for assertions and `run` to inspect guest results. Keep test and release keys outside projects. Optional signature verification uses the Python cryptography package and the lower-level `tezsdk.cmd` driver documented in the bundled `TEZX.md`.

## Upgrade and rollback

Run the new kit's launcher with a compatible v1 project and a new sibling destination.

~~~powershell
& $dev upgrade . "..\Queue upgraded" --app-version 0.2.0
& $dev test "..\Queue upgraded" --event 1004
~~~

The upgrader validates the prior SDK profile, manifest and OS bindings, then stages root-level .tn sources, declared resources, the manifest, current bindings and a new SDK lock. It builds twice, checks executable and symbol equality and inspects a new unsigned package before publishing. Only use this migration for projects with root-level sources and declared resources. Nested source trees, editor state, unrelated files and old outputs stay in the original. The optional app version must increase. Use the original kit and original project to roll back. A lock mismatch never triggers an automatic download.

## Offline reference

The archive contains `API.md` for OS calls, `TezzKit.md` for portable declarations, the complete library in `lib/`, [trees and pickers](docs/TEZZCHOICES.md), [actions](docs/TEZZACTIONS.md) and examples in `examples/`. Use `bin/tezzc.exe lsp --stdio` for the language server. The editor and command line must select the same extracted SDK. See the accompanying license and notices before sharing.

## Windows gallery

To explore the larger control set, run the Windows gallery from a fresh example directory. The platform identifier `x86_64-windows` maps to the TEZZC flag `--target x86_64`. The project driver selects `tezzos-x86_64` for TEZX. Use the following in a new PowerShell session from the extracted kit's parent.

~~~powershell
$sdk = (Resolve-Path .\TEZZOS-SDK).Path
$env:TEZZ_SDK_ROOT = $sdk
$env:TEZZ_SDK_DIR = $sdk
$folder = New-Item -ItemType Directory -Path .\Gallery -ErrorAction Stop
Set-Location $folder.FullName
Copy-Item "$sdk\bin\tnrt.dll" .
& "$sdk\bin\tezzc.exe" buildexe "$sdk\examples\gallery_window.tn" gallery.exe --target x86_64 --verify --repro --ir-opt=all
if ($LASTEXITCODE -eq 0) { .\gallery.exe }
~~~

The thirteen other examples run without a visible window. Each returns zero on success. See [text exchange](docs/TEZZEXCHANGE.md) for the clipboard provider, [reactive captions](examples/scene_caption.tn) for UTF-8 state, [glass surfaces](examples/kit_glass_surface.tn) for partial redraw, [moving content](examples/kit_backdrop.tn) for cache updates and [device fallback](examples/kit_glass_provider.tn) for recovery.

## Interactive material checks

In the Windows gallery, move the pointer across the window and press a button. The highlight follows the last pointer position sampled in each event batch. Pressing reverses its direction. Use F2 for light or dark, F3 for high contrast, F4 for economy mode, F5 for reduced motion and F6 for opaque surfaces. Each key toggles its own preference. Escape dismisses the active dialog or exits.

[gui.kitmotion](lib/gui/kitmotion.tn) uses a provider's monotonic microsecond clock and refresh rate. The sample uses a nominal 60 Hz. Call `configure` when the policy changes. Keep user preferences separate from the cost tier. A return of 1 from `observe` requests a background rebuild before the next paint. A zero `delay` means no animation timer is needed. Clear retained artwork when permission is revoked.

## Moving backgrounds

The gallery moves a light behind the upper edge as the pointer crosses the window. The surface owner supplies the artwork and a separate prepared plane. Keep a zero-initialized `GuiKitBackdrop` for each pair. Call `gui.kitbatch.refresh_glass` with an increasing positive serial and a source rectangle covering both the previous and new extent of changed content. The source and target are disjoint contiguous XRGB buffers. Units for both capacities are pixels. Keep the target intact between calls.

Use only a successful refresh. Set `prepared` on the copy of the style used for the foreground. Combine `glass_damage` for the accepted serial with any changed controls before calling `redraw_glass`. That rectangle includes both the tray's filter radius and the extra footprint of controls reading the prepared plane. A frame gap, changed material, new dimensions or new buffer addresses force full preparation. Reset the record when recycling an address. Discard the record and clear the retained pixels when switching to opaque or high contrast. Use `draw_glass` with no source in those modes.

## Reference sessions

Compile a session with the gallery command above, replacing the input filename. Each program exercises a deterministic sequence of user actions and reports a failed step through its exit code. These examples use synthetic data without OS permissions.

| Example | What to follow |
|---|---|
| [Virtual directory](examples/file_session.tn) | Follow a photo across sorting, resizing, access denial and reopening. Only the visible names are generated. |
| [Multilingual editor](examples/editor_session.tn) | Compose text, confirm a save, handle denial, cancel a write and reject a stale success after a newer edit. |
| [Media timeline](examples/media_session.tn) | Apply asynchronous progress from a simulated service. Cancel a request and ignore delayed results. |
| [Task monitor](examples/task_snapshot.tn) | Update the visible rows of a large table from snapshots and keep obsolete updates out of the view. |
