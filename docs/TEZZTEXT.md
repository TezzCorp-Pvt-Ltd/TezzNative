# TezzText · single-line shaped glyph runs

[gui.glyphs](../TEZZ/lib/gui/glyphs.tn) keeps the positions, selection edges and coverage masks for one line together. A provider shapes a complete UTF-8 line in one synchronous call. TezzText copies the provider's masks into the run. Repainting another damaged tile uses those copies and the same positions as measurement. No provider callback, text address, external mask pointer or context survives the call.

## First use

[gui.glyphface](../TEZZ/lib/gui/glyphface.tn) connects the existing DejaVu Sans atlas, kerning and sampling routines in [gui.face](../TEZZ/lib/gui/face.tn) to the portable API. It supports sizes 10 through 64, weights 100 through 900 and the atlas's single-scalar, left-to-right repertoire. Unsupported text returns a layout error. A caller can retry the entire line with a more capable provider. Keep `GuiGlyphRun` and the tile surface in dedicated single-owner storage outside the guest stack.

~~~tn
import "gui.frames"
import "gui.tiles"
import "gui.glyphs"
import "gui.glyphface"

static let title:GuiGlyphRun
static let tile:GuiTileSurface
static let pixels:[u32;2048]

fn main() -> int:
  unsafe:
    let id = gui.glyphface.shape(&title,"Files",18,400)
    if id <= 0: ret 1
    let m = gui.glyphs.measure(&title,id)
    if m.advance < 1 || m.advance > 64: ret 2
    let g = gui.tiles.configure(&tile,64,32)
    let token = gui.tiles.begin(&tile,g,0,0xffffff)
    if gui.glyphs.paint(&title,id,&tile,token,0,4,0x182232,255) <= 0: ret 3
    if gui.tiles.submit(&tile,token,&pixels[0],256,sizeof(pixels),false) != 2048: ret 4
  ret 0
~~~

## Mixed-script labels

[gui.multiscript](../TEZZ/lib/gui/multiscript.tn) adds a portable shaper for short labels. Use `gui.multiscript.shape(&title,"Files אב 12.3",18,400)` in the example above, importing `gui.multiscript`. TezzKit can pass `gui.multiscript.provide` and `0 as *char` to `gui.kitpaint.prepare`. Keep each line within 128 graphemes, 512 UTF-8 bytes and the glyph storage limits below.

The provider resolves each complete cluster before emitting ink. Face 0 uses the original atlas and its ASCII kerning pairs. Face 1 adds 690 directly indexed glyphs and six combined Arabic marks, covering the remaining Latin Extended-A letters, Vietnamese vowels, basic Greek, Cyrillic, Hebrew letters, Arabic letters and punctuation, Arabic-Indic and Persian digits, contextual forms and combining marks. Both use the pinned DejaVu Sans 2.37 font files. The supplemental atlas uses a single 24 px strike for each of regular and bold, sampled at the requested size with baseline alignment. The font data and lookup tables are read-only. No installed fonts or external runtime libraries are needed.

The provider handles these cases within its repertoire.

- Canonically decomposed pairs such as `e` with a combining acute accent compose to a supported glyph while preserving the original grapheme boundary. For Vietnamese, `ệ` also accepts a dot below followed by a circumflex on the base letter or a precomposed `ê` followed by a dot below.
- When no precomposed glyph is available, a supported combining mark uses its font anchor. For example, `x́` emits two ink masks with one shared caret span. Marks contribute to the ink bounds and glyph budget, while the base determines the advance.
- Basic Arabic and selected Persian, Urdu and Sindhi letters choose isolated, initial, medial or final glyphs using adjacent joining letters. A lam followed by alef or one of its three common variants shapes into one glyph with a midpoint caret between the two logical letters. A trailing U+200C zero-width non-joiner inside a supported Arabic grapheme stops joining and ligation at its end. Supply logical letters. The shaper reserves presentation forms for its internal output.
- The first strong character chooses paragraph direction, defaulting to left-to-right. Implicit runs at levels 0 through 2 distinguish European and Arabic numbers and resolve currency signs, numeric separators, neutral spans, paired ASCII brackets and selected mirrored punctuation. Carets keep both affinities at a run boundary.

### Combining marks

The [offline anchor extractor](../TEZZ/tests/gui_t7/face/anchors.py) reads mark-to-base and mark-to-ligature attachment records from the two verified fonts. It stores 2,452 regular and 2,448 bold placements in units of 1/2048 em. Joining is resolved before anchor lookup. Each half of a lam-alef ligature can carry its own mark, as in `لَاَ`. At paint time the mark follows the base in the ink sequence and uses its own logical grapheme range.

