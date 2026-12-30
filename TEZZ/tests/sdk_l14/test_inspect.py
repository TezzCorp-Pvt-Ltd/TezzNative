"""Run with a staged offline Windows x64 SDK. No source checkout beside the project."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools/devkit"
SDK = os.environ.get("TEZZ_INSPECT_SDK")


class Inspect(unittest.TestCase):
    def setUp(self):
        if not SDK:
            self.skipTest("set TEZZ_INSPECT_SDK to a staged x64 SDK")
        folder = tempfile.TemporaryDirectory(prefix="tezz test ")
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.main = self.cwd / "main.tn"
        self.original = (TOOLS / "debug_sample.tn").read_bytes()
        self.main.write_bytes(self.original)

    def tearDown(self):
        self.assertEqual(self.main.read_bytes(), self.original)
        self.assertFalse(list(self.cwd.glob("debug_*.tn")))

    def invoke(self, *args, data=b"", ok=True, interactive=False):
        command = [sys.executable, "-B", TOOLS / "inspect_project.py", "--sdk", SDK, *args]
        if not interactive:
            command.append("--json")
        result = subprocess.run(command, input=data, cwd=self.cwd, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0 if ok else 1, (result.stdout, result.stderr))
        return result.stdout.decode("utf-8") if interactive else json.loads(result.stdout)

    def test_buffer(self):
        self.assertEqual(self.invoke("diagnostics")["diagnostics"], [])
        data = b"\xef\xbb\xbffn main() -> int:\n  ret unknown\n"
        error = self.invoke("diagnostics", "--stdin", data=data, ok=False)["diagnostics"][0]
        self.assertEqual(Path(error["path"]), self.main)
        self.assertEqual((error["line"], error["column"]), (1, 6))
        self.assertIn("unknown", error["message"])
        self.invoke("diagnostics", "--stdin", data=b"\0", ok=False)

    def test_language_server(self):
        def frame(method, params, **fields):
            payload = json.dumps(dict(jsonrpc="2.0", method=method, params=params, **fields)).encode()
            return f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload

        doc = dict(uri=self.main.as_uri())
        src = self.original.decode()
        data = b"".join([
            frame("initialize", {}, id=1),
            frame("initialized", {}),
            frame("textDocument/didOpen", dict(textDocument=dict(
                doc, languageId="tezznative", version=1, text=src))),
            frame("textDocument/definition", dict(textDocument=doc,
                  position=dict(line=5, character=7)), id=2),
            frame("textDocument/didChange", dict(textDocument=dict(doc, version=2),
                  contentChanges=[dict(text=src.replace("ret 0", "ret missing_value"))])),
            frame("textDocument/didChange", dict(textDocument=dict(doc, version=3),
                  contentChanges=[dict(text=src)])),
            frame("shutdown", None, id=3),
            frame("exit", None),
        ])
        sdk = Path(SDK).resolve()
        compiler = sdk / "bin/tezzc.exe"
        if not compiler.exists():
            compiler = sdk / "TEZZC/tezzc.exe"
        server = subprocess.run([compiler, "lsp", "--stdio"], cwd=self.cwd, input=data,
            capture_output=True, timeout=30, check=True,
            env=dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk)))
        messages, pending = [], server.stdout
        while pending:
            head, pending = pending.split(b"\r\n\r\n", 1)
            length = int(head.split(b":")[1])
            messages.append(json.loads(pending[:length]))
            pending = pending[length:]
        responses = {m["id"]: m["result"] for m in messages if "id" in m}
        self.assertEqual(responses[1]["capabilities"]["positionEncoding"], "utf-16")
        self.assertEqual(responses[2]["range"]["start"]["line"], 2)
        self.assertIsNone(responses[3])
        updates = [m["params"]["diagnostics"] for m in messages
                   if m.get("method") == "textDocument/publishDiagnostics"]
        self.assertIn("missing_value", json.dumps(updates))
        self.assertEqual(updates[-1], [])

    def test_tezx_profile(self):
        data = b"extern fn local() -> int\nfn main() -> int:\n  ret local()\n"
        report = self.invoke("diagnostics", "--stdin", "--target", "tezzos-x86_64",
                             data=data, ok=False)
        self.assertIn("TEZX", report["diagnostics"][0]["message"])

    def test_panel_defaults(self):
        project = dict(target="tezzos-x86_64", manifest=dict(role="app", rights=[]))
        (self.cwd / "tezz.json").write_text(json.dumps(project))
        (self.cwd / "tezz-dev.lock").write_text(json.dumps(dict(template="panel")))
        result = self.invoke("diagnostics")
        self.assertEqual(result["target"], "tezzos-x86_64")
        self.assertEqual(result["profile"]["rights"], "none")
        self.assertIn("window", result["profile"]["providers"].split(","))
        self.assertEqual(self.invoke("diagnostics", "--providers", "none")["profile"]["providers"],
                         "none")
        self.assertEqual(self.invoke("diagnostics", "--target", "native")["profile"], {})

    def test_breakpoints(self):
        report = self.invoke("debug", "--break-line", "5", "--break-line", "6", "--watch", "total")
        self.assertEqual(report["missed"], [])
        self.assertEqual([(p["line"], p["watches"]["total"]) for p in report["hits"]],
                         [(5, "0"), (5, "7"), (5, "21"), (6, "42")])
        self.assertEqual(self.invoke("debug")["hits"][0]["line"], 3)

    def test_missing_and_bad_breakpoints(self):
        for options in (["--break-line", "0"], ["--break-line", "2"], ["--watch", "x()"]):
            self.invoke("debug", *options, ok=False)
        error = self.invoke("debug", "--break-line", "6", "--watch", "missing", ok=False)
        self.assertIn("main.tn:6:", error["output"])

    def test_resume(self):
        args = ("debug", "--break-line", "6", "--watch", "total", "--interactive")
        out = self.invoke(*args, data=b"\n", interactive=True)
        self.assertIn("42", out)
        self.invoke(*args, data=b"q\n", interactive=True, ok=False)

    def test_profile(self):
        self.invoke("profile", "--runs", "0", ok=False)
        for backend in ("bc", "native"):
            r = self.invoke("profile", "--backend", backend, "--runs", "2")
            self.assertEqual(len(r["samples_ns"]), 2)
            self.assertGreater(min(r["samples_ns"]), 0)
            self.assertEqual(r["median_ns"], statistics.median(r["samples_ns"]))
            if backend == "native":
                self.assertGreater(r["build_ns"], 0)
            else:
                self.assertEqual(len(r["vm_stages_ms"]), 2)
                self.assertIn("execute", r["vm_stages_ms"][0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk", default=SDK, required=not SDK, type=Path)
    SDK = parser.parse_args().sdk.resolve(strict=True)
    unittest.main(argv=[sys.argv[0]])
