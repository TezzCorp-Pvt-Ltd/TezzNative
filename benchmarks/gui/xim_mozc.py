"""Exercise Workspace's native X11 editor with the real Fcitx5/Mozc IME."""
import subprocess
import sys

import pyatspi

from semantics_atspi import named, until


def command(*args):
    return subprocess.check_output(args, text=True, timeout=8).strip()


def keys(*values):
    command("xdotool", "key", "--delay", "110", *values)


def verify():
    window = command("xdotool", "search", "--sync", "--name", "TezzNative Workspace").splitlines()[0]
    command("xdotool", "windowfocus", "--sync", window)
    keys("ctrl+f")
    command("fcitx5-remote", "-o")
    command("fcitx5-remote", "-s", "mozc")
    assert command("fcitx5-remote", "-n") == "mozc"
    root = named(pyatspi.Registry.getDesktop(0), "TezzNative Workspace")
    editor = named(root, "Search records")
    text = editor.queryText()

    def value():
        return text.getText(0, text.characterCount)

    composition = ("k", "y", "o", "u", "space", "space")
    keys(*composition)
    assert value() == "", "Uncommitted composition changed the field"
    keys("Escape", "Escape")
    assert value() == "", "Cancelling composition changed the field"
    keys(*composition, "Return")
    japanese = until(lambda: value() or None, "Japanese commit")
    assert any("\u3040" <= char <= "\u9fff" for char in japanese), repr(japanese)
    keys("ctrl+z")
    until(lambda: value() == "", "undo of one Japanese commit")
    assert editor.queryEditableText().setTextContents("Replace")
    keys("ctrl+a", *composition, "Return")
    replacement = until(lambda: value() not in ("", "Replace") and value(), "replacement of the selection")
    assert "Replace" not in replacement and any("\u3040" <= char <= "\u9fff" for char in replacement)
    keys("ctrl+z")
    until(lambda: value() == "Replace", "undo preserving the replaced text")
    print("PASS Fcitx5/Mozc XIM composition, cancellation, commit, replacement, and undo")


if __name__ == "__main__":
    with subprocess.Popen(sys.argv[1:]) as app:
        try:
            verify()
        finally:
            app.terminate()
