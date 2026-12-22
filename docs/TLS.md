# TLS client contract

The hosted [T6 fetch provider](TEZX_T6_NETWORKING.md#what-callers-can-use)
separates the numeric peer selected by the resolver from the original host
used for certificate verification. It preserves the configured TLS policy.
Use the [loopback tests](../TEZZ/tests/network_t6/README.md) to check
certificate rejection, address fallback and deadline handling.

`tls.connect(host, port)` verifies the certificate chain and the requested DNS
name or IP address. The secure default permits TLS 1.2 and newer. Windows uses
Schannel and the Windows trust store; Linux uses OpenSSL and its default trust
locations, including `SSL_CERT_FILE` and `SSL_CERT_DIR` when configured.

`tls.connect_with_policy(host, port, min_version, handshake_timeout_ms, pin_hex)`
uses an independent policy for one connection. It does not change or inherit the
global policy. A minimum version of `0` selects the secure default; `12` permits
TLS 1.2 and newer, and `13` requires TLS 1.3 or newer. Negative timeouts and other
minimum-version values are errors. A zero timeout selects the backend default.
The handshake timeout does not bound DNS resolution or the initial TCP connect.

An optional pin is the 64-character hexadecimal SHA-256 digest of the leaf
certificate's DER encoding. Pinning adds a check to chain and hostname
verification. An empty pin disables the additional check. Invalid policy updates
return `-1` and preserve the previous policy.

The `policy_*` functions update or inspect the runtime policy used by
`tls.connect`. A connection failure returns a null `*Tls`; `tls.last_error()`
reports a backend error. Native Windows and Linux applications import the same
runtime implementations through their deployed companion library. A required
missing library is a build error.

## One self-signed endpoint on Windows

For a dedicated client process, set `TEZZ_TLS_SELF_SIGNED_SHA256` to the
64 hexadecimal digits of a known self-signed server certificate's SHA-256
digest over its DER bytes. Obtain the digest from the service owner through
a trusted channel. Start the client with the variable set and leave it
unchanged for the process lifetime. Remove it from the environment to
restore ordinary Windows trust for subsequent processes.

This setting restricts Schannel connections in the process to that exact
certificate. It cannot authorize a certificate issued by that endpoint.
The runtime checks the signature, validity period, server authentication
usage and requested host. A malformed digest or a different certificate
fails the connection. A per-request or global pin adds a separate check.
The runtime uses an in-memory certificate store and leaves installed
Windows roots unchanged.

This applies to the Schannel client path used by `tls`, HTTP/1.1 and
ordinary secure WebSockets. Versioned HTTP and WebSocket clients use their
own provider options. Linux continues to use OpenSSL trust settings.

## Verification

With OpenSSL available for generating local fixtures, run the following
against an extracted Windows SDK.

```powershell
python TEZZ/tests/regression/net/check_tls.py --compiler "$sdk/bin/tezzc.exe" --sdk $sdk --backend all
```

On Linux use `$sdk/bin/tezzc`. The suite checks default rejection, trusted
success, DNS and IP mismatches, additional pins, minimum versions, policy
isolation, cancellation, timeouts and asynchronous HTTPS. Windows adds
wrong and malformed private digests. See the [peer matrix](NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging)
for platforms and provider limits.
