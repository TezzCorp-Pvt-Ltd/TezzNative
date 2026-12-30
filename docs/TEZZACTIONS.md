# TezzActions

Import `gui.actions` alongside `gui.kit` and `gui.frames`. Compose these controls between `gui.kit.begin` and `gui.kit.submit`. Each action returns zero on success or a negative frame error. Reserve distinct IDs from 1 through 255 and include all slots in the frame count, including disabled buttons.

| Call after the shared arguments `view, serial, base, box` | Slots in order | Layout |
| --- | --- | --- |
| `progress(..., title, percent)` | Progress | Integer 0–100 and a nonempty single-line title up to 58 UTF-8 bytes |
| `transfer(..., &job)` | Progress, main action, Cancel | At least 216 × 72, with two equal-width buttons below the bar |
| `media(..., playing, enabled)` | Previous, Play or Pause, Next | At least 280 × 28 |
| `notice(..., message)` | Message, Dismiss | At least 160 × 28, with 104 pixels reserved for the gap and button |

The size checks are lower bounds. Measure the message, font and translated content before laying out a page. A box below the minimum cancels composition so the existing frame stays usable. If a glyph run cannot fit, handle the paint provider's error, discard the pending frame and compose a wider layout. Use a scrollable parent for narrow surfaces.

## Transfer lifecycle

1. Keep one zero-initialized `GuiOperation` per job on the UI owner. `gui.actions.start(&job, total)` accepts a positive unit count and returns a positive generation on success. Save that number with the worker request.
2. Deliver worker reports on the UI owner. Call `advance(&job, generation, done)` with cumulative counts. Progress cannot go backward or exceed the total. Reaching the total completes the job. `percent(&job)` rounds down and supports the full positive signed 64-bit count range.
3. Call `conflict(&job, generation)` when a destination exists, or `fail(&job, generation)` after a failed operation. Present the new state before accepting a choice. Put the destination name and relevant context in a separate label. For a modal conflict, use a dismissible kit dialog with Cancel as its escape ID.
4. Route Tab and Shift+Tab to `gui.kit.tab`, Enter or Space to `gui.kit.activate`, and pointer down and up to `press` and `release`. Only activation or release generates an action. For a transfer button use `gui.actions.dispatch(&job, view, serial, base, id)`. The presented button must still match the operation generation and phase. A press on Pause cannot become a Replace command after repaint. Use `command(&job, generation, base, id)` only for synchronous owner actions that already checked the phase.
5. After a successful action, forward the intent to the responsible provider and redraw. Pause blocks progress until Resume. Replace returns the model to running. Cancel stops further progress. Retry after cancellation or failure and Again after completion reset progress and issue a new generation. Pass the new `job.generation` to the new worker. Reports from older generations return `GUI_FRAME_STALE`.

The model has no access to storage, authorization or decoders. The owner must stop canceled work, arbitrate provider errors, verify the destination before replacement, and keep trusted confirmation separate. When reusing a button ID for a different notification or track, retire it with `gui.kit.retire_id` before emitting controls. Remove a dismissed notice on the next frame. Reflect confirmed media state in the next call to `media`. Disabled controls and passive labels do not enter the tab order.

## Rendering and tests

The V2 progress caption retains the integer used by the offscreen provider. The accessible label includes the status and percentage, for example `Copying 10%`. The tile painter validates the caption and draws a clipped fill under the centered label. No caller string pointer survives submission.

The regression at [gallery_actions.tn](../TEZZ/tests/regression/libraries/gallery_actions.tn) checks keyboard routing, disabled controls, a stale conflict, cancellation, retry, large counts, a narrow layout and the actual pixel boundary of a 10% fill. It returns zero on success.
