# TezzUI

[gui.ui](../TEZZ/lib/gui/ui.tn) builds a tree of components for one [TezzKit](TEZZKIT.md) surface. The application supplies the state, stable keys and titles. TezzUI computes rectangles, assigns control IDs and compares each submitted frame with its predecessor. TezzKit handles keyboard focus, pointer capture, input delivery and drawing.

## Declaring a page

Keep a zero-initialized `GuiUI` and `GuiKit` together outside the guest stack. Pair one scene with one kit on a single event-loop owner. Open the kit once with `gui.kit.open(&view,256,96,14)`. This example submits a pending frame. The owner still needs to draw and acknowledge it.

~~~text
import "gui.ui"
import "gui.kit"
import "gui.frames"

static let page:GuiUI
static let view:GuiKit

@ui
fn build(serial:int,now:int,enabled:bool) -> int:
  unsafe:
    let env = GuiUIEnv{width:256,height:96,padding:8,gap:6}
    if gui.ui.begin(&page,serial,env) < 0: ret 1
    if gui.ui.stack(&page,10,false,GuiUIMod{}) < 0: ret 2
    if gui.ui.label(&page,11,"Settings",GuiUIMod{height:24}) < 0: ret 3
    if gui.ui.stack(&page,12,true,GuiUIMod{}) < 0: ret 4
    if gui.ui.toggle(&page,13,"Notify",enabled,GuiUIMod{}) < 0: ret 5
    if gui.ui.button(&page,14,"Save",true,GuiUIMod{disabled:!enabled}) < 0: ret 6
    if gui.ui.end(&page) < 0 || gui.ui.end(&page) < 0: ret 7
    ret gui.ui.submit(&page,&view,serial,now)
~~~

Factor reusable components into ordinary functions taking a scene, model values and keys. A component can add a single leaf or open and close a nested stack or grid. Give every node a unique positive key, including containers. Keep each logical command's key and role stable as items move. A row position is usually a poor key because scrolling or sorting changes which record occupies it.

## Sizing rules

All lengths use client pixels. Set the environment width and height to the current client size. Resize the kit separately when the client changes. The environment's padding surrounds the root. Its gap separates siblings. A disabled environment or container disables all descendants. Right-to-left layout mirrors horizontal stacks, grid columns and leading alignment. The shaper handles text direction.

| Component | Layout |
| --- | --- |
| `stack(scene,key,horizontal,mod)` | Pass true for a row or false for a column. Explicit main-axis sizes are fixed. Flexible children receive at least one pixel each and divide the remainder by their grow weights. Cumulative integer boundaries distribute odd pixels. |
| `grid(scene,key,columns,mod)` | Fill logical rows in declaration order. The grid divides the available space into equal tracks, leaving unused cells on the final row. |
| `adaptive(scene,key,minWidth,maxColumns,mod)` | Choose the largest fitting column count within the supplied limit, with at least one column. Set `span` on children to combine adjacent tracks. |
| `label`, `button`, `toggle`, `row` | A zero dimension fills the assigned space. A positive dimension must fit. Smaller fixed controls align to the leading and top edges. |

`GuiUIMod` supports `width`, `height`, `grow`, `inset` and `disabled`. Grow defaults to 1 and applies only to flexible stack children. Inset is internal padding for containers. Every container needs at least one child and a matching `end`. A scene has one root. The solver runs iteratively over a bounded flat tree. It does not measure text to choose intrinsic sizes. Use adequate font and title space and check the renderer's prepare result.

See [automatic layout](TEZZLAYOUT.md) for reusable grid components, responsive breakpoints, minimum and maximum dimensions, alignment and RTL behavior. The environment can request keyboard focus by stable `focus_key` or clear it with `clear_focus:true` on a page transition.

## Drawing and input

1. Begin with an increasing positive serial. Declare the tree and submit with monotonic microseconds. Declarations copy captions. No caller string pointer survives the call.
2. Read `gui.ui.stats(scene,serial)`. A zero serial indicates an unavailable frame. Iterate `count` TezzKit items in paint order using the existing `gui.kitpaint.prepare` and `paint` provider. Use `gui.ui.item(scene,serial,key)` for a leaf's `id`, `index`, `role`, `style`, `box` and `delta`.
3. The diff matches leaf keys and roles even after reorder. `UI_ADDED` marks a new identity. `UI_MOVED` covers changed paint index or geometry. `UI_UPDATED` covers changed text or resolved styling, including keyboard focus and pointer press. The latter two may both apply. The stats report added, removed, moved, updated and unchanged counts.
4. Read `gui.ui.dirty(scene,serial,index)` for indices from zero through `regions-1`. Restore the background beneath each damaged region and replay intersecting controls in paint order. Both old and new bounds matter. The first submission, a size change, lost presentation or more than eight disjoint clips requests full redraw. Call `gui.ui.invalidate(scene)` after changing the theme, font or backing pixels. With a retained backing buffer and zero regions, skip drawing and still acknowledge the frame.
5. After actual presentation call `gui.ui.presented(scene,view,serial,now,true)`. On a failed draw or presentation use false. This invalidates command routing and forces the next successful submission to repaint. Use this wrapper for both paths so the scene and kit advance together.
6. Route input through `gui.kit.press`, `release`, `tab`, `arrow` and `activate`. Translate the returned ID using `gui.ui.command(scene,serial,id)`. Positive results are application keys. Zero means no enabled action. A negative result signals a stale frame or error. Update the model and rebuild after state or focus changes. Input is suspended while presentation is pending.

