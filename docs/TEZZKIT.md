# TezzKit · native controls and rendering

Try the [keyboard and pointer gallery](TEZZGALLERY.md) for the interactive Windows sample, [trees and option pickers](TEZZCHOICES.md), [transfers and media controls](TEZZACTIONS.md) and [presentation recovery](TEZZACCELERATION.md).

[Run the panel example](../TEZZ/examples/dx/kit_panel.tn) with the matching TEZZC source and library. It draws two frames into a real 256×96 XRGB buffer, exercises a toggle and disabled button, activates the button from the keyboard and applies an isolated calculation. Successful completion returns 0. This is a portable provider example. The application supplies its host window, event loop and presentation.

## One kit per window

Keep a zero-initialized `GuiKit` with each surface. Retained lists, glyph masks and flattened paths are large. Place them outside the guest stack and limit the number of cached controls. Call [gui.kit](../TEZZ/lib/gui/kit.tn) from one owner. The sample uses `@ui` on the model, drawing code and entry point. Raw drawing storage is the provider's responsibility. Never send surface pointers to a worker.

1. Open the kit with the client dimensions and a 12–32 px font. Use `column` to divide a row including gaps. The last cell ends exactly on the row's right edge. Layout accepts 1–128 columns and rejects cells narrower than one pixel.
2. Begin a frame with an increasing positive serial, exact control count and monotonic input time in microseconds. Call `button`, `toggle` or `control` in paint order. Use stable IDs from 1 through 255, unique within the frame. Keep the role and command of a live ID stable across frames. Give each control an accessible name. Version 2 accepts up to 128 controls and 63 bytes per single-line caption or name.
3. Submit the complete frame. Invalid controls or duplicate IDs cancel the transaction. The last presented frame remains interactive after a failed build. A successful submit suspends input until `presented` acknowledges that serial. A discarded or resized surface needs a fresh frame. Close and reopen preserve the serial high-water mark.
4. Use `item` to retrieve the same copied geometry, caption, style, role and accessible label for painting and accessibility. A renderer can read pending items. Input uses only the presented serial.
5. Pass client coordinates to `press` and `release`. Only a release on the same enabled ID returns a command. Overlapping controls use reverse paint order. Tab and reverse Tab skip disabled and passive controls. `activate` returns the focused ID. A zero result means no target. Negative values are errors. Use `blur` when focus or capture is lost. Route events in order and queue or cancel pointer input during a pending presentation.
6. Update the application model on command and rebuild for visual feedback. Model values determine checked and enabled state. Call `resize` on client-size changes and `close` before retiring the surface. Do not reuse a cached paint record across windows.

## Hosted accessibility

Import `gui.kitaccess` in the host application. Keep one zero-initialized `GuiKitAccess` in dedicated storage for the lifetime of each native window. Call `gui.kitaccess.publish(&access,&view,serial)` on the owner thread after each successful `presented` call. Publishing copies accessible names, positions, roles, checked and selected state, progress and keyboard focus through the native framebuffer provider. A dialog or menu exposes only its panel and children. Pending layouts never become action targets.

For a `TZ_EVENT_ACCESS` event pass the host node and action to `gui.kitaccess.route(&access,&view,serial,event_data[6],event_data[1])`. Dispatch positive IDs like ordinary pointer commands. Zero requests a focus redraw only. Ignore negative results. Routing rejects retired frames, disabled actions, disappeared controls and superseded row keys. Keep command identity stable or use keyed buttons. A failed publication leaves ordinary input available. Hosts without a native accessibility provider can use `access_first`, `access_end`, `item`, `detail` and `access_focus` in `gui.kit` to implement a separate adapter for their presented frame.

After successful publication, send a public status with `gui.kitaccess.announce(&access,&view,serial,id,"Review changes.")`. Use the ID of a currently exposed item. It rejects retired frames and items behind a modal. The owner stores a copy of the most recent UTF-8 message, up to 256 bytes. A return of 1 means the Windows host submitted the notification, 0 suppresses a consecutive duplicate on the same node and negative values signal errors. Keep private values out of these messages. The host uses UI Automation notifications and falls back to a live-region change event when unavailable. The call cannot guarantee spoken delivery.

