# Interaction feedback for glass controls

Checkbox semantics change immediately. The thumb follows the interpolated
`position` from 0 to 255 over 120 ms. Reduced motion and high contrast
snap the thumb to the selected state.

Use one zero-initialized `GuiGlassUX{}` per live [GUI session window](../session/README.md).
The [feedback module](../../../lib/gui/glassux.tn) keeps up to 24 control
transitions in caller-owned storage. The session supplies the IDs, roles,
geometry, focus, enabled state, capture and actions. Window close invalidates
its control snapshots. Reuse the context after close within the same session
or zero-initialize a fresh context when replacing the entire session.

1. Call `gui.glassux.preferences(&ux, reduced_motion, reduced_transparency,
   high_contrast)` when user preferences change. Pass the resulting
   `ux.reduced_transparency` and `ux.high_contrast` to `gui.glass.style`.
   High contrast and reduced motion settle existing and new fades immediately.
   Reduced transparency alone changes the material.
2. Deliver each event once through `gui.glassux.motion`, `press`, `release`,
   `key` or `cancel`. Supply the context, session, window ID, ordinary event
   arguments and a nondecreasing microsecond timestamp. Use motion with
   coordinates outside the window for pointer leave. Cancel on input loss.
   Session results identify the action, independent of painting. A held
   click blocks simultaneous Enter or Space to prevent a second invocation.
3. Use `gui.glassux.focus(&ux,&ui,w,id,now_us)` for accessible focus. Keyboard
   and assistive focus are immediately visible. Moving the pointer preserves
   that cue until the next press. A drag outside an armed control removes
   its pressed appearance while the session keeps capture for re-entry.
4. Call `gui.glassux.tick(&ux,&ui,w,now_us)` on input, layout, visibility,
   activation or preference changes and before each repaint. Use the positive
   result to schedule another frame. Zero means settled. Paint that last frame
   too. A stale window or a backwards clock returns a negative session error.
5. Read `gui.glassux.state(&ux,&ui,w,id)` while painting. Hover, press and
   focus are integer levels from 0 through 255, with durations of 120, 80 and
   90 ms. Use `enabled` and `checked` for semantic styles. Repaint changing
   controls even when their text and placement are unchanged.

The [portable replay](feedback.tn) exercises interrupted transitions, all 24
control slots, keyboard and assistive navigation, pointer capture, reduced
motion, high contrast, clipped or disabled controls, modal interruption,
window reuse and clock boundaries.
