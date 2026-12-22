# Session and collection replays

Import `gui.session` and keep one local `gui.session.create()` per UI owner.
Open a window, mount controls in reading order with positive keys unique
to that window, then supply clipped framebuffer coordinates to the input
methods. The host provides window placement, input events and painting.
The session holds up to four windows and 24 controls total. Windows have
monotonic IDs that survive slot reuse. A single modal dialog can block
other windows. Menus have one level of items.

* Enumerate a window with `root(w)` and `child(w,0,index)`, then an open
  menu with `child(w,menuKey,index)`. Zero key ends enumeration. `node`
  snapshots expose the role, single-line UTF-8 name (1–63 bytes), clipped
  bounds and state. Hidden or fully clipped children are absent. Use
  `focus` and `invoke` for accessibility actions. A platform screen reader
  still needs a bridge to these snapshots and actions.
* Route Tab, Backtab, Enter, Space, Escape and menu arrows through `key`.
  Send pointer down, motion and up to `press`, `motion` and `release`.
  Positive results identify the control, zero means no control, negative
  results are `GuiSessionError` codes. Cancel on input loss. Register
  drop targets with `accept_drop`. Start a drag with an application-owned
  positive token and retrieve the delivered token once with `take_drop`.
  Transfer of the underlying data remains the application's responsibility.
* Import `gui.controls` for a `GuiCollection` and bind it to a list, table
  or tree. Use `rows` for the visible range and `cell` with a zero-based
  visible slot and column to retrieve a named cell. Each call reads one
  cell, even for a million-row flat source. Tables have up to 64 columns.
  Lists and trees have one. A tree has up to 64 rows. A parent precedes
  its children, with -1 for a root. Arrow keys move selection, navigate
  columns or expand and collapse branches. Use Home, End or Page Up/Down
  for larger steps. Call `pick` after a routed pointer release.
* Keep source context and callbacks valid for the binding's lifetime.
  Callbacks must be synchronous and must not reenter the UI or mutate
  the source. Rebind after structural changes. Read callbacks write at
  most 63 UTF-8 bytes and return the byte count. Invalid data leaves
  the caller's snapshot unchanged. Cell identity consists of the window,
  control, stable row key and column. Store selection separately if it
  must survive rebinding. Visible cells use equal-width columns and a
  fixed row height with the clipped control as the viewport.

Run the parent T7 checker to replay window lifetime, focus restoration,
modal and menu input, drag delivery, virtualization, clipping, stable
keys, malformed source data and tree expansion on each target.
