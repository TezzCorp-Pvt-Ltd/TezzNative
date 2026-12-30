# TezzKit trees and option pickers

Use [gui.choices](../TEZZ/lib/gui/choices.tn) on the UI thread with one zero-initialized `GuiChoices` per control. Flat options make a single-selection picker. Giving options children creates an outline tree. Both use the [TezzKit](TEZZKIT.md) list-cell renderer, keyboard focus, hit testing and accessible labels.

## Populate once

```tn
import "gui.frames"
import "gui.kit"
import "gui.choices"

static let tree:GuiChoices

unsafe fn populate() -> int:
  if gui.choices.add(&tree,10,0,"Documents",true,true) != 0: ret 1
  if gui.choices.add(&tree,11,10,"Notes",true,false) != 0: ret 2
  ret gui.choices.add(&tree,12,10,"Archive",false,false)
```

Append nodes in display order. Each key must be unique and positive. A parent key of zero starts a root. Otherwise use the preceding node or one of its ancestors. Starting a new sibling closes the previous subtree. The final two arguments control whether that row accepts input and whether its children start expanded. Disabled branches keep their initial expansion state.

The model copies up to 64 options with depths 0 through 6. Titles are nonempty, single-line UTF-8 strings of up to 48 bytes. The remaining cell space accommodates indentation and the disclosure marker. Invalid input returns `GUI_FRAME_INVALID`. Exceeding a bound returns `GUI_FRAME_LIMIT`. Failed insertions leave the model unchanged. For large external datasets use `gui.kit.rows` and a virtual row provider.

## Compose a viewport

1. Use a positive row height that fits the view. Compute `capacity = box.h / rowHeight`. Include `gui.choices.count(&tree,capacity)` in the total passed to `gui.kit.begin`. An empty model emits one disabled row named “No choices”.
2. Reserve consecutive IDs starting at a stable, unique base. Allow for the maximum visible row count and keep every ID between 1 and 255.
3. When transferring focus, call `gui.choices.move(&tree,0,CHOICE_HOME,capacity)` for the first enabled key or use the current cursor. Pass a positive `gui.choices.focus_id(&tree,base,capacity)` to `gui.kit.request_focus` **before emitting any controls**. Zero means the cursor has no visible slot. Skip the focus request on ordinary repaints to preserve focus elsewhere.
4. Call `gui.choices.draw(&tree,&kit,serial,base,box,rowHeight)`. Cancel a failed frame. Submit, paint and acknowledge presentation through the normal kit lifecycle. Branches announce “Expand” or “Collapse” with their title. Leaves announce “Select” with their title.

## Route input

Use the current presented serial. Route Enter through `gui.kit.activate` and clicks through `gui.kit.press` and `gui.kit.release`. Pass the resulting positive control ID to `gui.choices.activate(&tree,&kit,serial,id)`. This returns the affected **key**. Activating a branch toggles it. Activating a leaf commits it. Read the committed key with `gui.choices.selected(&tree)`, which returns zero before selection. Folding a branch keeps the selected leaf. Adding a first child to the selected leaf clears selection.

For keyboard navigation read the current key from `gui.kit.target` using the focused ID, then call `gui.choices.move(&tree,key,command,capacity)`. A positive result is the new cursor key. Zero indicates an edge or no enabled destination. Negative results indicate errors. Recompute the count and request focus for the new cursor on the next frame.

| Command | Behavior |
| --- | --- |
| `CHOICE_UP`, `CHOICE_DOWN` | Skip disabled rows and scroll to keep the cursor visible. |
| `CHOICE_HOME`, `CHOICE_END` | Jump to the first or last enabled row. The input key is ignored. |
| `CHOICE_LEFT` | Collapse the current branch or move to its nearest enabled ancestor. |
| `CHOICE_RIGHT` | Expand the current branch or enter its first enabled visible descendant. |

Wheel input calls `gui.choices.scroll(&tree,delta,capacity)`. Positive deltas advance by rows. The result is the clamped first index. Rebuild after changes. A changed projection invalidates old activations until the replacement is presented. Each model belongs to one kit and one stable group for its lifetime.

The [portable regression](../TEZZ/tests/regression/libraries/gallery_choices.tn) exercises narrow viewports, empty and disabled rows, keyboard and pointer activation, stale events, selection, nested disclosures, scrolling and capacity limits.
