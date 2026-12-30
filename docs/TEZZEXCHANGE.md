# TezzKit text exchange

[gui.exchange](../TEZZ/lib/gui/exchange.tn) connects a provider's clipboard callbacks and drag events to active TezzKit fields. It requires a trusted, single-owner provider and makes no OS calls. The provider authenticates each request, checks permissions and decides whether the user gesture authorizes the specific operation. A Boolean in application code cannot enforce a process boundary.

## Lifetime

Keep one zero-initialized `GuiExchange` per outstanding action in provider-owned storage. Do not copy, reset, share or hand this state to an application. The provider keeps its view and editor alive at the same addresses through completion or cancellation. Cancel before closing a surface, destroying a field, changing owners or revoking permission. Expiration and timeout decisions belong to the provider.

Call `gui.exchange.grant(&action,&view,serial,id,&editor,operation,approved)` with the presented frame serial, focused field ID, corresponding editor and a policy decision. An authorized request returns a positive ticket tied to that state. The provider checks the field's visibility, enabled status, focus and displayed text. A pending IME preedit prevents exchange. Copy, cut and drag also require a selection.

The next authorized operation consumes its ticket even on failure. An invalid ticket or operation of the wrong kind leaves the actual pending operation alone. Use `gui.exchange.cancel(&action,ticket)` to explicitly retire it. A repaint with a new serial requires a fresh grant. Recheck policy before retrying. Repaint after a successful mutation.

## Clipboard

- For `EXCHANGE_COPY` or `EXCHANGE_CUT`, call `gui.exchange.publish(&action,ticket,write,context)`. A synchronous `write(value:str,size:int,context:*char) -> int` copies exactly the selected byte span and returns zero on success. The span is borrowed and may have more text after it. Never read it as a NUL-terminated string. A cut updates the editor only after successful delivery and a second target check. If the provider already wrote to the clipboard when the target went stale, the clipboard can hold the copy while the source remains unchanged.
- For `EXCHANGE_PASTE`, call `gui.exchange.paste(&action,ticket,read,context)`. A synchronous `read(data:*char,capacity:int,context:*char) -> int` writes up to capacity bytes and returns the complete byte count. Return the larger required count if the value does not fit. Return a negative value for provider failure. Do not truncate. Both the input and the resulting field must fit 63 UTF-8 bytes. A successful edit replaces the selection and creates one undo entry.

Provider callbacks must finish before returning and must not retain arguments, access unrelated bytes, reenter the exchange or mutate the view or editor. The adapter verifies the target before and after clipboard callbacks.

## Drag and drop

1. At drag start, grant `EXCHANGE_DRAG` on the selected, focused source field.
2. Use the destination view's pointer routing and `gui.kitpaint.field_hit` against the same presented frame to obtain the logical grapheme position. Authorize the focused destination independently with `EXCHANGE_DROP` on a second state.
3. Call `gui.exchange.drop(&source,dragTicket,&target,dropTicket,position)`. The source may have lost focus. The destination must have focus. Both text values and selections must still match the snapshots. The source selection is copied to the destination's insertion point. This operation does not touch the clipboard or delete the source.
4. Cancel any still-outstanding tickets on Escape, rejected drops, timeouts or lost gestures. An already retired ticket returns `GUI_FRAME_STALE`.

The adapter supports single-line plain text. Files, move semantics, rich text, cross-process transfer and the actual OS clipboard require additional services.

## Results and tests

A positive result indicates delivery or change. Zero denotes no change or successful cancellation. `EXCHANGE_DENIED` signals refused authority or the wrong operation. `EXCHANGE_PROVIDER` signals a callback failure. Frame errors distinguish a busy state, a stale target, invalid data and insufficient capacity.

The [portable fixture](../TEZZ/tests/regression/libraries/kit_exchange.tn) exercises reversed selections, combining marks, emoji, denied requests, replay, cut failure, cancellation, focus loss inside a callback, overflow, malformed UTF-8, stale frames and selections, invalid drops, undo and composition rejection. Its clipboard is a local test double.
