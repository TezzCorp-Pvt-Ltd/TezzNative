# T3 text and JSON fixtures

Run [the core gate](../check.py) from the checkout. Each program returns
42 with empty output on success. The programs use caller-owned byte spans
and need no heap, file access or platform text services.

```powershell
python -B TEZZ/tests/core_t3/check.py --tezzc build/t3/ms/TEZZC/tezzc.exe --out build/t3-text-run --case text_corpus --case text_unicode_ok --case text_unicode_bad --case text_json_ok --case text_json_bad
```

Use a fresh output directory. Append `--full` to exercise each IR pass
individually or `--guest TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso` to run
the default and combined TEZX images in the trusted SDK guest.

## Borrowed text

`core.text.view(data, bytes)` validates an explicit UTF-8 span, including
embedded NUL. `terminated(data, capacity)` stops at the first NUL within
the given capacity. The caller supplies readable storage and keeps it
unchanged and live for every derived `CoreText`. Use the constructors
instead of filling in record fields manually. Check `data != 0` for success.
A valid empty span has a non-null pointer and zero bytes. A slice may end
before a terminator or point just past the last byte when empty. Always
use its byte count when reading it.

`bytes` and `scalars` describe the span. `clusters` counts Unicode extended
grapheme clusters and `slice(text, first, last)` indexes those clusters
with an exclusive upper bound. Both scan forward from the beginning.
`equal` compares valid views byte for byte, preserving distinctions such
as combining and precomposed spellings.

- `unicode_ok.tn` checks combining marks, emoji modifiers and ZWJ sequences,
  paired regional indicators, CRLF, an Indic conjunct, NUL and U+10FFFF.
- `unicode_bad.tn` checks truncation, overlong encodings, surrogates, stray
  continuation bytes, scalar overflow, missing terminators and bad indices.
- `corpus.py` reads the repository's [Unicode 17 break cases](../../regression/modularization/support/unicode-17/GraphemeBreakTest.txt)
  on the build host. Its generated program checks all 766 counts and each
  cluster's start and byte length using the source file's break markers.

## JSON token events

`core.json.parse(data, bytes)` returns the root kind, node count and a
`JsonError`. Check `error.code == 0` because JSON null is a successful root
with kind zero. Failure gives kind −1, zero nodes and a byte offset, which
can equal the span length for unexpected end of input. Keys do not add
nodes. Limits follow `json.value` with a 64 MiB document, 1,048,576 nodes,
maximum value depth 256 counting the root as zero, and 1 MiB per number.
An initial UTF-8 BOM is accepted.

`visit(data, bytes, visitor)` validates the whole document before emitting
events in a second pass. Keep the input immutable and the callback context
valid until it returns. A nonzero callback result stops delivery with
`JSON_ERROR_CANCELLED`. Any effects of earlier callbacks remain the caller's
responsibility. Raw token offsets and lengths refer to the original bytes.
Strings include quotes and escapes. Integer and floating-point kinds
describe syntax only, so consumers must check the desired numeric range.
Duplicate keys arrive in input order. This API builds no object tree.

- `json_ok.tn` checks event order, raw byte ranges, nested and empty
  containers, duplicate keys, literal types, exponents, wide integers,
  escaped NUL, surrogate pairs and bounded reads.
- `json_bad.tn` checks invalid syntax, malformed UTF-8 and escapes,
  truncated input, size and nesting limits, cancellation, and zero
  callbacks when a document has an invalid suffix.
