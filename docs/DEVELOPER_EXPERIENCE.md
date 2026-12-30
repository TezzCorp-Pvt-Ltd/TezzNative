# TezzNative Developer Experience

Milestone 4 makes the first-user path measurable. A new user should be able to
check, run, format, lint, build, inspect diagnostics, and open examples without
private knowledge of the repository.

## Local web development

Open a web project directory in your terminal and run one of these commands.

```sh
tezz serve
tezz server --port 3000
tezzc serve --root dist --port 8080 --spa
```

Open the URL printed by the command. The default address is
`http://127.0.0.1:8000/`. Use `--port 0` to select a free port,
`--host ::1` for IPv6 loopback, or `--host 0.0.0.0` to allow other
devices on your network to connect. Stop the server with Ctrl+C.

The compiler executable can serve static files on its own. It serves
`index.html` for directories and supports `--spa` for extensionless browser
routes. Use `--root DIR` to select a directory such as `public`, `dist`, or
`build`.

The printed browse link ends in `/?list` and opens a directory listing
even when the directory has an index page. Use `tezzc serve --list` to open
the listing at the main address. Directories without an index page show the
listing automatically. Files such as PDF, DOCX, ZIP, and CSV have direct links.
The terminal prints the request method, path, HTTP version, status, and
response size as requests arrive.

Static files support one byte range per `GET` over HTTP/1.1, HTTP/2, and HTTP/3.
For example, `Range: bytes=0-1023` returns `206 Partial Content` with the
selected bytes. An unsatisfiable range returns `416` with the total file size.
Open-ended ranges and suffix ranges also work. Multi-range requests receive
the full file. `HEAD` reports the full file length and sends an empty body.

Files use `Cache-Control: private, no-cache` with `ETag` and `Last-Modified`.
Send `If-None-Match` or `If-Modified-Since` to revalidate a cached response.
An unchanged file returns `304 Not Modified`. File metadata provides weak
validators, so a request with `If-Range` receives the full representation
when its other preconditions permit a response. Directory listings retain
`Cache-Control: no-store`. [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-13)

In a TezzNative project, the command runs `server.tn` or `src/server.tn`
if present. Use `--script FILE` to select the script explicitly and `--`
to pass its arguments. The script receives the requested bind configuration
through `TEZZ_HOST`, `TEZZ_PORT`, and `PORT`. Use `--static` to serve files
when the project also has a server script.

The server script opens its own listener, chooses routes, and writes its own
request logs. For HTTP/1.1, a script can use `net.http_server_listen` with
`TEZZ_HOST` and `TEZZ_PORT`, then dispatch requests and log the status it sends.
The static server's request logging applies when `--static` selects file serving.

To serve static files over HTTPS with HTTP/2 and HTTP/3 on the same port,
put the PEM certificate chain and unencrypted private key outside the web
root and run:

```sh
tezz serve --root dist --port 8443 --http2 --http3 --cert localhost.pem --key localhost-key.pem
```

Open the printed HTTPS address using a client that trusts the certificate.
Use just one protocol flag for a dedicated listener. HTTP/2 over TLS
advertises HTTP/3 when both are enabled. Use `--h2c` for an HTTP/2 client
configured for cleartext prior knowledge. For a TezzNative app, select its
protocols with the `net.http_listener_open` API in the server script.

The modern protocols use the SDK's C listener provider. Enable it in a
source build with `-DTN_BUILD_HTTP_SERVER=ON` and the OpenSSL 3.5 or later,
nghttp2, and nghttp3 development libraries.

### Stream HTTP/1.1 request and response bodies

Import `"net.http1"` to stream binary bodies on a connected TCP socket. Use
`net.tcp_connect_timeout` for a client or `net.accept_timeout` for a server.
`net.http1.stream_open` takes ownership on success and
`net.http1.stream_close` releases the connection. Each stream serves one
request and response.

