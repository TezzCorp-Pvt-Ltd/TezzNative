"""Exercise native inventory cells, headers, and input through AT-SPI."""

import subprocess
import sys

import pyatspi

from semantics_atspi import act, named, until


def drag(x, y, target):
    subprocess.run(["xdotool", "mousemove", str(x), str(y), "mousedown", "1",
                    "sleep", ".08", "mousemove", str(target), str(y), "sleep", ".08",
                    "mouseup", "1"], check=True)


app = subprocess.Popen(sys.argv[1:])
try:
    root = named(pyatspi.Registry.getDesktop(0), "TezzNative Inventory")
    grid = named(root, "Inventory grid", pyatspi.ROLE_TABLE)
    table = grid.queryTable()
    assert table.nRows == 25000 and table.nColumns == 24
    assert table.getColumnHeader(0).name == "Item"
    header = table.getColumnHeader(1)
    assert header.name == "Units" and header.getRole() == pyatspi.ROLE_TABLE_COLUMN_HEADER
    cell = table.getAccessibleAt(0, 1)
    assert cell.name == "1" and cell.getRole() == pyatspi.ROLE_TABLE_CELL
    assert "Row 1, column 2, Units" in cell.description
    assert "TableCell" in cell.get_interfaces()

    box = header.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    drag(box.x + box.width - 2, box.y + 10, box.x + box.width + 22)
    until(lambda: header.queryComponent().getExtents(pyatspi.DESKTOP_COORDS).width > box.width, "resized column")
    first = table.getColumnHeader(0).queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    drag(box.x + 14, box.y + 10, first.x + 14)
    until(lambda: table.getColumnHeader(0).name == "Units", "reordered column")
    moved = table.getAccessibleAt(0, 0)
    assert moved == cell and "Row 1, column 1, Units" in cell.description

    act(cell, "click")
    editor = named(root, "Units", pyatspi.ROLE_ENTRY)
    assert editor.queryEditableText().setTextContents("42")
    subprocess.run(["xdotool", "key", "Return"], check=True)
    until(lambda: table.getAccessibleAt(0, 0).name == "42", "edited cell")
    assert table.getAccessibleAt(0, 0) == cell
    act(header, "click")
    until(lambda: "ascending" in header.description, "accessible sort")
    search = named(root, "Filter inventory", pyatspi.ROLE_ENTRY)
    assert search.queryEditableText().setTextContents("Item 25000")
    until(lambda: table.nRows == 1, "filtered table")
    assert table.getAccessibleAt(0, 1).name == "Item 25000"
    print("PASS external AT-SPI table counts, headers, stable cells, resize, reorder, edit and filter", flush=True)
finally:
    if app.poll() is None:
        app.terminate()
    app.wait(timeout=5)
