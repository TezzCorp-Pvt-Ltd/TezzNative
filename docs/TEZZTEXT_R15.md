# TezzText r15 · Hosted fallback and public labels

30 December 2026 · Linux ARM64 under WSL, isolated X11 sessions

## What changed

The [host adapter](../TEZZ/lib/gui/hostglyph.tn) already supplied an optional whole-line fallback for portable glyphs. On Linux, a request for coverage used to fail even when a Pango layout was available. The r14 [hostglyph test](../TEZZ/tests/gui_t7/text_host/hostglyph.tn) returned 13 in that configuration.

The Linux runtime now resolves the entire UTF-8 line with the system font cascade. It takes both visual coverage and logical caret positions from one Pango layout. Cairo writes a private alpha mask using exactly the same ink bounds as the direct paint path. The mask never reads the active window. Missing glyphs reject the run, arbitrary color layers reduce to alpha and a capacity failure leaves the caller's mask untouched. Use the [host shaping API](TEZZTEXT.md#hosted-system-shaping-for-tezzkit) with dedicated scratch space. The bundled provider remains first unless the application selects the host directly.

The [AT-SPI bridge](../TEZZC/src/host_gui_atspi.c) publishes read-only AtkText on public semantic labels and status text. It exposes only the published name. Scalar offsets, partial reads and character counts work independently of multibyte UTF-8 lengths. Pango-enabled builds support queries by grapheme, word, sentence and single-line range. Updating an existing public label emits deletion and insertion events. Removing an object invalidates its live text source. TezzKit edit fields still withhold drafts and expose focus and accessible names.

## Repeat the tests

Use a Linux build of TEZZC with a matching SDK and a GUI runtime compiled with X11, PangoCairo, FreeType, Fontconfig and ATK bridge support. Install Noto fonts covering the scripts in the tests, Xvfb, Openbox, D-Bus, Python pyatspi, Orca, Speech Dispatcher and eSpeak NG. Use a short Linux artifact path for the speech socket. Test programs run inside private X11 sessions.

~~~sh
sh TEZZ/tests/gui_t7/text_host/check_linux.sh "$TEZZC" "$RUNTIME_DIR/libtnrt-native.so" /tmp/text-check
~~~

All three programs passed under both default compilation and `--ir-opt=all` using the Linux ARM64 r14 compiler and this isolated r15 runtime with Pango 1.57.0. The test runner copies the requested runtime after each compile and prints both SHA-256 digests.

| Program | Evidence |
|---|---|
| [hostglyph](../TEZZ/tests/gui_t7/text_host/hostglyph.tn) | Exact tile pixels versus direct drawing at 18 and 36 px, mixed bidi, Indic field hit testing, invalidation and insufficient storage. |
| [pango](../TEZZ/tests/gui_t7/text_host/pango.tn) | Six lines beyond atlas coverage including Thai, Khmer, Tamil, Gujarati, Malayalam and mixed Latin, Hebrew, Thai and Bengali. Checks advances, bounded caret and hit coordinates, spaces, malformed offsets and guard bytes. |
| [kitaccess](../TEZZ/tests/gui_t7/text_host/kitaccess.tn) with [Orca](../benchmarks/gui/kit_orca.py) | A decomposed Latin accent and Bengali label preserve scalar ranges and grapheme navigation. The dialog hides the label and field. Orca requested speech for “Review changes.” The probe dismissed the modal through AT-SPI. |

The isolated run used compiler SHA-256 `3f0c30e3fdb39b94499fa742e82315d7f86fb01d035529bc38c2c2bb3b5c67bf` and runtime SHA-256 `6aae71fc65ec6ec5fbd3690bee8aad7fcb3764a972d8a2f9dcd69d4cf5ab48e3`. The two Linux translation units also passed syntax checks without Pango. The Orca test uses a null audio device. No audible output or Braille was qualified.

## TEZZOS work still required

1. Connect a native full-run shaping provider and installed-font service through the existing provider contract. Share one shaped run between drawing, hit tests and selection. Carry document layout, multiline navigation, color glyphs and fallback fonts separately. The Linux provider depends on hosted libraries. TEZX guests retain their portable tables.
2. Publish stable semantic IDs, read-only public ranges, focus and text-change events through a native accessibility service. Preserve private field exclusions and modal scope. Add trustworthy per-character bounds from the shaped layout before supporting point queries.
3. Verify speech output, Braille navigation, input methods, stale IDs and focus restoration on real devices. The Linux test covers text retrieval and an Orca dialog announcement. It does not verify every reader or a TEZZOS screen reader.
