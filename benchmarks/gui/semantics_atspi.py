"""Probe Workspace through the desktop AT-SPI bus from a second process."""
import argparse
import subprocess
import time

import pyatspi
from gi.repository import GLib


def find(root, name, role=None):
    if root.name == name and (role is None or root.getRole() == role):
        return root
    for child in root:
        found = find(child, name, role)
        if found is not None:
            return found
    return None


def until(probe, label):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        try:
            context = GLib.MainContext.default()
            while context.pending():
                context.iteration(False)
            result = probe()
            if result is not None and result is not False:
                return result
        except (LookupError, RuntimeError):
            pass
        time.sleep(0.05)
    raise AssertionError(f"AT-SPI did not expose {label}")


def named(root, name, role=None):
    return until(lambda: find(root, name, role), name)


def act(element, name):
    actions = element.queryAction()
    index = next(i for i in range(actions.nActions) if actions.getName(i) == name)
    assert actions.doAction(index), name


def test_workspace(strict=False):
    root = named(pyatspi.Registry.getDesktop(0), "TezzNative Workspace")
    table = named(root, "Task records")
    assert table.getRole() == pyatspi.ROLE_TABLE
    assert 0 < table.childCount < 64
    row = named(table, "Task 000001")
    assert "Engineering" in row.description
    assert table.querySelection().selectChild(0)
    until(lambda: row.getState().contains(pyatspi.STATE_SELECTED), "table selection")

    search = named(root, "Search records")
    assert search.getRole() == pyatspi.ROLE_ENTRY
    query = search.queryEditableText()
    assert query.setTextContents("Task 100000")
    named(table, "Task 100000")
    until(lambda: table.queryTable().nRows == 1 and table.childCount == 5, "filtered row and four headers")

    act(named(root, "Collections"), "click")
    folders = named(root, "Folders")
    delivery = named(folders, "Delivery")
    assert delivery.getState().contains(pyatspi.STATE_EXPANDABLE)
    act(delivery, "expand")
    until(lambda: delivery.getState().contains(pyatspi.STATE_EXPANDED), "expanded branch")
    closed = named(delivery, "Completed")
    act(closed, "select")
    until(lambda: closed.getState().contains(pyatspi.STATE_SELECTED), "selected tree row")

    divider = named(root, "Resize Folders and Bookmarks", pyatspi.ROLE_SLIDER).queryValue()
    before = folders.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    start = divider.currentValue
    target = min(start + 150, divider.maximumValue)
    assert target > start
    divider.currentValue = target
    until(lambda: abs(divider.currentValue - target) <= 2, "split pane value change")
    until(lambda: folders.queryComponent().getExtents(pyatspi.DESKTOP_COORDS) != before, "resized folders pane")
    assert closed.getState().contains(pyatspi.STATE_SELECTED)

    act(delivery, "collapse")
    until(lambda: not delivery.getState().contains(pyatspi.STATE_EXPANDED), "collapsed branch")

    act(named(root, "Controls"), "click")
    toggle = named(root, "Background work")
    assert toggle.getRole() == pyatspi.ROLE_TOGGLE_BUTTON
    assert toggle.getState().contains(pyatspi.STATE_CHECKED)
    act(toggle, "click")
    until(lambda: not toggle.getState().contains(pyatspi.STATE_CHECKED), "unchecked toggle")

    slider = named(root, "Processing speed", pyatspi.ROLE_SLIDER).queryValue()
    assert slider.minimumValue == 0 and slider.maximumValue == 100
    assert slider.currentValue == 55
    slider.currentValue = 92
    until(lambda: slider.currentValue == 90, "slider value and step")
    progress = named(root, "Progress", pyatspi.ROLE_PROGRESS_BAR).queryValue()
    until(lambda: progress.currentValue == 90, "progress value")

    field = named(root, "Workspace name", pyatspi.ROLE_ENTRY)
    assert field.getRole() == pyatspi.ROLE_ENTRY
    announcements = []
    def on_announcement(event):
        if event.type.startswith("object:announcement"):
            announcements.append((event.any_data, event.detail1))
        elif not strict:
            announcements.append((event.source.name, None))
    pyatspi.Registry.registerEventListener(on_announcement, "object:announcement", "object:visible-data-changed")
    act(named(root, "Validate"), "click")
    status = named(root, "Required.")
    assert status.getRole() == pyatspi.ROLE_STATUS_BAR
    until(lambda: ("Required.", 1) in announcements or (not strict and any(
        message == "Required." for message, _ in announcements)), "live validation announcement")
    assert field.queryEditableText().setTextContents("Accessible workspace")
    act(named(root, "Validate"), "click")
    named(root, "Name accepted.")
    until(lambda: ("Name accepted.", 1) in announcements or (not strict and any(
        message == "Name accepted." for message, _ in announcements)), "live success announcement")
    pyatspi.Registry.deregisterEventListener(on_announcement, "object:announcement", "object:visible-data-changed")
    print("PASS external AT-SPI table, tree, split pane, range, native editor, form and live status")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--polite-announcements", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    proc = subprocess.Popen(args.command)
    try:
        test_workspace(args.polite_announcements)
        if proc.poll() is not None:
            raise RuntimeError(f"Workspace exited with {proc.returncode}")
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
