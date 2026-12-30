# Bengali labels and modal dialogs in TezzKit

## Portable labels

The [multiscript provider](../TEZZ/lib/gui/multiscript.tn) resolves each Bengali grapheme against the [portable atlas](../TEZZ/lib/gui/bengali.tn). Its lookup key includes every scalar in order and uses a separate table for each script. A supported syllable keeps one logical grapheme range across all masks. For example, the vowel in `কি` appears to the left of the consonant while the caret moves across both at once.

Noto Sans Bengali regular and bold each supply 3,123 recipes. The offline builder shapes the repertoire with HarfBuzz and stores glyph positions, masks and selected advance adjustments between adjacent clusters. The adjustments matter for words such as `সংগীত`. This is a bounded provider for labels. It has no general OpenType engine at runtime, no arbitrary contextual substitution across clusters and no dictionary-based line breaking. An unsupported cluster, a sequence longer than six scalars or a mixed-script syllable delegates the whole line. Supply a full shaping provider through `GuiScriptFallback` or handle `GUI_TEXT_LAYOUT`. A rejected run invalidates its earlier serial.

Keep the [Bengali SIL Open Font License](../TEZZ/tests/gui_t7/face/OFL-Bengali.txt) with distributed font data. To reproduce the atlas, place `NotoSansBengali-Regular.ttf` and `NotoSansBengali-Bold.ttf` in a local directory. The builder pins their SHA-256 digests. The offline check used uharfbuzz 0.57.0 and Pillow 12.3.

~~~sh
python -B TEZZ/tests/gui_t7/face/bengali.py /path/to/fonts --check
~~~

The [Bengali fixture](../TEZZ/tests/regression/libraries/glyph_bengali.tn) checks 13 inputs at 24 px against full-word HarfBuzz reference advances for both weights. It also checks visual order, mixed Latin, Hindi and Bengali labels, caret positions and stale runs. It passed the T2 runner independently in three Windows x64 modes, three Linux x64 modes and five TEZX x64 modes. The guest check uses the original timeout and batched Arabic test. Running the longer unbatched Arabic host fixture in the VM exceeded its deadline.

~~~powershell
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest "$env:TEZZ_SDK_ROOT/bin/sdk.iso" --out build/text-guest --guest-task glyph_bengali --guest-task glyph_advanced --guest-task glyph_stacks
~~~

## Dialogs and screen readers

TezzKit publishes an open confirmation panel with `TZ_ROLE_DIALOG` (20) and a modal state. Ship the matching runtime. On Linux the bridge exposes an AT-SPI dialog. On Windows MSAA receives `ROLE_SYSTEM_DIALOG` (18). The fixture keeps private field values out of exposed text and confines its accessible actions to the current dialog.

The [Orca test](../TEZZ/tests/gui/kit_orca_linux.sh) uses Xvfb, Openbox, D-Bus, AT-SPI, Python pyatspi, Orca and Speech Dispatcher with eSpeak NG. Build [kitaccess](../TEZZ/tests/gui_t7/text_host/kitaccess.tn) for the host architecture with the matching runtime. Run the test in a short Linux path so the speech socket fits.

~~~sh
sh TEZZ/tests/gui/kit_orca_linux.sh ./kitaccess /tmp/kit-reader
~~~

On Linux ARM64 under WSL, the test invoked Apply over AT-SPI and observed fresh Orca speech output containing “Review changes.” It checked that the edit was focusable without exporting its private value, verified that background controls disappeared, and invoked Cancel inside the modal. The speech device was the ALSA null sink. This verifies the screen reader's output request. Audible speech, Braille, Narrator and the TEZZOS desktop require separate testing.

## TEZZOS adoption

- Measure the linked image and startup budget on the target. Include the pinned license whenever this face ships.
- Use the same shaped run for rendering, hit testing and caret movement. Keep each UTF-8 grapheme intact through selection and scrolling.
- Publish the dialog role, modal state, title, focus and buttons through the native accessibility service. Hide background actions until close and reject stale identifiers. Keep private drafts out of values, announcements and logs.
- Verify announcements, focus restoration, keyboard escape, selection and IME composition on physical hardware before claiming native reader coverage.