| Bases | Supported marks when the font provides an anchor |
| --- | --- |
| ASCII letters | Acute, dot above, diaeresis, dot below and cedilla |
| Hebrew letters | U+05B0 through U+05B8, U+05BB and U+05BC |
| Supported Arabic-script contextual forms and lam-alef | U+064B through U+0652 |

Two marks can attach independently to the same base when one sits below a Latin letter and one above, or a Hebrew vowel below combines with a dagesh inside. Both input orders resolve to the same attachment sequence. The [advanced regression](../TEZZ/tests/regression/libraries/glyph_advanced.tn) checks shared caret boundaries, placement order, Vietnamese composition, Persian numbers, Urdu joining and suppression of lam-alef ligation. At 24 px the tested DejaVu Sans regular advances for `پژوهش` and `کھڑکی` round to 75 and 67 px respectively.

Arabic shadda U+0651 can combine with one vowel or tanwin U+064B through U+0650 in either order. The generator reads both GSUB substitutions and verifies the GPOS placements against shadda on each available base and ligature component. It uses temporary private glyph mappings only while rasterizing the pinned outlines. The runtime emits a single mark with zero advance. The [stack regression](../TEZZ/tests/regression/libraries/glyph_stacks.tn) checks all six pairs at three sizes in both weights and both halves of lam-alef.

The [mark regression](../TEZZ/tests/regression/libraries/glyph_marks.tn) checks offsets, visual order, caret affinity, advance and rejected combinations. The examples include `سَلَام`, `بِسْمِ` and `מֶלֶךְ`. Single marks have no independent advance. A standalone mark, a missing anchor or an unsupported stack such as shadda plus sukun delegates the complete line to the fallback. Each emitted mark consumes one of the 128 ink records.

### Portable Bengali

Face 4 adds 3,123 exact grapheme recipes per weight including pre-base vowels, split matras and selected conjuncts. Use `gui.multiscript.shape(&title,"সংগীত",24,400)` for a portable label. See [Bengali coverage and the screen reader test](TEZZTEXT_R14.md) for reproducible checks, the font license and TEZZOS integration.

### Portable Devanagari

Face 3 has 3,812 exact grapheme recipes per weight. The [generator](../TEZZ/tests/gui_t7/face/devanagari.py) shapes each supported sequence offline in Hindi using Noto Sans Devanagari. It stores only the distinct masks, their offsets and advances and the visual order. The same portable renderer handles every covered word on Windows, Linux and the TEZX guest. The two 24 px strikes use the primary line baseline.

For example, `कि` draws the short i sign before its consonant and `क्षि` selects the corresponding sign for a conjunct. Both glyphs share one logical selection. The [regression](../TEZZ/tests/regression/libraries/glyph_advanced.tn) checks words including `हिन्दी`, `नमस्ते`, `संगीत` and `विकाश` against reference advances, mixed Hebrew ordering and recovery after a rejected cluster. Use `gui.multiscript.shape(&title,"संगीत",24,400)` for an offline label. Keep the [SIL Open Font License](../TEZZ/tests/gui_t7/face/OFL-Devanagari.txt) with distributed font data.

Coverage includes basic consonant pairs, independent vowels, digits, common conjuncts with vowel signs and selected nasal and nukta combinations. An unsupported sequence such as `स्त्रि` delegates the whole line before any ink is emitted. The recipes assume Hindi shaping within each grapheme. Other languages, cross-grapheme positioning, explicit bidi controls, general mark stacking, CJK and emoji need a more capable provider. Other punctuation and mixed number sequences can differ from a full Unicode bidi implementation. For unrestricted text, supply a full shaper directly through `gui.glyphs.shape`.

To extend coverage, pass `(&extra) as *char` as the context of `gui.multiscript.provide`. Create `extra` as `GuiScriptFallback{provider:host,context:host_context}` with a synchronous callback matching the contract below. Keep both contexts live for the call. If the bundled provider lacks a cluster or the line is outside its size or cluster limits, the callback receives the complete original label before any glyph is emitted. Without this fallback the line fails with `GUI_TEXT_LAYOUT`. An emission failure such as exhausting mask storage aborts the line without retrying. The [multiscript regression](../TEZZ/tests/regression/libraries/glyph_multiscript.tn) demonstrates the callback and checks glyph identities, advances, visual order, selection, fallback and rejection.

### Hosted system shaping for TezzKit

