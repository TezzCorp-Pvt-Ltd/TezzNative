# JSON in TezzNative

Import `"json"`. Projects with a `tezz.mod` declare `dep.json = 0.1.0`.

```tezz
import "json"

fn main() -> int:
  error:JsonError
  root:*JsonVal
  unsafe:
    root = json.json_parse_ex("{\"teams\":[{\"name\":\"Tezz\"}]}", &error)
  if root == 0:
    say "JSON error ", error.code, " at byte ", error.offset
    ret 1
  defer json.json_free(root)
  name:*JsonVal = json.json_pointer(root, "/teams/0/name")
  if json.json_kind(name) != JSON_STRING: ret 1
  say json.json_str(name)
  ret 0
```

## Text and numeric rules

- `json_parse_ex` returns an owned root for every document, including JSON `null`. A null pointer indicates failure. `json_accept` tests whether an entire document parses. Use `json_parse_bytes(text, size, max_depth, reject_duplicates, error)` for length-delimited input and a custom depth limit. Length-delimited APIs require a readable buffer of the stated size. The error pointer may be null.
- Text input validates UTF-8 and Unicode escapes, including surrogate pairs. Length-delimited strings and keys preserve embedded NULs. Leading UTF-8 BOMs are accepted. Duplicate object members use the last value and keep the first insertion position. Set `reject_duplicates` to reject them instead.
- Integer tokens use signed 64-bit storage where possible, then unsigned 64-bit storage for positive values through `18446744073709551615`. Larger integer tokens and decimal or exponent tokens use finite binary64. Finite subnormal values and signed floating-point zero are supported. Overflow, NaN, and infinity cannot be represented as JSON numbers.
- `json_stringify` emits compact UTF-8, and `json_dump(value, spaces)` emits indented JSON for values of 0–16. Both return owned TezzNative strings that callers release with `free`. Serialization keeps the floating-point kind of whole values by emitting a decimal point or exponent.
- The parser accepts up to 64 MiB of input and 1,048,576 value tokens. The default maximum depth is 256, with the root at zero. Output is limited to 64 MiB.

`JsonError.offset` is a zero-based byte offset on text failure. `JsonError.code` is zero on success, or one of `JSON_ERROR_SYNTAX`, `JSON_ERROR_UTF8`, `JSON_ERROR_NUMBER`, `JSON_ERROR_LIMIT`, `JSON_ERROR_MEMORY`, and `JSON_ERROR_DUPLICATE`. The legacy `json_parse`, `json_ok`, and `json_error_pos` share last-error state. Use the per-call APIs when parsing concurrently.

## Values and ownership

- Use `json_kind` to distinguish null, boolean, signed integer, unsigned integer, float, string, array, and object. Test a lookup result against zero first to distinguish a missing entry from a JSON null value.
- Use `json_len` and `json_at` to iterate arrays or object values in insertion order. `json_key_at` returns the matching object key. Use `json_string_bytes`, `json_key_bytes`, `json_get_bytes`, and `json_str_bytes_val` when data can include NULs.
- Constructors and `json_clone` return owned values. Queries return borrowed pointers tied to the tree. Appending entries keeps existing child pointers valid. Replacing or freeing a value invalidates pointers into that value.
- Array push, insert, and set and object set transfer ownership on success. The caller retains ownership on failure. A value has at most one parent and a document cannot contain a cycle. Array and object take remove a value and give ownership back to the caller. Release owned roots with `json_free`.
- `json_equal` compares object contents regardless of member order and compares numeric values across signed, unsigned, and floating-point representations.

## Pointer and patch operations

- `json_pointer` resolves a JSON Pointer and returns a borrowed value. `json_pointer_bytes` accepts an explicit byte count. Use the empty pointer for the whole root, `~0` for a tilde, and `~1` for a slash in a key.
- `json_patch` applies `add`, `remove`, `replace`, `move`, `copy`, and `test` to a copy of the document. Inputs stay valid on success and failure. A failed patch returns a null pointer with `JSON_ERROR_PATCH` and the operation index in `JsonError.offset`. Removing the document root yields JSON null.
- `json_merge_patch` recursively merges objects and removes members whose patch value is null. Scalars and arrays replace the target. `json_diff` returns an owned JSON Patch document that transforms the source into an equivalent target.

