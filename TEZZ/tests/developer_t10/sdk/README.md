# Private TEZX developer SDK

This SDK cross-builds x86-64 TEZX 1.0 programs with ABI 1.0 and services 1.1.
The console guest uses the existing N6 profile. The separate install rehearsal
targets TEZZOS 0.1.39 build 100. It uses a fresh RAM filesystem each time.
It cannot update an installed OS or put applications on your desktop.

## First run

Use a trusted archive for your host. Compare its SHA-256 with the release
record before opening it. Extract into an empty directory. Work in its
parent so that `sdk/` and your projects are siblings. Keep the SDK read-only.
Use Python 3.11 or later with assertions enabled and `cryptography` installed
in the environment itself. Put `qemu-system-x86_64` on PATH. Neither a
checkout nor a C compiler is required. The examples below use `python`
from the activated environment.

On Windows PowerShell run

```powershell
python -m venv env
.\env\Scripts\Activate.ps1
python -m pip install cryptography
$pin = Read-Host "Trusted SHA-256 of SDK SHA256SUMS"
python -B sdk/tools/tezx_dev.py verify-sdk $pin
python -B sdk/tools/replay.py --sha256 $pin --out results
```

On Linux run

```sh
python3 -m venv env
. env/bin/activate
python -m pip install cryptography
printf 'Trusted SHA-256 of SDK SHA256SUMS > '
read -r pin
python -B sdk/tools/tezx_dev.py verify-sdk "$pin"
python -B sdk/tools/replay.py --sha256 "$pin" --out results
```

The pin is the digest of the inventory, distinct from the archive digest.
Use the one supplied separately for your download. Stop on any error.
Choose a new results directory for every run. Expect six PASS lines and
`passed` set to true in `results/report.json`. Replay uses disposable
projects, creates fresh preview keys outside the projects and cleans up
those keys on exit. The report contains hashes and diagnostics.

## Work on a project

```sh
python -B sdk/tools/tezx_dev.py new app calc
python -B sdk/tools/tezx_dev.py fmt calc
python -B sdk/tools/tezx_dev.py fmt calc --check
python -B sdk/tools/tezx_dev.py test calc
python -B sdk/tools/tezx_dev.py build calc
python -B sdk/tools/tezx_dev.py build calc --clean
python -B sdk/tools/tezx_dev.py test calc --optimized
python -B sdk/tools/tezsdk inspect calc/out/app.tezx
python -B sdk/tools/tezx_dev.py package calc
```

Repeat with `new service reminders` or `new textfind search` and substitute
the new directory in the later commands. By default builds use the scalar
configuration. Pass `--optimized` to each build, test or package command
that should enable both IR and TEZX optimizers. Each writes its own result
to the same output names. Keep `out/app.tezx` with `out/app.tezdbg`.
The cache reuses the validated pair. `--clean` bypasses it. Compare image,
symbols and unsigned package digests independently of signing.

Use simple root module names like `matcher.tn` with `./matcher` imports.
Keep SDK bindings unchanged. `sdk.lock` pins the compiler, ABI, target,
service profile and bindings. A lock mismatch requires review. To migrate
between machines with different compilers, create a new project with the
new SDK and port reviewed application sources. Avoid copying `out` or
editing lock digests. Library consumers use a separate static link path.

The unprivileged console must refuse the desktop programs with exit 1.
Their separate tests expect 42 for the Calculator arithmetic, Reminder
with simulated readiness, notification retry and sleep, and the Text Find
matcher. The console cannot verify a desktop window, clipboard or login.

```sh
python -B sdk/tools/tezx_dev.py new worker search_worker
python -B sdk/tools/tezx_dev.py test search_worker
python -B sdk/tools/tezx_dev.py new library providers
python -B sdk/tools/tezx_dev.py test providers
python -B sdk/tools/tezx_dev.py new fault broken
python -B sdk/tools/tezx_dev.py test broken --optimized
python -B sdk/tools/tezx_trace.py breakpoints --image broken/out/app.tezx --site main.tn:3 --local
```

Worker and the scalar static library consumer return 42. The latter packs
`lib/core/providers.tn` as `out/library.json` and checks its digest before
linking. The deliberate divide by zero must map to `main.tn` line 3 in the
fault stack. Breakpoint ranges support recorded replay. Keep `--local`
output and raw probe logs private. Use `tools/probe.tn` for instrumented
debug builds and `python -B sdk/tools/tezx_trace.py --help` to inspect traces.

## Editor and diagnostics

Point your editor at `sdk/bin/tezzc` (`tezzc.exe` on Windows) and use
`lsp --stdio`. Set `TEZZ_EDITOR_TARGET=tezzos-x86_64` and
`TEZZ_EDITOR_SERVICES=1.1` before startup. For Calculator set
`TEZZ_EDITOR_PROVIDERS=threads,async,package,window` and
`TEZZ_EDITOR_RIGHTS=clipboard`. Restart after changes.
From the project directory check the same configuration with

```sh
../sdk/bin/tezzc check main.tn --target tezzos-x86_64 --services 1.1 --providers threads,async,package,window --rights clipboard
```

For Reminder select `--role service --providers threads,async,package,notifications --rights console,autostart`.
Replace unsupported host `extern` declarations with portable functions.
If a provider is missing, select a host that supplies it or provide an
offline path. A missing permission needs a matching manifest and publisher
grant or a user flow that avoids the operation. Editor choices alone
cannot grant access. See `docs/providers.csv` for the underlying contracts.

## Sign and rehearse installation

For unattended tests use replay above. For manual preview signing use
a fresh owner-only directory outside the project and SDK for `private`.
Never reuse a production key. Protect the private key, distribute only the
public key through a trusted channel and retire the preview key after use.

```sh
python -B sdk/tools/tezsdk keygen --preview private/test.key private/test.pub
python -B sdk/tools/tezsdk sign --preview calc/out/app.unsigned.tez private/test.key calc.tez
python -B sdk/tools/tezsdk inspect calc.tez
python -B sdk/tools/tezsdk verify calc.tez private/test.pub --id local.calculator --os-version 0.1.39 --os-build 100
python -B sdk/tools/tezx_dev.py install calc.tez --public private/test.pub --id local.calculator
```

For the service use its own draft, `reminder.tez` and `local.reminder`.
The third grant is `local.textfind`. Only these example identities,
their exact roles and rights, version 1.0.0, UID 1000 and packages up to
256 KiB are supported by the fixture. Expect `installed`, `remounted` and
`removed` to be true. A wrong publisher must fail. The fixture checks the
installed version after remount and absence after uninstall and remount.