For a Windows application or a [Linux Pango build](TEZZTEXT_R15.md) with an active GUI window, import `gui.hostglyph` and `gui.multiscript`. Keep one zero-initialized `GuiHostGlyphScratch` per owner thread in dedicated storage. On that thread validate field edits with `gui.hostglyph.shape(&run,text,14,400,&scratch)`. Draw with `gui.kitbatch.redraw_glass_fallback` using the same arguments as `redraw_glass` followed by `&fallback`.

~~~tn
let fallback = GuiScriptFallback{provider:gui.hostglyph.provide,context:(&scratch) as *char}
~~~

The bundled shaper runs first. On unsupported input, DirectWrite on Windows or Pango on Linux shapes the whole line with the system UI family and installed font cascade. To select the host directly, pass `gui.hostglyph.provide` and the scratch pointer cast to `*char` to `gui.glyphs.shape`. The host gets caret geometry and grayscale coverage from the same layout without touching the visible framebuffer. Face 2 records store consecutive coverage strips of up to 64 pixels. Their IDs index the strips. Use the logical caret and selection APIs for character positions.

Host input remains limited to 512 UTF-8 bytes, 64 pixel type and 16,384 bytes of ink coverage with a maximum height of 128 pixels. A TezzKit field still holds 63 UTF-8 bytes. Reject unavailable layouts and over-budget edits before publishing. Installed fonts determine glyph availability. Color layers are reduced to alpha coverage. Freestanding builds and Linux builds without Pango still need a separate provider. The [host regression](../TEZZ/tests/gui_t7/text_host/hostglyph.tn) checks tile pixels against direct drawing, bidi selection, Indic field hit testing and bounded failure.

### Ordered font providers

Use `gui.glyphs.shape_fonts` with one to eight `GuiFontCandidate` records. Each record holds a shaping callback, optional family override and borrowed context. Try a fast primary face, then the multilingual shaper and finally a platform provider for unsupported scripts. The platform provider must supply its own fonts. A provider indicates missing coverage by returning `GUI_TEXT_LAYOUT`. Each retry receives the whole line, empty mask storage and fresh geometry. Failed emissions, exhausted capacity, incomplete edges or invalid bounds abort the run. The previous run becomes stale on a new shape attempt.

~~~tn
fonts:[GuiFontCandidate;2]
fonts[0] = GuiFontCandidate{provider:gui.glyphface.provide}
fonts[1] = GuiFontCandidate{provider:gui.multiscript.provide}
let serial = gui.glyphs.shape_fonts(&title,"سلام",24,400,"ui",&fonts[0],2)
~~~

For a TezzKit field, pass `gui.glyphs.provide_fonts` and a pointer to `GuiFontSearch{candidates:&fonts[0],count:2}` cast to `*char` during `gui.kitpaint.prepare`. Keep the records and their contexts alive until the call returns. The [field test](../TEZZ/tests/regression/libraries/kit_preedit.tn) checks this path with a real Arabic run. The [fallback test](../TEZZ/tests/regression/libraries/glyph_fallback.tn) uses a synthetic final provider for Hindi, CJK and emoji to verify selection and retry behavior. This test does not establish glyph fidelity for those scripts.

### Editing with platform offsets

Use [core.text](../TEZZ/lib/core/text.tn) to map a valid borrowed UTF-8 span. `position(text,cluster)`, `from_bytes(text,offset)` and `from_utf16(text,offset)` return the same boundary as a `CoreTextPosition` with `cluster`, `bytes` and `utf16` fields. All are zero-based. An invalid position returns −1 in all fields. Offsets must lie at extended grapheme boundaries, including when a cluster contains multiple scalars. Recompute them after edits.

Use `gui.typography.select_utf16` for directional selection within committed text. The composition string passed to `gui.typography.preedit_utf16` is UTF-8. Its anchor and caret are UTF-16 offsets relative to that string. A rejected edit preserves the previous composition and the original selection. Read `display_anchor` and `display_caret` for grapheme indices or `display_utf16` for offsets in the displayed string. Splicing can join graphemes at either edge, so both ends move to the next valid boundary if needed. The [offset regression](../TEZZ/tests/regression/libraries/glyph_utf16.tn) covers surrogate pairs, flags, ZWJ sequences, combining marks, conjuncts and reversed selections.

For a focused TezzKit field, call `gui.kit.preedit_utf16(view,serial,id,editor,text,anchor,caret)` with the displayed frame's serial. An empty preedit with both endpoints zero cancels. Call `gui.kit.edit` to commit a single undoable change. Stale frames, unfocused fields, split clusters and previews exceeding 63 UTF-8 bytes are rejected. The standalone editor still permits 512 bytes.