The text and patch formats follow [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), [RFC 6901](https://www.rfc-editor.org/rfc/rfc6901), [RFC 6902](https://www.rfc-editor.org/rfc/rfc6902), and [RFC 7396](https://www.rfc-editor.org/rfc/rfc7396).

## Streaming and events

- `json_parse_stream(reader, context, max_depth, reject_duplicates, error)` reads a single document from a callback and returns an owned tree. The callback `fn(*char,*char,int)->int` receives the context, destination buffer, and capacity. Return a positive byte count, zero at end of input, or a negative result for `JSON_ERROR_IO`.
- `json_sax_bytes` and `json_sax_stream` emit begin and end events for arrays and objects, plus key and scalar events, through `fn(*char,int,*JsonVal)->int`. Begin and end events carry a null pointer. Key and value pointers are borrowed only during the callback. Return a nonzero value to stop with `JSON_ERROR_CANCELLED`. Events already delivered remain visible if parsing fails later. Duplicate keys each produce an event.
- `json_write(value, spaces, writer, context)` writes compact or indented text in chunks and returns the bytes delivered or `-1` on error. The writer receives a context, borrowed input bytes, and byte count. It can accept a partial positive count, or return a nonpositive value to fail. A failed output can contain a partial document.
- The streaming reader and writer each buffer at most 4 KiB at a time. Event parsing holds the active nesting and current scalar without materializing the document tree. The normal input, output, depth, and value limits apply. Individual numeric tokens are capped at 1 MiB.

## Binary codecs

The `to_*` functions return an owned `JsonBytes` buffer. A null `data`
pointer means encoding failed. Free a successful result with `free(bytes.data)`.
The `from_*` functions take a readable byte span and optional `*JsonError`.
They require one complete document and return an owned tree. Invalid wire
format or a wire type outside the JSON model reports `JSON_ERROR_BINARY`.
The input and output byte, depth, and node limits match the text API.

`JSON_BINARY` represents a byte string created by `json_binary_val`. Its byte
span from `json_binary_data` is borrowed. The subtype is `-1` for ordinary
binary data and 0–255 for a MessagePack extension tag or BSON binary subtype.
Text serialization rejects binary values.

| API suffix | Interchange behavior |
| --- | --- |
| `cbor` | Accepts definite and indefinite containers and byte or text strings. Rejects semantic tags, non-string map keys, and binary values with a subtype. [CBOR](https://www.rfc-editor.org/rfc/rfc8949.html) |
| `msgpack` | Supports ordinary binary data and extensions. Extension tags are preserved as octets. Object keys must be strings. [MessagePack](https://github.com/msgpack/msgpack/blob/master/spec.md) |
| `bson` | Requires an object at the root. Supports BSON representations of JSON values and binary subtypes, including the old subtype 2 wire layout. An unspecified subtype encodes as 0. BSON keys cannot contain NUL and integers must fit signed 64-bit storage. [BSON](https://bsonspec.org/spec.html) |
| `ubjson` | Accepts delimited and counted containers, including homogeneous optimized forms. Unsigned integers outside signed 64-bit range use the high-precision numeric marker. Ordinary byte strings encode as optimized arrays of unsigned bytes and decode as arrays. [UBJSON](https://ubjson.org/type-reference/) |
| `bjdata` | Supports little-endian signed and unsigned integers, half floats, binary byte arrays, and typed multidimensional arrays. A multidimensional value uses the JData keys `_ArrayType_`, `_ArraySize_`, and `_ArrayData_`. Its shape and element ranges are checked before encoding. [BJData](https://neurojson.org/bjdata/draft2) |

The codecs use finite binary64 values in the document model. Formats with
native values outside that model can report a number or wire-format error.
