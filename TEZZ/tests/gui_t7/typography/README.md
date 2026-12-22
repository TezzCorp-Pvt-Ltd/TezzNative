# T7 text editing and geometry

Import `gui.typography` and give each single-line field one zero-initialized
`GuiTextEditor`. The editor owns up to 512 UTF-8 bytes and four prior edits.
All pointer arguments and synchronous callbacks require one owner, live
storage and no re-entry.

- `select`, `anchor`, `caret` and `display_caret` use logical extended grapheme
  indices. Use `select` to set both ends, including reverse selections.
  `commit`, `erase`, `undo` and `redo` track edits and selection history.
- `preedit` takes a grapheme cursor in the composition string. Use `display`
  for preview and `value` for committed text. Both are borrowed until the next
  mutation. An empty preedit with cursor zero or `cancel` clears the preview.
  Only a committed change adds history.
- `copy` passes a selected byte span to the provider. Consume exactly the
  supplied length. A cut proceeds only on successful delivery. `paste` accepts
  an explicit readable byte span. Invalid UTF-8, line breaks and embedded
  NULs are rejected. Both clipboard operations require composition to end.
- `shape` passes the complete string and UTF-8 byte offsets to a provider
  matching `GuiSurfaceFont.edges`. It checks the two pixel edges per offset
  against the returned advance. On error the cluster count is negative.
  `span` gives a visual rectangle's horizontal edges and direction for each
  logical cluster. `hit` maps a pixel coordinate back to a logical caret.

The portable tests use deterministic geometry and injected clipboard and
input method events. The host supplies actual font shaping, fallback, input
method events and clipboard integration. TEZZOS provider integration remains
separate.

From the repository root on Windows, with the T6 x64 compiler, runtime,
Consolas and Nirmala UI installed, run the hosted checks in a fresh output
directory.

```powershell
python -B TEZZ/tests/gui_t7/text_host/check.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --runtime-dir build/t6/rt --out build/t7/text-host
```

The hosted runner verifies missing glyphs with GDI, compares fallback ink
against Nirmala UI at 18 and 36 pixels, tests DirectWrite bidi edges and
Devanagari shaping, and reruns retained input and bidi tests. It saves the
measurements and binary hashes in `report.json`. Font substitutions can
change these measurements or fail the required font checks.
