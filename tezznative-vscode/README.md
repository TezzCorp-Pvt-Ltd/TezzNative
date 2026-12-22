# <p align="center"><img src="https://raw.githubusercontent.com/TezzCorp-Pvt-Ltd/TezzNative/main/tezznative-vscode/tezznative-icon.png" alt="TezzNative official language logo" width="160"/></p>

# <p align="center">🌌 TezzNative Language Support</p>

<p align="center">
  <b>TezzNative and TCSS language support for Visual Studio Code</b>
</p>

---

**TezzNative** is a next-generation, high-performance systems programming language designed by **TezzCorp**. This official extension provides first-class support for TezzNative in Visual Studio Code, ensuring a premium, responsive, and productive development experience.

---

## 💎 Features

### 1. ✨ Precision Syntax Highlighting
A robust, highly optimized TextMate grammar engine that highlights every detail of the TezzNative language:
*   **Keywords & Control Flow**: Strict types, loop patterns, pattern matches, error-aware functions, and JIT primitives.
*   **Strings & Interpolations**: Seamless highlighting of normal strings and formatted interpolated strings (`f"..."`).
*   **Variable Bindings & Literals**: Distinct coloring for type assertions (`let x:int`), scientific floating points, and memory pointers.

### 2. 📝 Production-Ready Code Snippets
Get up to speed immediately with our high-productivity autocompletion templates:
*   `fn` — Function definitions with return type signatures.
*   `struct` — Custom data records.
*   `serve_ws_upgrade` — Highly-concurrent HTTP/2 WebSocket upgrade handlers (`tezzserve`).
*   `db_query` — ACID-compliant B+ Tree database cursor lookups (`tezzdbql`).
*   `tts` / `stt` — Formant audio synthesis and microphone voice-recognition loops.

### 3. 📡 Native Language Server

VS Code uses the SDK's compiler-backed language server for diagnostics,
type and signature hover, Go to Definition, and contextual completion.

#### Target a TEZZOS package

Use a T10 compiler. Run `tezzc lsp --profile-capabilities` to verify
support. The default target is `native`. To check a TEZX console project,
set `tezznative.target` to `tezzos-x86_64` in this window. The defaults
select services 1.1, the threads and async providers, an app role and
the console right.

For a private windowed application with a clipboard grant, use these
workspace settings.

```json
{
  "tezznative.target": "tezzos-x86_64",
  "tezznative.serviceVersion": "1.1",
  "tezznative.providers": ["threads", "async", "package", "window"],
  "tezznative.rights": ["clipboard"],
  "tezznative.role": "app"
}
```

Changes restart the language server. A window uses one profile. Open
separate windows to work on projects with distinct service versions
or rights. Use `[]` for no rights or providers. Switching to services
1.0 filters out newer bindings. Hover over an existing call to see its
requirements and input limits. Go to Definition follows the project's
actual imported SDK file, including when the operation is unavailable.

The compiler checks direct calls from the current module. For example,
`os.gui.copy` needs the package and window providers and the clipboard
right. Choose another path if the right is unavailable. Changing editor
settings grants no access. The signed manifest, current owner policy
and running kernel still control the operation.

### 4. TCSS for desktop projects

Open a `.tcss` file for syntax highlighting, an outline of rules, and
suggestions for properties, values, and design tokens. Go to Definition works
on tokens declared in the same stylesheet and on `.tcss` paths inside TezzNative
strings. The current SDK checks unsaved stylesheets using the same parser as
`tezz tcss check assets/theme.tcss`.

---

## 🛠 Quickstart Guide

1.  **Install the Extension**: Install this extension directly from the VS Code Marketplace.
2.  **Install TezzNative SDK**: Use the [PowerShell CLI installer](https://tezznative.org/install.ps1) or the [Windows x64 MSI package](https://tezznative.org/download/tezznative-x64.msi).
3.  Open a `.tn` file. The extension looks for `tezzc` under the SDK's `bin` directory and then on `PATH`. For a source build or another installation, set `tezznative.compilerPath` to the compiler's full path in **User Settings**.

Extension 2.2.0 starts `tezzc lsp --stdio` with a current SDK. Imported
modules use open editor buffers, including unsaved changes. Use
**Trigger Suggest** after a module or class member's dot to see available
symbols. Other LSP clients can use `tezz lsp --stdio` or `tezz_lsp`.

For older SDKs, the extension falls back to the SDK's `tezz_lsp` executable. Set
`tezznative.serverPath` in **User Settings** to select a standalone server
explicitly.

See the [official TezzNative LSP guide](https://tezznative.org/docs/lsp) for editor setup and the currently supported language-server features.

---

## 📦 Bundled standard library Support
Provides autocomplete and LSP hooks for all 50+ core standard library modules, including:
*   `std`, `io`, `str`, `math`, `os`, `sys`, `time` (Core systems layers)
*   `tezzdb`, `tezzdbql` (ACID B+ Tree SQL engine)
*   `tezzserve` (HTTP/2 & WebSocket web server)
*   `llm`, `nn`, `tokenizer` (Transformer Neural network stack)
*   `tts`, `stt` (Real-time Speech Synthesis & microphone transcribers)

---

## 🛡 License
© 2026 TezzCorp Pvt Ltd. All Rights Reserved. Engineered and Sponsored by **Rohit Pathak**, Director of TezzCorp Pvt Ltd.
Licensed under the [TezzCorp Private Source License (TPSL v1.0)](https://github.com/TezzCorp-Pvt-Ltd/TezzNative/blob/main/LICENSE.txt).
