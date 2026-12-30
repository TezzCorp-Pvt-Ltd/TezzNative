"""Read the TezzKit access fixture using Orca in an isolated X11 desktop."""
from pathlib import Path
import sys
import pyatspi
from orca_workspace import spoken
from semantics_atspi import act, named, find


def main(log):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = named(pyatspi.Registry.getDesktop(0), "TezzKit Access")
    edit = named(root, "Track name", pyatspi.ROLE_ENTRY)
    assert edit.getState().contains(pyatspi.STATE_FOCUSABLE)
    assert not edit.description
    assert "Text" not in edit.get_interfaces()
    caption = "Menu e\u0301 বাংলা"
    label = named(root, caption, pyatspi.ROLE_LABEL)
    assert "EditableText" not in label.get_interfaces()
    text = label.queryText()
    assert text.characterCount == len(caption)
    assert text.getText(0, -1) == caption
    assert text.getText(5, 7) == caption[5:7]
    assert text.getStringAtOffset(6, pyatspi.TEXT_GRANULARITY_CHAR) == (caption[5:7], 5, 7)
    assert text.getStringAtOffset(1, pyatspi.TEXT_GRANULARITY_WORD) == ("Menu ", 0, 5)
    assert text.getStringAtOffset(8, pyatspi.TEXT_GRANULARITY_LINE) == (caption, 0, len(caption))
    apply = named(root, "Apply", pyatspi.ROLE_PUSH_BUTTON)
    offset = log.stat().st_size
    act(apply, "click")
    spoken(log, offset, "Review changes.")
    dialog = named(root, "Confirm", pyatspi.ROLE_DIALOG)
    assert dialog.getState().contains(pyatspi.STATE_MODAL)
    cancel = named(dialog, "Cancel", pyatspi.ROLE_PUSH_BUTTON)
    assert find(root, "Track name") is None
    assert find(root, "Apply") is None
    assert find(root, caption) is None
    assert "Test draft" not in log.read_text(errors="replace")
    act(cancel, "click")
    print("PASS AT-SPI Unicode label, Orca announcement, private edit, modal isolation and cancellation")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
