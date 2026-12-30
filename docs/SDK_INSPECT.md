# Inspect a TezzNative project offline

Use the staged x64 SDK with Python 3.11 or later and its matching `bin/tezzc.exe` and `bin/tnrt.dll`. Run these commands in a generated project directory. The SDK resolves its own compiler and library. When invoking the tool directly, replace `tezz-dev` with `python -B <sdk>/tools/devkit/inspect_project.py`.

## Editor diagnostics

~~~powershell
tezz-dev diagnostics main.tn --target tezzos-x86_64 --json
tezz-dev diagnostics model.tn --json
~~~

The compiler's editor query checks the saved file or, with `--stdin`, an unsaved UTF-8 buffer of at most 16 MiB for the same path. Reports include the absolute path, zero-based line and UTF-16 column, severity, message and compiler text. Missing project metadata and early compiler errors may produce text alone. Diagnostics do not run the application.

When a sibling `tezz.json` exists, `main.tn` defaults to TEZX. Other filenames default to native. TEZX diagnostics take the role and rights from the manifest. The project lock identifies panel or window templates, enabling the window and package providers in the diagnostic profile. Services use the notifications and package providers. Review the reported profile, especially for projects without a lock. Override `--role`, `--services`, `--rights` or `--providers` to check another host configuration. This diagnostic request grants no device permissions.

## Hosted debugger

~~~powershell
tezz-dev debug model.tn --break-line 5 --watch track --watch total --interactive
tezz-dev debug model.tn --break-line 6 --watch total --json
~~~

The playlist sample stops immediately before the accumulation statement on each loop iteration. The three displayed totals are 0, 7 and 21. Press Enter to resume or type `q` to terminate the run. The second command records the total 42 before the validation statement. Without `--interactive`, the program continues automatically. Read `hits` for observed values as text, `missed` for unreached lines and `exit_code` for the process result. Use the JSON output for test assertions.

This is a hosted bytecode source debugger. The tool inserts probes into a temporary sibling of the entry file, preserves relative imports and removes the sibling on exit. It needs write access to that directory. The original file is unchanged. Select indented statement lines within a function. The default is the first statement of a multiline `fn main`. Use up to 64 breakpoints and 16 simple identifier watches in scope at every breakpoint. Watches use the compiler's `say` output and work best with single-line scalar values. A failed probe reports the original line. Multi-line expressions, interactive programs reading stdin, simultaneous threads at a stop, native machine state and live TEZX guest attachment are outside this debugger's scope.

## Execution profiler

~~~powershell
tezz-dev profile model.tn --runs 7 --backend native --json
tezz-dev profile model.tn --runs 7 --backend bc --json
~~~

The native path builds one verified optimized Windows x64 executable in temporary storage, records `build_ns`, then measures separate process launches. The bytecode path launches the compiler VM for each sample. Its `vm_stages_ms` records import parsing, type checking, lowering, VM initialization and execution. Compare equivalent stages on the same host and power profile. `samples_ns` and `median_ns` include process startup, output capture and teardown. They exclude the native build. No warmup sample is discarded.

Only debug or profile trusted programs. Both commands execute project code with your current account's permissions and the source directory as working directory. Profiling repeats side effects between 1 and 100 times. Each process has a 60-second time limit and a 1 MiB output limit. The debugger also caps trace hits at 4,096. A nonzero application exit stops profiling and returns the failing exit code in the report.