The bridge publishes fields as `TZ_ROLE_EDIT` with a public name and, for enabled fields, a focus action. Use a runtime that supports role 19. Never copy sensitive text into a name or announcement. The bridge omits drafts, selection and caret state. Native editing patterns and a complete virtual table hierarchy remain open. A Windows MSAA integration check reads the Arabic cell, button, disabled state, toggle and progress value externally. It invokes the enabled button to open a modal, checks that background controls disappear, then invokes Cancel. Add `-NotificationProbe` with the compiled [UIA observer](../TEZZ/tests/gui/uia_notification.c) to check the modal announcement from another process. Actual screen reader behavior and Linux AT-SPI still need independent validation.

~~~powershell
powershell.exe -NoProfile -File TEZZ/tests/gui/semantics_windows.ps1 -KitAccess -Compiler $env:TEZZC -SdkRoot $env:TEZZ_SDK_ROOT -Output build/access-kit
~~~

To verify delivery from another process, build the observer with MSVC in an x64 developer shell. Use `-KitAccess` for the modal test or `-KitGallery` for the SDK sample's simulated media controls. The gallery test also checks that external UI Automation finds exactly one focusable edit named “Playlist name” on the first page. The gallery exposes “Pause media” separately from “Pause” on the file transfer.

~~~powershell
cl /nologo /O2 /MT /std:c17 TEZZ/tests/gui/uia_notification.c /Fo:build/access-kit/uia.obj /Fe:build/access-kit/uia.exe /link ole32.lib oleaut32.lib user32.lib uuid.lib
powershell.exe -NoProfile -File TEZZ/tests/gui/semantics_windows.ps1 -KitGallery -Compiler $env:TEZZC -SdkRoot $env:TEZZ_SDK_ROOT -Output build/access-kit -NotificationProbe build/access-kit/uia.exe
~~~

For a test without input or navigation, build [kitnotify.tn](../TEZZ/tests/gui_t7/text_host/kitnotify.tn) as a Windows GUI executable. Start it hidden and immediately run `uia.exe <process-id> --kit-access`. It publishes one notification after four seconds. Check that both processes exit with zero. This tests the Windows transport and duplicate suppression independently of a screen reader.

## Fields

Keep one zero-initialized `GuiTextEditor` per field. Call `gui.kit.field(view, serial, id, box, editor, name, enabled)` while building the frame. The kit copies the display string, selection and caret. The caller owns the editor and maps each field ID to that same editor on input.

1. After a successful `press` on the presented field, pass the prepared cache, serial, returned ID and client x to `gui.kitpaint.field_hit`. Pass the resulting logical grapheme index to `gui.typography.select` as both endpoints for a caret. Keep the first endpoint fixed to extend a selection. Refresh after changing text or selection.
2. Route committed input through `gui.kit.edit(view, serial, id, editor, text)`. It requires an enabled focused field and the current presented serial. It returns 1 for a changed value, 0 for unchanged text and a negative error for rejection. A commit beyond the frame limit of 63 UTF-8 bytes preserves the previous text, selection and history. This limit is lower than the standalone editor's 512 bytes.
3. For delete, undo, redo, preedit or clipboard interaction, use [the editor operations](TEZZTEXT.md) on the focused field. Keep any preview or replacement within the frame limit. During composition the display caret follows the preview. The original selection remains available if the composition is cancelled. The application supplies the IME and clipboard bridge.

The renderer scrolls horizontally to keep the focused caret visible. It highlights each selected grapheme span independently. The input mapper uses the same shaped edges and translation. Keep at least 17 pixels of width and the font size plus 4 pixels of height for fields and list cells.

## Lists and tables

Use `gui.kit.rows(group, box, total, first, row_height, columns, gap)`. Each grid in a scope needs a distinct positive group. One column creates a list. Multiple columns divide the width evenly with the requested horizontal gap. Read `first` and `count` from the successful result. The first row is clamped to the last available page. Only whole rows are included. Calculate the frame's control count from visible cells plus other controls before calling `begin`.

For each visible row and column, emit `gui.kit.cell(view, serial, id, grid, slot, col, key, caption, name, selected, enabled)` with a zero-based slot and column. Supply the same stable positive key for every cell of one logical row and distinct keys for different rows. Visible IDs may be recycled after scrolling. Reusing the ID for another key cancels the pending click and clears focus. A duplicate cell or inconsistent row key rejects the frame. Captions are clipped inside the cell. Keep the accessible name descriptive.

