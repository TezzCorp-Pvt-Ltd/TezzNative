# TezzNative desktop component catalog

These examples are runnable from the source checkout. The desktop SDK
includes the corresponding files under `examples/`. Check the platform
capabilities before using controls backed by desktop services.

| Build this | Start with | Public modules |
| --- | --- | --- |
| Responsive Grid, automatic scrolling, and live asset reload | [Desktop Starter](../TEZZ/examples/dx/desktop_starter.tn) and its [stylesheet](../TEZZ/examples/dx/desktop_starter_assets/theme.tcss) | `tzgui`, `tzgui.app`, `tzcss` |
| Compact toolbars, wrapping Flex rows, theme tokens, and localized layouts | [Notification settings](../TEZZ/examples/dx/native_theme.tn) and its [stylesheet](../TEZZ/examples/dx/native_theme.tcss) | `tzcss`, `tzgui` |
| Document editor, dialogs, and accessibility | [Retained Notes](../TEZZ/examples/dx/retained_notes.tn) | `tzgui.controls`, `tzgui.accessibility` |
| Native overlays, menus, and interface counters | [Network Meter](../TEZZ/examples/dx/network_meter.tn) | `tzgui_native`, `gui_win`, `net` |
| Native menus, editors, lists, trees, and resizable panes | [Workspace](../TEZZ/examples/dx/workspace.tn) | `tzgui.controls`, `tzgui.split`, `gui_win` |
| Docked and floating panels, saved layouts, and a property inspector | [Workspace Tools](../TEZZ/examples/dx/workspace_tools.tn) | `tzgui.dock`, `tzgui.dock_layout`, `tzgui.property`, `tzgui.choice`, `tzgui.calendar` |

Use the [desktop API guide](GUI_CORE.md) for layout, focus, navigation,
virtualized collections, animation, and desktop service contracts.
