# Portable HTTP/1.1 GET response tests

Each standalone TezzNative case should exit with 42 and empty output. Run the T6
matrix from the parent test directory. These fixtures require no sockets or
credentials.

| Case | Coverage |
|---|---|
| fixed | Binary data, zero or short output buffers, byte counts, empty bodies |
| fragmented | Interim headers, splits inside fields and chunk framing, extensions, trailers, leftover input, redirect pause and close-delimited body |
| resume | Strong and weak validators, offsets above 4 GiB, changed, incomplete or ignored ranges, 416 metadata |
| malformed | Bad syntax, conflicting lengths, unsupported encodings, truncation, header and integer bounds, sticky errors |

## Reader contract

Use a fresh `HttpReply{}` per request and import `core.response`. Supply disjoint
buffers to `response_feed`, advance the input by `consumed` and drain exactly
`produced` bytes on successful calls. Keep all output private until the response
and any required integrity checks succeed.

* `HTTP_HEADERS` pauses after the final blank line, before any payload. Reject
  disallowed status codes here. Treat `location` as untrusted. A redirect
  requires fresh URL parsing and authorization by the transport owner.
* `HTTP_MORE` needs more input. `HTTP_OUTPUT` needs a fresh output window and
  the unconsumed input. A zero-byte feed never means EOF.
* `HTTP_DONE` completes one response. Any unused input is outside this
  response. Single-request callers can reject trailing bytes. After a
  header-only response, call again with zero input to observe completion.
* `response_eof` accepts a clean end of a close-delimited response or a completed
  message. A timeout, cancellation or transport error must abort the operation.
  Negative events invalidate the decoder and all staged bytes.

This bounded profile follows [HTTP/1.1 framing](https://www.rfc-editor.org/rfc/rfc9112.html#section-6.3)
and [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-14.4).
It caps each line at 2,048 bytes, aggregate status, field and trailer bytes at
16 KiB including CRLF, ETag at 128 bytes and Location at 1,024 bytes. It
supports fixed length, chunked or close-delimited bodies with identity content
coding. It rejects duplicate framing fields, upgrades, multipart ranges and
unknown range totals. The decoder holds one line plus fixed metadata and
never allocates a body. The transport owner enforces overall time, wire and
output budgets.

`length` is the Content-Length header or -1 when absent. `received` counts
decoded body bytes. A 206 reply must describe an inclusive byte interval and
deliver exactly its size. `response_resume` additionally requires the requested
offset, the end of the same known representation and an exact strong ETag.
A 200, 416, changed validator or malformed response cannot authorize an append.
