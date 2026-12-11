"""Verify fresh spoken output from Orca for a running Workspace window."""
import argparse
from pathlib import Path
import time

import pyatspi

from semantics_atspi import act, named, until


def spoken(log, offset, text):
    def check():
        with log.open("rb") as stream:
            stream.seek(offset)
            output = stream.read().decode("utf-8", errors="replace")
        return f"SPEECH OUTPUT: '{text}'" in output

    until(check, f"Orca speech {text}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="Orca --debug-file from the same desktop session")
    log = parser.parse_args().log
    root = named(pyatspi.Registry.getDesktop(0), "TezzNative Workspace")

    controls = named(root, "Controls")
    offset = log.stat().st_size
    assert controls.queryComponent().grabFocus()
    act(controls, "click")
    spoken(log, offset, "Controls")
    entry = named(root, "Workspace name", pyatspi.ROLE_ENTRY)
    offset = log.stat().st_size
    assert entry.queryComponent().grabFocus()
    spoken(log, offset, "Workspace name")

    validate = named(root, "Validate")
    editor = entry.queryEditableText()
    offset = log.stat().st_size
    act(validate, "click")
    spoken(log, offset, "Required.")
    # Orca coalesces bursts of announcements from the same accessible object.
    time.sleep(1.3)
    assert editor.setTextContents("Screen reader test")
    offset = log.stat().st_size
    act(validate, "click")
    spoken(log, offset, "Name accepted.")

    collections = named(root, "Collections")
    offset = log.stat().st_size
    assert collections.queryComponent().grabFocus()
    act(collections, "click")
    spoken(log, offset, "Collections")

    folder = named(named(root, "Folders"), "Delivery")
    offset = log.stat().st_size
    act(folder, "expand")
    spoken(log, offset, "expanded")
    child = named(folder, "Completed")
    offset = log.stat().st_size
    act(child, "select")
    spoken(log, offset, "Completed.")
    act(folder, "collapse")
    until(lambda: not folder.getState().contains(pyatspi.STATE_EXPANDED), "collapsed folder")

    bookmark = named(named(root, "Bookmarks"), "Assigned to me")
    offset = log.stat().st_size
    act(bookmark, "select")
    spoken(log, offset, "Assigned to me.")
    until(lambda: bookmark.getState().contains(pyatspi.STATE_SELECTED), "selected bookmark")
    print("PASS Orca spoke the form label, both validation messages, tree navigation, and list selection")


if __name__ == "__main__":
    main()