| Operation | Contract |
| --- | --- |
| `stream_read_head(stream, text, capacity, max_body_bytes, timeout_ms)` | Reads a complete, NUL-terminated message head into a caller buffer. The byte count excludes the terminator. Use up to 65,537 bytes of storage and set the maximum body size separately. Call again after an informational response to read the final head. |
| `stream_read(stream, buffer, capacity, timeout_ms)` | Reads up to 64 KiB into the supplied buffer. The return value is the number of bytes read, zero at the end of the body, or a negative error. |
| `stream_write_head(stream, text, timeout_ms)` | Sends an HTTP/1.1 head ending in `\r\n\r\n`. Include `Host` in requests. Use `Content-Length` for a known length or `Transfer-Encoding: chunked` for an unknown length. |
| `stream_write(stream, buffer, length, timeout_ms)` | Sends a chunk of up to 64 KiB. It waits for socket capacity and returns the number of bytes sent or a negative error. |
| `stream_finish(stream, timeout_ms)` | Ends the write side of the exchange. It checks the fixed length, writes the terminating chunk, or half-closes a close-delimited response. |

A server can read the request head, select a route, write its response head,
then read and write body chunks in turn. The runtime keeps one 4 KiB receive
buffer per connection. It handles fixed-length, chunked, and close-delimited
body framing. Incoming trailers are validated and consumed. Applications
receive the body bytes directly, including embedded NUL bytes.
[HTTP/1.1 message framing](https://www.rfc-editor.org/rfc/rfc9112.html#section-6.3)

For HTTPS clients, use `stream_connect_tls(host, port, min_version,
timeout_ms, pin_sha256_hex)`. The platform TLS backend verifies the server
name and certificate. An empty pin uses the normal trust policy. For HTTPS
servers, open a context with `net.tls_server_open`, then call
`stream_accept_tls(socket, context, timeout_ms)` on each accepted socket.
The `_async` handshake variants return `Task<*Http1Stream>`. A failed server
handshake leaves the accepted socket with the caller. TLS responses written
by the API use fixed-length or chunked framing.

The I/O operations have `_async` forms. Keep the stream and buffers alive
until the operation is awaited. The read and write forms return
`Task<int>`. Await `stream_finish_async` for a raw integer result. One
operation at a time may use a stream. Timeouts are per call, and `-1` waits
without a deadline. A failed transfer requires closing the stream. An
incomplete fixed-length write can be completed and finished again.

Status codes include `-1` for invalid use or transport failure, `-2` for
timeout, `-3` for malformed framing, `-4` for premature end or an unfinished
fixed-length write, `-5` for a limit, `-8` for a busy stream, and `-125` for
cancellation.

### Stream HTTP/2 and HTTP/3 bodies

Import `"net.http_stream"`. Open a streaming listener with
`net.http_stream.open` and call `net.http_listener_accept` when ready to
handle a request. Accept returns when the request head arrives.
`net.http_stream.read` and `read_async` copy up to 16 KiB of binary data
into the supplied buffer and return zero at the end of the request.
The receive queue holds up to 64 KiB per accepted request. The listener's
`max_request_bytes` option separately limits the total body. Read the
body through the stream API. `HttpIncoming.body` and `trailers` carry the
buffered listener's materialized data.

Call `net.http_stream.respond` with the status, response headers, and the
body length. Pass `-1` when the length is unknown.
Write binary chunks of up to 16 KiB using `write` or `write_async`, then call
`finish` and release the request. You can also stream a response on a
request accepted through the buffered listener.

The provider retains one queued chunk per response. A write waits for capacity
when the previous chunk is still pending. A zero timeout attempts the write
immediately and returns `-11` when the queue is full. A read with a zero
timeout also returns `-11` when no bytes are ready. Timeout or cancellation
resets the affected stream. Call `abort` to reset a response explicitly.
The listener continues to serve other requests. Keep the accepted request
and buffers live until any outstanding operation has been awaited.

### Stream HTTP/2 and HTTP/3 client bodies

Import `"net.http_client_stream"` and call `open` with an `HttpRequest`
and the address of an `*HttpClientStream`. Select version 2 or 3 and
leave `body` and `body_length` zero. The upload length is `-2` for a
request without a body, `-1` for an unknown length, or the exact byte
count. The bundled client supplies HTTP framing and verifies TLS using
the request's CA and public key pin options. Set the upload length
through `open` and leave `Content-Length` and `Transfer-Encoding` out
of the supplied headers.

`write` queues up to 16 KiB and returns the number of bytes accepted.
Advance the input offset by that count and call `finish_upload` after
the last write. `read_head` returns the final status, version, and
headers in an `HttpResponse` with a zero body length and null body
pointer. Release those headers with `net.http_response_free`. Drain
the response with `read` into a reusable buffer until it returns zero.
The runtime stages one 16 KiB chunk in each direction and applies the
request's `max_body_bytes` to the total response payload.
The HTTP provider can retain additional protocol data while a transfer is paused.

`write_async`, `read_head_async`, and `read_async` suspend on network
readiness. Keep the stream and any in-flight buffers alive until the
task has been awaited. A per-operation timeout of zero tries immediately,
and `-1` uses the remaining request deadline. A shorter operation timeout
returns `-2` and allows a retry within that deadline. A read or write
returns `-9` when the peer's progress depends on servicing the opposite
direction. Other errors include `-5` for the response byte limit, `-8`
for a concurrent operation on the same handle, `-10` for writing to a
completed transfer, and `-125` for cancellation. Call `close` to release
the stream when all operations have returned.

### WebSockets over HTTP/2 and HTTP/3

Open an application listener with `net.http_stream.open_websocket` to
advertise extended CONNECT. Identify an accepted WebSocket request with
`net.http_stream.is_websocket` and call `accept_websocket` after routing it.
`WebSocketOptions` specifies the required Origin and selected subprotocol.
On success the WebSocket takes ownership of the request. Use the existing
`net.ws_send`, `net.ws_receive`, and `net.ws_disconnect` APIs.

To connect to a peer, import `"net.websocket_client"` and populate
`WebSocketClientOptions` with the TLS `host`, `port`, HTTP `authority`,
request `path`, protocol `version` (2 or 3), and `timeout_ms`.
`origin` and `subprotocol` are optional. If you request a subprotocol,
the server must select it. System trust roots are used by default.
Set `ca_file` for a private CA or a test certificate. The connection
verifies the TLS server name and honors the runtime TLS handshake and
certificate pin settings.

Call `net.websocket_client.connect` or await `connect_async`. On
success use the resulting handle with the usual WebSocket send, receive,
close, and disconnect functions. Serialize operations on a single handle,
and await any live task before disconnecting. The HTTP version is selected
by ALPN, and the client waits for the peer to enable extended CONNECT.
Connection errors include `-2` for timeout, `-6` when the provider is
unavailable, `-12` for transport failure, `-13` for a refused or invalid
handshake, `-14` for TLS verification or setup failure, and `-125` for
cancellation.

[HTTP/2 extended CONNECT](https://www.rfc-editor.org/rfc/rfc8441.html)
[HTTP/3 extended CONNECT](https://www.rfc-editor.org/rfc/rfc9220.html)

## Task cancellation and shutdown

`task.shutdown()` drains queued and running work before joining the worker
pool. It stops accepting submissions from outside the pool as soon as the
drain starts. Tasks already running in the pool can still start and await
child work during a graceful drain.

`task.shutdown_cancel()` closes submissions for the entire pool, cancels
queued work before its body starts, and signals running tasks. On Windows and
Linux, suspended network operations and timers wake on cancellation. Running
tasks can check `task.cancelled()` and return through their regular `defer` scopes. Cancellation
is cooperative. Running blocking operations finish before their handles become
ready, and CPU-bound tasks must check the cancellation flag. A concurrent call to
`task.shutdown_cancel()` can turn a graceful drain into a cancelling drain.

Both calls wait for workers and runtime-owned task contexts to finish. Call
them from outside a worker. An existing raw task handle can still be joined
after shutdown and returns `-125` for cancellation. A cancelled `Task<T>`
joins as `Err(-125)`. Keep any arguments borrowed by tasks live until their
task has completed. Shutdown is terminal for the process.

### Blocking file and process operations

Asynchronous file requests from `io.aio_read_req` and `io.aio_write_req` use
a dedicated blocking worker pool. `proc_run`, `proc_out`, and `os_system` use
the same pool when called from a task. The calling task waits for the result
while other coroutines can keep running. The pool starts on its first
submission and defaults to two threads. Set `TN_BLOCKING_THREADS` to a number
from 1 through 32 to configure it. `TN_ASYNC_THREADS` controls coroutine
workers separately.

Cancellation skips queued file operations. A running operation finishes before
cancellation is reported. Keep an asynchronous file request's
buffer alive until `io.aio_wait` or `io.aio_free` returns. Cancelling a task that
is waiting on a process leaves the process running until it exits.

### Offloading synchronous calls

`offload(call(...))` schedules a synchronous function on the blocking pool and
returns `Task<T>` for its return type `T`. The function can be a TezzNative
function, a method, a function pointer, or an `extern fn` supported by the
selected backend. The caller evaluates the arguments in order and copies
by-value arguments into task storage. `await` consumes the task and returns
`Result<T,int>`. For a `void` function it returns `Result<bool,int>`.

```tezznative
extern fn io_fd_read(fd:int, buffer:*char, length:int) -> int

fn read_byte(fd:int) -> Result<char,int>:
  let buffer:[char;1]
  unsafe:
    let pending = offload(io_fd_read(fd, &buffer[0], 1))
    let count = (await pending)?
    if count != 1: ret Err<char,int>(count)
    ret Ok<char,int>(buffer[0])
```

Use `unsafe` for pointer-bearing arguments or results, including strings.
Keep referenced storage alive until the task finishes and synchronize shared
mutable state. Keep `@scoped` values and references on the caller's side of
the offload boundary.

Use the task handle to check status, wait with a timeout, or request
cancellation. A cancelled queued call is skipped, and a running call can
check `task.cancelled()`. The task reports `Err(-125)` after cancellation and
`Err(-1)` if submission fails. Running foreign code completes according to
its own API before the task can report completion. When a blocking worker
awaits a queued call, it can run that call itself, even in a one-thread pool.

## Checked class construction

Add `@checked_init` above a class to require each declared field exactly once
in its literals. For a derived class, supply the embedded `base` value too.
An associated `new` function can build the complete literal inside the
declaring module and initialize private fields there.

```tezznative
@checked_init
class WindowSize:
  pub width:int
  pub height:int

  fn new(width:int, height:int) -> WindowSize:
    ret WindowSize{width:width, height:height}
```

The compiler also requires an initializer for local variables, globals, and
fields that contain a checked class by value, including inside arrays and
generic specializations. A derived class inherits the need to initialize its
checked base. Annotate the derived class to require its own fields as well.

Functions that return a checked or virtual class by value must return an
initialized value on every path. The same rule applies to aggregates
containing one of these values. The annotation adds compile-time checks and
uses the existing class layout and virtual dispatch.

## Scoped class ownership

Use `@scoped` on a class with no base class and declare a synchronous
`fn drop(self:*Class) -> void`. Each local owns the value from its initializer.
The compiler calls `drop` once when that local's scope exits. Cleanup runs in
reverse order of registration with `defer`, including on `ret`, `break`,
`continue`, and error propagation with `?`. A running async task also drops
its locals when it exits cooperatively after cancellation.

```tezznative
import "io"

@scoped
class PipeWriter:
  priv pipe:PipePair

  fn new(pipe:PipePair) -> PipeWriter:
    ret PipeWriter{pipe:pipe}

  fn drop(self:*PipeWriter) -> void:
    unsafe:
      io.pipe_close_write(&self.pipe)
```

Initialize a scoped local with a complete class literal or call a synchronous
factory that returns a fresh value. Treat `PipeWriter.new` as taking ownership
of the write end and use `io.pipe_close_read` for the read end. The compiler
enforces ownership of the `PipeWriter` local. Native handle aliases still
follow the underlying API's ownership rules.

### Moving a scoped owner

Use `move(owner)` to initialize a new local or return a scoped value from a
synchronous TezzNative function. The destination takes responsibility for
cleanup and the original binding becomes unusable. A source that moves on a
conditional path stays responsible for cleanup on paths where it keeps ownership.

```tezznative
fn open_writer(pipe:PipePair) -> PipeWriter:
  let writer = PipeWriter.new(pipe)
  ret move(writer)
```

The compiler rejects a use after any reachable move. A loop can move a fresh
per-iteration local, or move an outer owner on a path that exits the loop.
A `defer` that borrows the owner keeps the borrow active until its scope
exits. A scalar evaluated from the owner at registration can be stored by
`defer` independently.

### Owning function parameters

A by-value scoped parameter takes ownership in a synchronous TezzNative
call. Pass `move(owner)` or a freshly constructed value. The callee drops
each parameter it still owns when it returns, after its local cleanup.

```tezznative
fn finish_writer(writer:PipeWriter) -> void:
  ret

fn close_pipe_writer(pipe:PipePair) -> void:
  let writer = PipeWriter.new(pipe)
  finish_writer(move(writer))
```

Arguments are evaluated left to right. If a later argument returns early with
`?`, the caller drops the owners already prepared for the call in reverse
order. A `defer` captures ownership when it is registered and passes it to
the deferred function at scope exit.

Use `*Class` to borrow for a synchronous call. A borrow supplied as an earlier
argument stays live through the call, so a later argument cannot move that
owner. Apply ordinary pointer safety rules when taking an address or casting
a pointer. Scoped call signatures stay within TezzNative, and `cheader`
omits them from generated C headers.

### Owning structs and fixed arrays

A struct, class, or fixed array owns its scoped members. Its literal
initializes every owning field or element once with a fresh value or
`move(owner)`. Use `move` on a named aggregate to transfer it as a unit.
Field and index access let you borrow members while the aggregate is live.

```tezznative
struct Output:
  writers:[PipeWriter;2]

fn close_output(first:PipePair, second:PipePair) -> void:
  let output = Output{writers:[PipeWriter.new(first), PipeWriter.new(second)]}
```

At cleanup, arrays drop elements from the highest index to the lowest.
Structs and classes drop their fields in reverse declaration order. An
`@scoped` class runs its `drop` method before dropping its fields. If a literal
returns early with `?`, its completed members are dropped in reverse
initialization order.

### Owning derived classes

A derived class owns its base subobject whenever the base owns scoped values.
A derived class can also declare its own `@scoped` destructor or own resources
through its other fields. Initialize the embedded `base` exactly once. Move
the complete derived value to transfer ownership.

A pointer to an owning derived class can be passed to a synchronous parameter
that borrows an owning base. The compiler checks access to every base along
the inheritance chain. Virtual calls through that borrow dispatch to the
most-derived override, including in generic classes.

Cleanup calls the derived class's own `drop` when the class is marked
`@scoped`, then drops its owning fields in reverse declaration order. The
base is the first field, so its own destructor and fields run last. An
unannotated derived class automatically cleans up its owning fields and base.
When `?` exits a partially constructed literal, only its completed fields and
base are cleaned up.

Base subobjects of an owner stay in place. Access ordinary base members
directly. Use `unsafe` for an ordinary base's pointer receiver or to take its
raw address. Raw pointers use the caller's lifetime guarantees.

### Owning Result payloads

Either variant of `Result<T, E>` can hold a scoped class, an owning aggregate,
or another owning result. The active payload is dropped when the result goes
out of scope. Construct the variant with a fresh payload or `move(owner)`.

```tezznative
fn ready(writer:PipeWriter) -> Result<PipeWriter,int>:
  ret Ok<PipeWriter,int>(move(writer))

fn close_when_ready(input:Result<PipeWriter,int>) -> Result<int,int>:
  let writer = move(input)?
  ret Ok<int,int>(0)
```

`result_is_ok` and `result_is_err` inspect a named result without consuming
it. Inspecting a fresh owning result with either predicate drops its payload
after reading the tag. An owning payload is extracted with
`result_value(move(input))` or `result_error(move(input))`. You can pass a
fresh result directly to either accessor. Accessing the inactive variant
of an owning result traps.

Postfix `?` consumes a fresh owning result or an explicit move. It transfers
the success payload into the current expression or returns the error payload
to the caller. The error type must match the enclosing result type. Use
owning results in synchronous TezzNative interfaces. Scoped references
cannot be stored as payloads.

### Captured closure lifetimes

`bind(callback, environment)` makes a callable value with an explicit capture
environment. Use a named, safe, synchronous TezzNative function as the
callback. The environment is its first parameter. Put multiple captures in
a struct or array.

```tezznative
fn add(offset:int, value:int) -> int:
  ret offset + value

fn make_adder(offset:int) -> Closure<int,fn(int,int)->int>:
  ret bind(add, offset)

fn main() -> int:
  let plus_five = make_adder(5)
  say(plus_five(37))
  ret 0
```

Copyable captures are snapshots. The callback receives them by value. A
closure with copyable, pointer-free captures can run in a task or through
`offload`. Use `unsafe` to capture raw data pointers and keep the pointed-to
storage live for the closure's uses.

An owning environment enters the closure as a fresh value or an explicit
move. Its callback takes a borrowed pointer to the environment, so it can
use the same resource on multiple calls. Move the closure to transfer the
environment. Cleanup drops the environment once. A deferred call keeps its
owning environment live through invocation. A temporary owning closure
is cleaned up after its call, including an early exit while evaluating
arguments. Owning closures use synchronous TezzNative interfaces.

## Associated types in traits

Declare associated types with `type` before the required methods. A method
signature can use the name directly or as `Self.Item`. In a generic
function or type, use `T.Item` when exactly one of `T`'s trait bounds declares
`Item`.

```tezznative
trait Readable:
  type Item
  fn read(self:*Self) -> Item

struct Meter:
  pub value:int

  fn read(self:*Meter) -> int:
    ret self.value

fn read_one<T:Readable>(source:T) -> T.Item:
  ret source.read()
```

The compiler infers `Meter`'s `Item` as `int` from its method signature.
Every declared associated type must occur in a required signature, and all
matching methods must agree on its concrete type. Associated types also
work inside arrays, generic structs, and `Result<T, E>`.

Use `type Item: Integer + Copy` when a consumer needs a copyable integer.
Structural traits are valid bounds too. The compiler checks inferred values
and explicit `TraitRef` arguments, including imported source templates.
For a list with an integer key and identifiable row, see the
[row source example](../TEZZ/tests/regression/generics/associated_bounds.tn).
An associated type with no bounds retains its previous behavior.

The compiler resolves projections when it specializes a generic. For a call
whose only mention of `T` in the parameter types is through `T.Item`, pass
the concrete type argument explicitly. Method calls use the concrete type's
existing dispatch rules.

## Runtime trait dispatch

`TraitRef<Trait, ...>` borrows a concrete receiver and carries its method
pointers. The type lists the trait's associated types in declaration order.
Call the trait methods through the reference. A single synchronous function
can accept references to different concrete types that implement the same
trait with the same associated types.

```tezznative
trait Reading:
  type Item
  fn read(self:*Self) -> Item

typedef TraitRef<Reading,int> ReadingRef

@scoped
class Gauge:
  value:int

  fn read(self:*Gauge) -> int:
    ret self.value

  fn drop(self:*Gauge) -> void:
    pass

fn read_any(source:ReadingRef) -> int:
  ret source.read()

fn main() -> int:
  let gauge = Gauge{value:42}
  let source = trait_ref<ReadingRef>(gauge)
  say(read_any(source))
  ret 0
```

Runtime trait methods take `*Self` as their first parameter. Use associated
types for parameters and results that vary by implementation. Inherited
methods and overrides are selected from the receiver's concrete type when
the reference is created.

Use a named struct or class value as the receiver. Borrowing a scoped
receiver is checked by the compiler. Borrowing through an ordinary pointer
receiver requires `unsafe` at construction because its lifetime follows
the raw pointer contract.

References are read-only local bindings or synchronous TezzNative
parameters. The compiler rejects returning them, storing them in aggregates,
and sending them to a task or blocking worker. A scoped receiver stays in
place while a local reference is live. A deferred call keeps its receiver
live until the call runs.

## Borrowed vector views

Call `vector.owned_vector_new<T>()` to create a scoped vector for copyable
elements. `slice(start, end)` returns a checked,
read-only `ReadSlice<T>` over the half-open range `[start, end)`. It shares
the vector's allocation. `get(index)` returns a copy of the element in
a `Result`. Use `subslice(start, end)` for a range relative to a slice.

For a program in the source checkout root, import the bundled module by path.

```tezznative
import "./TEZZ/lib/vector.tn"

fn total() -> Result<int,int>:
  let values = vector.owned_vector_new<int>()?
  let first = values.push(13)
  if first != 0: ret Err<int,int>(first)
  let second = values.push(29)
  if second != 0: ret Err<int,int>(second)
  let view = values.slice(0, 2)?
  let cursor = view.cursor()?
  let sum = 0
  for item in cursor:
    sum = sum + item?
  ret Ok<int,int>(sum)
```

A slice, subslice, or cursor keeps the backing allocation alive for its
own lifetime, even after the vector or parent view leaves scope. Move a
handle to transfer it. The last handle releases the allocation. Each
cursor has its own position and iterates over `Result<T,int>` values.

While any view or cursor is live, valid `push`, `set`, `pop`, `clear`,
and capacity-growing `reserve` requests return `VECTOR_BORROWED` (-3).
An empty slice also holds a borrow. Reserving capacity the vector already
has succeeds. Out-of-range reads and invalid ranges return
`VECTOR_OUT_OF_RANGE` (-2). Allocation failures return
`VECTOR_NO_MEMORY` (-1). Raw pointer elements retain their ordinary
lifetime rules.

With the manual `Vector<T>` and `Slice<T>` APIs, callers keep the vector
alive and track invalidation. Growth that reallocates and `vector_free`
invalidate its raw slices and element pointers. A pop invalidates the
pointer to the removed element and any slice that covers it.

## Hash maps

`HashMap<K,V>` is a scoped hash table for copyable keys and values. For a
program in the source checkout root, import `./TEZZ/lib/hashmap.tn`.
Use `hashmap.int_hashmap_new<V>()` for `int` keys or
`hashmap.u64_hashmap_new<V>()` for `u64` keys.

```tezznative
import "./TEZZ/lib/hashmap.tn"

fn lookup() -> Result<int,int>:
  let table = hashmap.int_hashmap_new<int>()?
  let inserted = table.put(7, 42)?
  if !inserted: ret Err<int,int>(HASHMAP_INVALID)
  ret table.get(7)
```

For a custom key, pass a `fn(K)->u64` hash function and a
`fn(K,K)->bool` equality function to `hashmap.hashmap_new<K,V>()`.
Equality must be an equivalence relation, and equal keys must have the
same hash. Keep both functions stable for stored keys. Hash collisions
are resolved by checking equality. Lookup, insertion, and removal are
expected to be constant time with well-distributed hashes.

`put` returns `Ok(true)` for a new key and `Ok(false)` when it updates
an equal key's value. Updates keep the original key. `get` and `remove`
return a value copy, or `HASHMAP_MISSING` when the key is absent.
`capacity()` reports the number of entries the table can hold at its
current load limit. Use `reserve(entries)` before bulk insertion.
Allocation or capacity failures return `HASHMAP_NO_MEMORY`. Invalid
arguments return `HASHMAP_INVALID`.

`entries()` returns an owned vector snapshot of the key/value pairs in
unspecified order. Keys and values are copied by value. Pointer fields
keep their ordinary lifetime rules, so keep any referents used for
hashing or equality live and stable.

### Text keys

`hashmap.text_hashmap_new<V>()` makes a `TextHashMap<V>` that owns copies
of its keys. It hashes and compares the bytes of null-terminated strings.
Empty strings are valid keys. Null pointers return `HASHMAP_INVALID`
from `put`, `get`, and `remove`, and `contains` returns false.

`entries()` on a text map returns a `TextHashEntries<V>` snapshot with
its own key copies. Use `length()`, `value_at(index)`, and
`key_copy(index)` to enumerate it. Each successful `key_copy` returns
an independently allocated string. The caller releases it with
`free`.

## Public DX Gate

Run the gate on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-dx.ps1
```

Run the gate on Linux or WSL:

```bash
bash TEZZ/tests/conformance/run-dx.sh ./TEZZC/tezzc-linux-x64
```

The gate covers:

- actionable diagnostics for unknown names and wrong arity.
- formatter idempotence for control flow.
- lint rule IDs for unused variables and shadowed variables.
- lint suppression behavior through a clean suppress fixture.
- checkable first examples under `examples/dx`.
- `tezzc run` for hello world.
- `tezzc buildexe --verify` plus execution for a native example.
- TezzNative LSP source type-checking.
- VS Code snippets constrained to supported syntax and stable examples.

Expected summary:

```text
DX_SUMMARY passed=49 failed=0
```

## Diagnostics Contract

For private TEZX projects, use the [T10 profile guide](../TEZZ/tests/developer_t10/editor/README.md)
to select the services version, operation providers, application role and rights.
The [SDK walkthrough](../TEZZ/tests/developer_t10/sdk/README.md) covers a clean
project, an intentional fault, symbols and disposable installation.

Compiler errors should include:

- file, line, and column.
- the primary error message.
- a source snippet and caret.
- expected/actual information when the compiler has it.
- one short `help:` line when an actionable hint is known.

Snapshot tests should match stable substrings instead of absolute local paths.

## Formatter Contract

`tezzc fmt` must be idempotent. Running it twice on the same file should produce
the same bytes. Formatter fixtures live under `TEZZ/tests/conformance/dx/fmt`.

When a declaration references an imported record, run
`tezzc fmt file.tn --with-imports` inside the trusted project. This resolves
imports when parsing the original and reformatted source. Only the named file
is formatted. Combine with `--check` for a read-only check.

The compiler accepts two or four spaces per block level, and it accepts
consistently used literal tabs. Lines in the same block align at the same
column, and a dedent matches an enclosing block. The VS Code extension
defaults to four spaces for TezzNative files. Editor settings and
indentation detection can override that default.

Use `tezzc fmt file.tn --indent-size 2` or `--indent-size 4` to convert the
indentation of code lines while preserving the rest of the source, including
comments and literals. Add `--check` to report a needed change without writing
the file. The `tezz fmt` command accepts the same flags. The default formatter
uses four spaces and preserves source declarations with classes, methods,
traits, generics, or async functions.

## Lint Contract

`tezzc lint` warnings should include rule IDs such as `lint[unused-var]` and
`lint[shadowed-var]`. Public examples and editor snippets should avoid relying
on unstable or experimental modules unless the example is explicitly marked as
beta or experimental.

## Examples

The curated first examples live under `examples/dx`:

| Example | Purpose | Gate |
| --- | --- | --- |
| `TEZZ/examples/hello.tn` | Basic run flow | check + run |
| `cli_flags.tn` | CLI-style flag handling | check |
| `file_read_write.tn` | Stable-candidate file wrapper flow | check |
| `http_request_parse.tn` | Deterministic HTTP response parsing | check |
| `http_server_route_once.tn` | Route matching before server execution | check |
| `c_extern_call.tn` | C ABI extern call shape | check |
| `native_build.tn` | Native executable build and run | check + build + run |
| `tezzdb_small.tn` | Beta embedded database starter | check |

## Editor Surface

The VS Code snippet file is part of the DX gate. Snippets should match syntax
that `tezzc check` accepts today, and aspirational snippets for experimental
modules should stay out of the default beginner path until they have public
examples and tests.

## UTF-8 text

Strings use NUL-terminated byte storage. `len`, `str.str_len`, and
`str.str_byte_len` report bytes. `str.str_byte_at` reports an unsigned byte or
`-1` for an invalid offset. `str.str_slice` takes byte offsets.

`str.str_utf8_len`, `str.str_utf8_codepoint_at`, and `str.str_utf8_byte_offset`
use Unicode scalar indices. Combining marks and emoji joiners occupy their own
indices. The end index maps to the byte length. These APIs return `-1` for
malformed input or an invalid index. `str.str_utf8_valid` reports validity.

`str.str_utf8_slice` takes a half-open scalar range. `str.str_utf8_from_codepoint`
encodes one nonzero Unicode scalar. Both allocate strings that the caller frees.
They return null for invalid inputs. U+0000 is the `str` terminator.

Use `str.str_utf8_cursor` to iterate without rescanning the input. Pass the
cursor address to `str.str_utf8_next` in an `unsafe` block. The result is a
scalar, `-1` at the end, or `-2` for malformed input. Keep the source string
alive and unmodified during iteration.
