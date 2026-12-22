# TezzNative Package Trust

Milestone 5 makes the package surface reproducible enough for early projects to
share source, rebuild dependency state, and audit what the SDK will install.

## Status

Package trust is completed for the current first-party SDK package set.

The gate covers:

- public `tezz` launcher scripts for Windows and POSIX.
- `tools/tezz.tn` command source.
- `tezz.mod`, `tezz.lock`, and `registry.tnx`.
- semantic versions in package metadata.
- deterministic lock and registry ordering.
- package checksums against local `lib/*.tn` sources.
- lock/registry URL and checksum parity.
- source-template component checksums and local component installation.
- generated package inventory documentation.

The current project lock and registry cover all 74 dependencies in `tezz.mod`.
The generator currently accepts up to 128 dependency entries per project; the
release gate checks entries beyond the previous 16-entry registry limit.

The [private TEZX profile](TEZX_T9_PACKAGES.md) adds separate checks for
static library digests, exported types and signed TEZ2 packages. A package
pin in the project lock grants no permission to install or run an app.

## Commands

| Command | Status | Contract |
| --- | --- | --- |
| `tezz init` | Gated | Creates a template, a manifest pinned to the selected SDK version, and an empty dependency lock. |
| `tezz add <name@version>` | Gated | Resolves a third-party package through the registry or an explicit URL, verifies its contents in the shared cache, and records the version and checksum in project metadata. |
| `tezz remove <name>` | Gated | Removes the project dependency pin and lock entry. Shared cached packages remain available to other projects. Legacy vendored projects retain their local removal behavior. |
| `tezz sync` | Gated | Restores the exact packages listed in the lockfile. Matching packages already cached can be reused offline. |
| `tezz update` | Gated | Keeps the SDK updater path explicit: `--check`, `--install`, `--reinstall`, and `--uninstall`. Package version updates should be expressed through `tezz add <name@version>` followed by `tezz lock`. |
| `tezz lock` | Gated | Verifies the recorded lock in SDK-pinned projects. Updates the lock from local sources in legacy vendored projects. |
| `tezz publish [out_path]` | Gated | Requires an existing `tezz.lock`, writes registry metadata from `tezz.mod` and local package sources, and reports `publish: registry metadata ready`. Run `tezz lock` first when dependencies change. Uploading the registry is a release-site operation, not an implicit network side effect. |
| `tezz test` | Gated | Keeps existing conformance, stdlib, tooling, runtime, and native lanes available from the tool. |
| `tezz build --release` | Gated | Builds with release defaults and checks the project lock. Native releases include the runtime libraries required by the selected target. |

## Installed SDKs

The CLI, compiler and language server resolve the standard library relative
to the installed SDK. `TEZZ_SDK_ROOT` selects a different SDK explicitly.
A project's `sdk_version` must match the selected SDK's `version.json`.
The compiler reports a mismatch before compiling. Each build loads the
modules it imports and their dependencies.

An SDK-pinned project can keep its own modules in `lib/` or the directory
specified by `module_root`. Bundled names resolve to the SDK. Use a manifest
entry such as `override.str = local` for an intentional local replacement.
`tezz doctor` reports local files that also appear in the SDK.
Existing projects without `sdk_version` keep their legacy import precedence.
Adding the SDK version opts an existing project into the new rules. Review
local replacements before making the change.

Third-party package contents are shared under the user's cache directory,
by name, version, and lockfile checksum. Windows defaults to
`%LOCALAPPDATA%/TezzNative/cache`, and Linux defaults to
`$XDG_CACHE_HOME/tezznative` or `~/.cache/tezznative`.
Set `TEZZ_PACKAGE_CACHE` to an absolute path to choose a different location.
The compiler checks the cached facade and its declared components against
the lockfile and package inventory.

Repeated native PE and ELF builds in SDK-pinned projects reuse matching
executables for the same output path. The cache checks the compiler binary,
target, command options, imported sources and executable contents. It
restages native runtime files on a hit. Linux builds require the compiler's
OpenSSL support for the cache. `TEZZ_BUILD_CACHE=0` disables it and
`TEZZ_BUILD_CACHE_TRACE=1` reports hits.

## Metadata Rules

`tezz.mod` is the source declaration:

- `name` must be a lowercase package identifier.
- `version` must use `x.y.z` semantic version form.
- `module_root` is `lib` for the public SDK.
- `registry` points to `https://tezznative.org/registry.tnx`.
- `registry_lib` points to `https://tezznative.org/download/sdk/lib/`.
- `dep.*` and `optdep.*` versions use the same `x.y.z` form.

Import `std` explicitly for the umbrella library in an SDK-pinned project.
In a legacy project, a `dep.std` pin continues to enable the compatibility
prelude. The compiler finds the nearest manifest from the source directory,
including when a command starts in a nested directory.

`tezz.lock` is the reproducibility declaration:

```text
# lock-meta v1 lines=<count> payload=<hash8> key=<key-id|none> sig=<sig|none>
name@version CHECKSUM URL
```

`registry.tnx` is the install declaration:

```text
# registry-meta v1 lines=<count> payload=<hash8> key=<key-id|none> sig=<sig|none>
name@version URL CHECKSUM
```

The package checksum is TezzNative's current deterministic 8-hex source-byte
hash used by `tools/tezz.tn` for package files, with `CRLF` normalized to
`LF` so Windows/Linux checkouts verify the same package payload. Release
archives and installers use SHA-256 through `download/release_manifest.json`;
both layers are gated, but they serve different scopes.

## Generated Docs

The package-trust gate generates `build/package_docs.generated.md` from
`tezz.mod` and `tezz.lock`. This proves the package inventory can be recreated
from source metadata instead of being hand-maintained.

The generated file is a build artifact and is intentionally not committed.

## First-Party Package Targets

These are the first-party package areas that should graduate behind the same
trust gate. A target is not promoted by name alone; it needs examples, tests,
metadata, and documented failure behavior.

| Target | Current Source | Promotion Rule |
| --- | --- | --- |
| JSON | `net` helpers and future `json` package | Parser/serializer fixtures, invalid-input tests, and docs generated from source metadata. |
| CLI argument parser | `examples/dx/cli_flags.tn` and future `cli` package | Flag parsing examples, error messages, and native/bytecode smoke. |
| Logging | future `log` package | Level filtering, formatting, file/stdout sinks, and failure behavior. |
| Config file support | future `config` package | Key/value, environment override, missing-file behavior, and example app. |
| Regex | future `regex` package | Deterministic matcher tests, unsupported-feature errors, and benchmark fixture. |
| SQLite binding | `tezzdb`/future `sqlite` binding | Open/query/transaction tests and C ABI layout checks where native SQLite is used. |
| HTTP client/server polish | `net`, `tezzserve`, `tezzapi` | Local loopback tests, parser edge cases, timeouts, and public-network tests only when isolated from CI flakiness. |
| Testing assertions | future `test` package | Assertion helpers, diff output, exit-code contract, and examples. |
| Benchmark helpers | `benchmarks/` harness and future `bench` package | Stable CSV/JSON output, skipped-tool reporting, and reproducible workload sources. |

## Verification

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-package-trust.ps1 -Tezzc .\TEZZC\tezzc.exe
```

Linux or WSL:

```bash
bash TEZZ/tests/conformance/run-package-trust.sh ./TEZZC/tezzc-linux-x64
```

Expected:

```text
PACKAGE_TRUST_SUMMARY passed=12 failed=0
```