To reproduce the supplemental atlas, use Pillow and a directory containing the same two SHA-256-pinned font files as the primary generator. The generator reads the font license from the existing face directory. Run `python -B TEZZ/tests/gui_t7/face/scripts.py FONT_DIRECTORY --check` to compare, or omit `--check` to regenerate.

## Custom shaping provider

Use `gui.glyphs.shape(&run,text,size,weight,family,provider,context)`. The callback receives `text:str,size:int,weight:int,family:str,offsets:*u16,count:int,edges:*i32,run:*GuiGlyphRun,context:*char` and returns the pixel advance or a negative error. The [mixed-direction fixture](../TEZZ/tests/regression/libraries/glyph_run.tn) contains a minimal synthetic provider.

- The input follows [gui.typography](../TEZZ/lib/gui/typography.tn). One line, no control characters, up to 512 UTF-8 bytes. `count` is the number of legal grapheme boundaries, including the end of the string. Each read-only offset is a byte position. An empty line has zero advance and needs no callback.
- Resolve fonts, visual ordering and ligatures for the whole line. Write two positions per boundary. `edges[2*i]` is the leading edge for the following cluster. `edges[2*i+1]` is the trailing edge for the preceding cluster. Use the available outer edge for both positions at either end. Every edge must be within zero and the line advance, including both positions at direction changes.
- Call `gui.glyphs.emit(run,glyph,mask,pitch,capacity)` in visual paint order. `GuiGlyph` contains the provider's nonnegative `face` and `id`, logical half-open grapheme indices `first` and `last`, and the device-pixel ink rectangle `x,y,w,h` relative to the line origin. Multiple marks can share the same grapheme. A ligature can span several graphemes. Whitespace can carry edges alone.
- Supply an A8 coverage mask with byte pitch at least the glyph width. The last readable byte must be within the stated capacity. The source must be readable, separate from the run and live for the duration of `emit`. Each mask can be up to 64×128, subject to the 16 KiB total. There are 128 ink records per run. The first emission failure invalidates the complete line, including when the provider ignores the error.
- A positive result from `shape` is a serial local to this storage. A subsequent shape attempt retires the old serial, even if the new line fails. Do not reuse a serial on a different run. Callbacks cannot reenter shape on an active run. Never access a run concurrently while shaping.

## Geometry and rendering

- `measure` returns the pixel advance, grapheme count, ink record count and the union of mask rectangles. Ink may overhang the advance. Negative advance indicates an invalid run. `glyph` indexes visual paint order. Invalid requests return id −1.
- `hit` converts an x coordinate relative to the line origin to a logical caret position. `caret` accepts the logical position and a boolean selecting the preceding affinity. `selection` accepts anchor and cursor in either order and writes one `GuiTextSpan` per selected grapheme in logical order. Supply writable storage for the entire selection. Insufficient capacity rejects before writing. Use separate highlight rectangles when adjacent logical spans are visually separated.
- `paint` takes a live [tile](TEZZGRAPHICS.md) token, integer origin, RGB color and opacity from 0 through 255. Glyphs crossing tile boundaries use the same mask offsets. The return value counts nonzero pixel writes, including overdraw. Rebuild the run when text, scale, font or shaping policy changes.

Automatic font discovery, multiline wrapping, color emoji and a system IME remain outside this single-line API. The [offline atlas test](../TEZZ/tests/regression/libraries/glyph_face.tn) checks actual glyph coverage and positioning against the existing T7 reference.

## Verification

Point `TEZZ_SDK_ROOT` at a staged kit containing both the current `lib` directory and matching runtime architecture in `bin`. Using the checkout's bare library directory can select the wrong runtime on Windows ARM64 hosts running x64 code.

~~~powershell
python -B TEZZ/tests/run.py --compiler $env:TEZZC --sdk-root $env:TEZZ_SDK_ROOT --backend all --filter /libraries/glyph_ --out build/l7-regression
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest "$env:TEZZ_SDK_ROOT/bin/sdk.iso" --out build/l7-guest --guest-task glyph_marks --guest-task glyph_multiscript --guest-task glyph_advanced --guest-task glyph_stacks
~~~

The [guest stack test](../TEZZ/tests/concurrency_t4/support/glyph_stacks.tn) batches all six vowels in a connected Arabic label for each ordering, size and weight. This keeps the default and optimized runs within the original guest deadline. The separate host fixture checks each vowel individually, both lam-alef components and invalid combinations.