Use `gui.kit.target(view, serial, id)` after an activation to resolve the presented group, row, column (`col`) and key. Use the key for model operations, since a row's position can change. `gui.kit.arrow(view, serial, horizontal, forward)` moves focus to the nearest enabled cell in that direction within the grid. A zero result means the owner can scroll and rebuild. The owner handles wheel deltas, selection and data loading. Memory and layout work depend on visible cells, up to 128 controls per frame.

## Menus and modal dialogs

Emit the background first, then one `gui.kit.popup(view, serial, id, box, title, dialog, cancel_id)` and its children. Include the panel itself in the count. Reserve the top font height plus 8 pixels for the title. Every child must fit entirely below this header inside the panel. Tab and reverse Tab cycle through enabled popup actions. Background controls become disabled for paint, keyboard, pointer and command lookup. An outside click returns 0. The owner decides whether to dismiss.

- For a menu pass `false, 0` and add one or more `gui.kit.menu_item(view, serial, id, box, title, selected, enabled)` controls. Map Down and Up to forward and reverse Tab. `gui.kit.escape` returns the menu panel ID.
- For a dialog pass `true` and an explicit cancel button ID. Include an enabled button with that ID after the panel. Otherwise submission rejects the frame. Escape returns that button's ID and clears pointer capture. The application handles the command and removes the dialog on the next frame.

Use `gui.kit.detail(view, serial, index)` alongside `item` for role, scope, grid coordinates and logical selection metadata. The version 2 frame kinds remain unchanged. A failed transaction leaves the previous presented scope intact.

## Drawing provider

[gui.kitpaint](../TEZZ/lib/gui/kitpaint.tn) supports labels, buttons, toggles, fields, cells, menu items, progress bars and popup panels. It prepares a bounded [shaped run](TEZZTEXT.md) and antialiased [quadratic outlines](TEZZGRAPHICS.md) once per item for replay across tiles. The built-in theme uses a dark translucent fill, a brighter focus outline and distinct disabled, selected and pressed states. It draws no drop shadow. Progress bars paint the status label over the percentage fill.

- Pass `gui.glyphface.provide` with family `"ui"` for the bundled Latin atlas, or provide a compatible shaper. The compiler resolves module-qualified function values. Use a qualified name when imports collide.
- Prepare from a pending frame. The caller owns a cache per prepared control. A failed prepare invalidates that cache. If the caption cannot fit, relayout or shorten the visible caption while retaining the full accessible label. Unsupported kinds return `GUI_FRAME_UNSUPPORTED`.
- Paint only with the matching serial and active tile token. Replay overlapping controls in paint order. The provider takes the whole tile clip, intersects with the item and restores tile bounds after painting. On a drawing error cancel the tile and discard the pending presentation. On success submit the tile buffer and acknowledge the frame after presentation.
- Geometry, typography and rasterization have separate tests. The offscreen sample does not exercise a native compositor, system accessibility services or physical input timing.

## Verification

Set `TEZZC` to a rebuilt x64 compiler with its matching hosted runtime and `TEZZ_SDK_VM` to a local SDK ISO. Use fresh output paths from the repository root.

~~~powershell
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest $env:TEZZ_SDK_VM --guest-task kit_panel --guest-task kit_controls --guest-task kit_widgets --guest-task glyph_run --guest-task glyph_face --guest-task graphics_tiles_samples --out build/kit-guest
python -B TEZZ/tests/concurrency_t4/hosted/check.py --tezzc $env:TEZZC --case kit_panel --case preference_service --pin-cpus --out build/kit-host
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --case kit_controls --case kit_widgets --case graphics_tiles_samples --full --out build/kit-abi
~~~

[Control tests](../TEZZ/tests/regression/libraries/kit_controls.tn) cover two independent scenes, failed transactions, input capture, keyboard order, focus changes, presentation loss and reuse. [Sample coverage tests](../TEZZ/tests/regression/libraries/graphics_tiles_samples.tn) compare the packed vector rasterizer with an independent point-in-shape calculation across a tile boundary.

[Widget tests](../TEZZ/tests/regression/libraries/kit_widgets.tn) exercise a million-row model through two visible rows, stale clicks after recycling, arrow navigation, selection, caret mapping, popup focus and rollback after malformed dialogs. The guest fixture samples a 26×48 crop for raster assertions to fit the SDK execution slice. The panel example exercises complete frames.
