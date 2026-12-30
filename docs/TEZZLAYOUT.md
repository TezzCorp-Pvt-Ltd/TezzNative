# TezzUI automatic layout

Use one [TezzUI](TEZZUI.md) tree per view. All declarations are local to the frame currently being built. A component is a normal TezzNative function that contributes a keyed subtree. Declare it between `gui.ui.begin` and `gui.ui.submit`. Propagate a negative status to the frame owner.

~~~tn
import "gui.ui"

unsafe fn playback(scene:*GuiUI,key:int,playing:bool) -> int:
  let rc = gui.ui.adaptive(scene,key,96,3,GuiUIMod{inset:4})
  if rc < 0: ret rc
  let play = gui.ui.toggle(scene,key+1,"Play",playing,GuiUIMod{span:2})
  if play < 0: ret play
  let queue = gui.ui.button(scene,key+2,"Queue",false,GuiUIMod{})
  if queue < 0: ret queue
  ret gui.ui.end(scene)
~~~

Reserve distinct positive keys for the container and both controls. Choose the same keys every time the component reappears. If the gap is 8 pixels, this component fits three tracks at 312 pixels of outer width and two at 208 pixels. In two tracks Play fills the top row. In a single track both controls fill separate rows. The key of each control stays the same.

## Constraints

| Modifier | Effect |
| --- | --- |
| `width`, `height` | Zero fills available space subject to the declared limits. A positive value fixes the dimension. |
| `min_w`, `min_h` | Hard floors in client pixels. Default to one. |
| `max_w`, `max_h` | Upper bounds. Zero uses the surface limit of 8192. An explicit dimension must satisfy both limits. |
| `grow` | Relative weight for flexible siblings along a stack's main axis. Zero defaults to one. The maximum is 8192. |
| `align_x`, `align_y` | `UI_START`, `UI_CENTER` and `UI_END` place a smaller control inside its allocation. Start is the default. RTL mirrors the horizontal placement after rounding. |
| `span` | Column count for a child of a grid. Zero defaults to one. A multi-column span must fit the parent's declared column limit. |
| `inset` | Padding inside a container. The environment's padding is applied separately around the root. |

Stacks deduct gaps, fixed sizes and flexible minima first. The available remainder is apportioned by weight. A child that reaches its maximum leaves the pool. The remaining children receive the freed capacity. Cumulative integer boundaries prevent rounding drift. When all children are capped, unused space stays at the logical end. Cross-axis constraints use the same alignment rules as grid cells.

Fixed grids use exactly the declared number of columns. Adaptive grids use the inner width after insets, including the cost of gaps. A preferred track width is a breakpoint. A window narrower than this preference gets one column. Declare `min_w` on a child for a hard minimum. Breakpoints and column counts must be positive, with up to 128 columns.

Place grid children in declaration order. Each span includes the gaps between its tracks. A span that would cross a row boundary wraps to the next row. An adaptive resize that leaves fewer columns than the span reduces it to the new row width. An earlier row's unused tail stays empty. Rows divide the available height evenly.

## Publication and focus

Malformed declarations abort the build with `GUI_FRAME_INVALID`. An otherwise valid layout that cannot fit returns `GUI_FRAME_LIMIT` at submission. In either case the last presented scene continues to accept input. Retry with a larger serial and changed constraints.

Set `GuiUIEnv.focus_key` to an enabled control's key to request focus on navigation. An absent target clears focus. Set `clear_focus:true` with a zero key for an explicit reset. Leave both at zero for normal updates. Input delivery resumes after presentation.

The [layout regression](../TEZZ/tests/regression/libraries/scene_layout.tn) checks responsive spans, mirrored placement, focus changes, bounded growth and rollback. The [replacement regression](../TEZZ/tests/regression/libraries/ui_recycle.tn) replaces a complete 128-control page while the pointer is down.
