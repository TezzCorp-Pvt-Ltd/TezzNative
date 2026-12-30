# TezzKit component gallery

The [interactive example](../TEZZ/examples/dx/gallery_window.tn) and [portable keyboard tour](../TEZZ/examples/dx/component_gallery.tn) use the same [TezzNative UI owner](../TEZZ/lib/gui/gallery.tn). Transfer and player actions change local example state. They cannot modify files, request authorization or control a device.

## Run on Windows

From the repository root, point the following command at a matching x64 compiler and runtime. This stages the current library under a new build directory, compiles the window, runs a separate offscreen capture and compares five frames against reviewed SHA-256 values.

~~~powershell
python -B benchmarks/gui/gallery.py --tezzc build/lang-gallery/TEZZC/tezzc.exe --runtime-dir build/lang-gallery
~~~

Open `gallery_window.exe` from the printed output directory with its matching `tnrt.dll` beside it. The sample uses a 392 × 272 logical canvas. The offscreen test uses the minimum 312 × 272 canvas. Tab and Shift+Tab move through enabled items. Enter activates the focused control. Escape cancels an open dialog or closes the window. Clicking a control uses the same IDs and model.

Move the pointer across an active control and press to reverse the highlight. Release midway to change direction again. The [motion controller](../TEZZ/lib/gui/kitmotion.tn) retargets over 160 ms, samples the latest position per event batch and requests no timer after settling. The gallery uses a nominal 60 Hz refresh. Hosts can pass their actual refresh rate and power policy.

| Key | Toggle |
|---|---|
| F2 | Dark or light appearance |
| F3 | High contrast with a solid background |
| F4 | Energy saving with a cheaper material and a lower animation sampling rate |
| F5 | Reduced motion with a stationary reflection |
| F6 | Opaque background |

Each window owns its policy. Three consecutive over-budget draws lower the quality tier. Twelve consecutive draws within half a frame can restore a tier if the user's settings permit it. The owner rebuilds a prepared tray on policy or material changes. The gallery samples composition and drawing time, excluding the initial backdrop and display submission.

The r10 gallery moves a light through the source artwork behind the upper edge while control highlights follow the pointer. Each movement restores the previous position and updates the affected tiles. See [the moving background contract](SDK_L14.md#moving-backgrounds) for the cache lifetime and damage bounds.

On Windows, the [accessibility bridge](TEZZKIT.md#hosted-accessibility) publishes controls after presentation. The packaged gallery test in `TEZZ/tests/gui/semantics_windows.ps1` accepts `-KitGallery`, an extracted `-SdkRoot`, its `-Compiler` and a fresh `-Output` directory with the matching tnrt.dll. The test checks the playlist editor’s MSAA role, focus capability and public name, with empty value and description. It opens the confirmation through MSAA, checks that the field underneath is unavailable, cancels, visits Library and Activity, then returns to Playlist. It never confirms the clear action.

| Page | Try it | Expected result |
|---|---|---|
| Playlist | Type a name. Use Left or Right and Shift to select, then Backspace or Delete. Tab into the table and try all four arrows. | A caret and selection follow the grapheme layout. Enter selects a whole row from either cell. |
| Playlist | Activate Clear name. Tab in both directions, then Escape. Reopen it and choose Clear. | Focus starts at Cancel, stays inside the dialog, then returns to Clear name. Only Clear removes the text. |
| Library | Focus Library in the outline. Try Left, Right, Down, Home and End. Select a leaf, then Tab to WAV and choose FLAC. | The four-row viewport scrolls, skips the disabled entry and tracks stable selection independently in the tree and picker. |
| Activity | Pause and resume, simulate Conflict, cancel, retry and simulate Fail. | Progress changes its label even at the same percentage. Cancel is the focused choice on conflict. Retry starts a new operation generation. |
| Activity | Choose Previous, Play, Next and Dismiss. | The caption and notification follow the local track. Dismiss returns focus to the playback button. |

## Provider boundaries

- [TezzKit](TEZZKIT.md) copies labels and stable command metadata into a serial-numbered frame. Read each item's accessible name with `gui.kit.item` and its role, scope, row, column and key with `gui.kit.detail`. A platform accessibility bridge still needs to publish this information to assistive technology.
- [Trees and pickers](TEZZCHOICES.md) and [operation feedback](TEZZACTIONS.md) are independent of the sample. The application owns the actual worker, file, permission and media contracts. An ordinary confirmation never authorizes privileged actions.
- [Batch drawing](../TEZZ/lib/gui/kitbatch.tn) validates the serial, exact size and item count, pitch, scratch capacity and buffer overlap. The unsafe caller owns valid disjoint storage and supplies one scratch record per visible item. Allocate outside the guest stack. Only present the completed buffer on success. The sample reshapes changed input using the bundled faces and declines unsupported text. It has no IME composition host.
- The window requests hardware presentation and uses [software recovery](TEZZACCELERATION.md) for failed submissions. It redraws the small panel on input and sleeps between events. Large document surfaces should use [damage scheduling](TEZZUI.md).
- [The capture](../benchmarks/gui/gallery.tn) reports explicit backing, owner, scratch and tile bytes. Timings cover composition through software frame acknowledgement. The median uses 13 repeated conflict frames after the initial seven frames. File writes and visible presentation are excluded. Raw files are 312 × 272 little-endian XRGB8888. Review visual changes and rerun the keyboard tour before changing reference hashes.

## Regression tests

From the repository root with a matching compiler and an SDK VM image, run the portable gallery and presentation cases in a fresh output directory.

~~~powershell
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest $env:TEZZ_SDK_VM --guest-task component_gallery --guest-task gallery_choices --guest-task gallery_actions --guest-task gallery_batch --guest-task acceleration --out build/gallery-guest
~~~

The guest covers keyboard routing, invalid and stale commands, a clipped progress bar, a padded tile boundary and injected device loss. The five full pixel comparisons run on the host.
