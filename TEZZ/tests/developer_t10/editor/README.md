# T10 compiler and editor profiles

## Checking a project

Run from a private SDK project that contains the imported `os/` sources.
The first command models the SDK console. The second models a private
app with a window and clipboard rights. The third models Reminder.

```sh
tezzc check main.tn --target tezzos-x86_64
tezzc check main.tn --target tezzos-x86_64 --services 1.1 --providers threads,async,package,window --rights clipboard
tezzc check main.tn --target tezzos-x86_64 --services 1.1 --providers threads,async,package,notifications --rights console,autostart --role service
```

The compiler resolves the same project-relative SDK namespace as a
TEZX build and checks the typed entry module. Direct SDK calls are
matched to the [T9 contracts](../../packages_t9/providers/contract.csv).
The service table version is independent of the TEZX image ABI, SDK
release and operating system build. Checks produce no executable. Keep
the actual build, image inspection and publisher verification in the
deployment workflow.

| Option | Default | Allowed values |
| --- | --- | --- |
| `--services` | `1.1` | `1.0` or `1.1` |
| `--providers` | `threads,async` | `threads`, `async`, `package`, `network`, `window`, `notifications`, `capabilities` |
| `--rights` | `console` | `console`, `selected_files`, `network`, `audio`, `camera`, `clipboard`, `autostart` |
| `--role` | `app` | `app` or `service` |

Use comma-separated lists without spaces or duplicates. Use `none` for
an empty list. CLI checks require `fn main() -> int` or
`fn app_main(launch:*u8) -> int`. Editors also accept modules under
development without an entry point.

### Examples and fixes

| Source | Diagnosis | Action |
| --- | --- | --- |
| `extern fn host() -> int` | External host import unsupported | Supply a portable implementation or a supported SDK service |
| `os.thread.tid()` on 1.0 | Requires services 1.1 | Use a single-thread implementation or target a host with threads and 1.1 |
| `os.net.begin()` on the console | Requires package and network providers | Keep the offline path. For a private network app also obtain the network right and a fixed HTTPS URL |
| `os.gui.copy("42")` without clipboard rights | Clipboard denied | Offer manual copying, or request the right in the manifest and obtain an owner grant |
| `os.service.ready()` from an app | Requires the service role | Move readiness signaling to the service entry |

The check is conservative. Optional operations in conditional branches
still count. It checks literal service numbers in direct `os.abi` calls.
Dynamic opcodes, indirect and transitive calls, handle lifetime, fixed URL
policy, focus and provider state require runtime validation. The selected
profile grants no access. Independent target errors accumulate up to 16 per
query. A fatal syntax, name or type error ends that worker. The next edit
is checked with a fresh worker and the current unsaved overlays.

## Language server

See [VS Code settings](../../../../tezznative-vscode/README.md#target-a-tezzos-package).
For another client, launch `tezzc lsp --stdio` with
`TEZZ_EDITOR_TARGET=tezzos-x86_64` and optional
`TEZZ_EDITOR_SERVICES`, `TEZZ_EDITOR_PROVIDERS`, `TEZZ_EDITOR_RIGHTS`
and `TEZZ_EDITOR_ROLE` using the same syntax. Restart after changing the
environment. The compiler's `lsp --profile-capabilities` reply must be
`tezzos-x86_64 services=1.0,1.1`. Completion filters inaccessible calls.
Hover retains the signature, provider requirements and remedy. Navigation
opens the actual imported file, so callers can also inspect denied APIs.

## Reproduce

Run from the TezzNative repository root with Python assertions enabled
and fresh output paths. Use the current compiler sources, the companion
TEZZ-OS SDK tree and Node for the extension check. On hosts without Node,
use `--skip-extension` and record the missing client test.

```sh
python -B TEZZ/tests/developer_t10/editor/check.py --tezzc path/to/tezzc --out build/t10/editor-replay
```

[The runner](check.py) passed 18 CLI cases and five real LSP sessions on
Windows and WSL Linux. It verifies UTF-16 positions, navigation through
the imported GUI module, profile filters, diagnostics after a correction
and error limits. The [extension test](extension.js) on Windows invoked
the actual compiler through a simulated VS Code client and checked profile
changes. A live graphical VS Code session remains untested.

[The catalog check](catalog.py) compares all 74 bindings with the embedded
compiler table. After reviewing a T9 contract change, regenerate with
`python -B TEZZ/tests/developer_t10/editor/catalog.py --write` and rebuild
the compiler. Run both language-server and provider checks before adopting
the new table.
