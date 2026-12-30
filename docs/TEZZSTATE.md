# TezzState · reactive model fields

Import `core.state` for a small model owned by an `@ui` function. The [native panel](../TEZZ/examples/dx/reactive_panel.tn) uses a toggle, a readiness flag and a derived Play button. The two frames pass through TezzKit, the mixed-script provider and the tile painter. It runs offscreen.

## Model lifetime

Declare one zero-initialized `ReactiveStore` in the UI owner. Keep it alive across the event loop. Pass its address during synchronous calls only. Do not copy or reset it to reuse a live subscription. Worker code gets value snapshots via [core.ui_state](../TEZZ/lib/core/ui_state.tn). The UI owner compares the captured revision before publishing a completion.

- The model holds 32 signed integer fields, indexed 0 through 31. Use IDs into an application-owned collection for large assets. `field(i)` returns the corresponding bit, or zero for an invalid index.
- Each key also holds a copied UTF-8 caption of up to 63 bytes. Stage it with `core.state.write_caption` and read its committed copy with `core.state.caption`. The integer and caption share one invalidation bit. Numeric bindings compute only integers. Invalid text or excess length rejects that write. A cycle at commit rolls back both channels.
- Use `gui.scene.caption` during composition to record the dependency. Pass the copied text to `gui.ui.text` with a semantic role and font size. The [caption regression](../TEZZ/tests/regression/libraries/scene_caption.tn) exercises unchanged text, an unrelated update, a failed transaction, a title change, and a size-only repaint.
- `read` returns a result containing the committed value. Reads during editing see the previous revision.
- Call `begin` with the expected revision. Stage source values with `write` and derived fields with `bind`. Use COPY, EQUAL, LESS or BOTH with the `STATE_` prefix. The last three produce zero or one. COPY uses the left operand. SOURCE removes a binding and freezes the committed value until written.
- A failed write or bind leaves the other edits staged. Cancel the transaction on an input error. A cycle discovered at commit aborts the entire transaction automatically. Successful commit returns a nonnegative mask of values that changed. A graph-only change advances the revision even if the mask is zero. Repeated writes with no net change leave the revision alone.
- Editing and dispatch are mutually exclusive. Never suspend with an open transaction or an outstanding change.

## Binding a view

Subscribe once per control to the union of its field bits. Draw initial state explicitly. Save the positive ticket for removal. There are 32 subscriptions per store. Tickets increase on slot reuse. Treat all negative status codes as errors.

Poll for a `ReactiveChange` after a commit. Check for an error first. A zero ticket means no work remains. A nonzero ticket identifies one pending subscription. Read the latest values, prepare or invalidate that control and call `finish` with the returned change and the acceptance flag. A failed submission preserves its dirty bits. Retry on a later presentation opportunity to avoid a busy loop. Acknowledging a different subscription or an old revision fails. Multiple commits before polling coalesce into one mask per subscription, including values that changed back between commits.

Each successful nonempty poll on the single UI owner issues a private process-local delivery number. Pass the original change back unchanged. A receipt from another window or a rejected paint cannot acknowledge the current delivery, even when the subscription, revision and field mask match. A stale acknowledgement leaves the current delivery active. At the integer limit, polling returns `STATE_FULL` without clearing pending work. The [two-store test](../TEZZ/tests/regression/libraries/reactive_owners.tn) repeats subscription, rejected delivery, retry and teardown 64 times.

Unsubscribe before recycling a control. Closing the store cancels drafts and discards pending delivery. Complete any active delivery before closing. A closed store rejects further work.

## Coverage

[Regression cases](../TEZZ/tests/regression/libraries/reactive_state.tn) check a timeline tick without artwork or queue invalidation, retries, cancellation, reentrancy, token reuse, graph rollback, a 32-field reverse dependency chain and full subscription capacity. [The worker rejection](../TEZZ/tests/concurrency_t4/hosted/isolated_reactive.tn) checks compile-time UI ownership. The store uses fixed inline storage and bounded graph evaluation. It does not provide automatic property observation, arbitrary computed callbacks, persistence or a cross-thread mailbox.