## Reactive scenes and navigation

Use [gui.scene](../TEZZ/lib/gui/scene.tn) in a synchronous `@ui` function. Keep the same scene, [model](TEZZSTATE.md), layout tree and kit together for their entire lifetime. Store the large tree, render scratch, surface and kit outside the guest stack. [The runnable glass example](../TEZZ/examples/dx/glass_scene.tn) shows the complete call order.

1. Open a scene with a positive route. Pass an increasing serial and current environment to `gui.scene.begin`. A return of 1 means build the page. Zero means idle. Handle a negative result as an error.
2. Use `gui.scene.read` for each model field the page renders. The scene records the dependencies used by that specific composition. Check the result before accessing the value. A direct `core.state.read` does not register a dependency. Invalidate the scene explicitly after changes to external values, keyboard focus or pointer feedback. Also invalidate the layout tree if the paint provider changes.
3. Declare components and call `gui.scene.submit`. Cancel on a declaration error. A model mutation during composition rejects submission. A later mutation, while a submitted frame is awaiting presentation, is picked up on the next pass.
4. Call `gui.render.schedule` once per submission and use `gui.tiles.next_tile` to find work. Draw the background, replay intersecting controls with `gui.render.controls`, and add custom graphics. Always submit or cancel each tile. Report presentation with the same serial using `gui.scene.presented`. Discarded frames do not consume the new dependencies. Report measured slice costs with `gui.render.observe` and use `gui.render.budget` to bound the next slice to 1–16 tiles.
5. Route input through `gui.scene.command` using the displayed serial. Store selection, scroll offset and focus key with `remember` before navigation. Push a new `GuiPage` or use `travel` for Back and Forward. Pass the current generation with every navigation action so old callbacks cannot change pages. A push after Back clears forward history. The history holds 16 pages. A full stack rejects another push without changing the current page.

See [navigation tests](../TEZZ/tests/regression/libraries/scene_navigation.tn), [renderer tests](../TEZZ/tests/regression/libraries/scene_render.tn) and [display policy](TEZZMOTION.md). The software renderer uses the built-in mixed-script provider. A host needing wider coverage can use the lower-level TezzKit paint API with its own text provider.

## Virtual lists

Use `gui.ui.window(total,first,capacity)` to clamp the first visible record to the last available page. The returned `first` and `count` describe only visible records. Calculate capacity from available height, row height, gaps and the remaining control budget. For each record in a vertical stack call `gui.ui.row(scene,key,absolute_index,title,selected,mod)`. Use the record's stable key and zero-based index. Give the parent stack a stable key too, since it identifies the keyboard navigation group. Display a label for an empty collection.

Only presented records can receive commands. Retained rows preserve focus while moving between visible slots. If a focused record leaves the viewport, the kit clears focus. The owner decides when to scroll and which data to request.

## Limits and recovery

- A scene supports 192 nodes including containers, 128 leaves and titles up to 63 UTF-8 bytes on one line. A malformed title, duplicate key, invalid tree or impossible layout aborts that transaction. The previous presented controls remain active. Start the next build with a higher serial. Use `gui.ui.cancel` to abandon an incomplete declaration explicitly.
- Deleted IDs remain reserved for one transition whenever capacity permits. When replacing all 128 controls at once, TezzUI retires the first prior ID before reusing it for the final new control. The replacement never inherits the old focus or held click.
- Commands and geometry refer to a particular submitted serial. Do not mix direct TezzKit frame submission with TezzUI on the same kit. Use a fresh scene for a new kit. The host owns presentation, accessibility integration and application state.

[The regression fixture](../TEZZ/tests/regression/libraries/ui_layout.tn) exercises nested stacks, grid geometry, uneven weighted shares, right-to-left layout, disabled subtrees, focus through reorder, pending and discarded frames, dirty regions, failed transactions, stale click rejection and four visible records from a million-row model. It returns zero on success.
