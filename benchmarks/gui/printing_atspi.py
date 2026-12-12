"""Check the print preview in the isolated Orca and GTK file-printer session."""

import pathlib
import subprocess
import sys

import pyatspi

from semantics_atspi import until


def find_visible(root, name, role):
    if (root.name == name and root.getState().contains(pyatspi.STATE_SHOWING)
            and (role is None or root.getRole() == role)):
        return root
    for child in root:
        found = find_visible(child, name, role)
        if found is not None:
            return found
    return None


def named(root, name, role=None):
    return until(lambda: find_visible(root, name, role), name)


def click(node):
    x, y, width, height = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    assert x >= 0 and y >= 0 and width > 0 and height > 0, node.name
    subprocess.run(['xdotool', 'mousemove', str(x + width // 2), str(y + height // 2), 'click', '1'], check=True)


def spoken(work, message):
    record = f"SPEECH OUTPUT: '{message}'"
    until(lambda: record in (work / 'orca.log').read_text(errors='replace'), record)


def test_print_preview(work):
    desktop = pyatspi.Registry.getDesktop(0)
    preview = named(desktop, 'Print preview')
    click(named(preview, 'Next'))
    named(preview, 'Page 2 of 2', pyatspi.ROLE_STATUS_BAR)
    spoken(work, 'Page 2 of 2')
    click(named(preview, 'All pages'))
    named(preview, 'Current page')
    click(named(preview, 'Print'))
    dialog = named(desktop, 'Workshop inventory')
    click(named(dialog, 'Cancel'))
    named(preview, 'Cancelled', pyatspi.ROLE_STATUS_BAR)
    spoken(work, 'Cancelled')

    click(named(preview, 'Print'))
    dialog = named(desktop, 'Workshop inventory')
    click(named(dialog, 'Print to File'))
    click(named(dialog, 'Print'))
    named(preview, 'Sent to the print service', pyatspi.ROLE_STATUS_BAR)
    spoken(work, 'Sent to the print service')
    pdf = until(lambda: next((p for p in work.rglob('*.pdf') if p.stat().st_size > 1024), None), 'PDF output')
    info = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
    assert any(line.split() == ['Pages:', '1'] for line in info.splitlines()), info

    print('PASS GTK file printer, one-page selection and Orca print announcements')
    print(pdf)


if __name__ == '__main__':
    test_print_preview(pathlib.Path(sys.argv[1]))
