"""Formatter preservation and compiler diagnostics across CLI and editor edits."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SDK = ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build/verification/formatter")
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(SDK))
    results = []

    def run(*arguments, status=0):
        result = subprocess.run([str(args.compiler.resolve()), *map(str, arguments)],
                                cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        if result.returncode != status:
            raise AssertionError(f"{arguments}: expected {status}, got {result.returncode}\n{result.stdout}{result.stderr}")
        return result

    def verify(name, action):
        try:
            action()
            results.append({"name": name, "status": "pass"})
        except Exception as error:
            results.append({"name": name, "status": "fail", "error": str(error)})

    with tempfile.TemporaryDirectory(prefix="formatter-", dir=output) as temporary:
        directory = Path(temporary)
        original = (ROOT / "tests/regression/formatter/else_if.tn").read_bytes()

        def branches():
            path = directory / "branches.tn"
            path.write_bytes(original)
            run("run", path, "--bc")
            run("fmt", path)
            formatted = path.read_bytes()
            run("check", path)
            run("run", path, "--bc")
            run("fmt", path)
            assert path.read_bytes() == formatted, "formatter is not idempotent"
        verify("else_if_all_paths_preserved_and_idempotent", branches)

        def check_mode():
            path = directory / "check.tn"
            path.write_bytes(original)
            modified = path.stat().st_mtime_ns
            run("fmt", path, "--check", status=1)
            assert path.read_bytes() == original, "--check modified the unformatted source"
            assert path.stat().st_mtime_ns == modified, "--check rewrote the unformatted source"
            run("fmt", path)
            formatted = path.read_bytes()
            modified = path.stat().st_mtime_ns
            run("fmt", path, "--check")
            assert path.read_bytes() == formatted, "--check modified the formatted source"
            assert path.stat().st_mtime_ns == modified, "--check rewrote the formatted source"
        verify("check_mode_reports_changes_without_writing", check_mode)

        for option in ("--chek", "--unknown", "unexpected.tn"):
            def reject(flag=option):
                path = directory / "unknown.tn"
                path.write_bytes(original)
                run("fmt", path, flag, status=1)
                assert path.read_bytes() == original, "unknown option modified the source"
            verify("reject_option_" + option, reject)

        def malformed():
            path = directory / "invalid.tn"
            data = b"fn main() -> int:\n  else if:\n"
            path.write_bytes(data)
            run("fmt", path, status=1)
            assert path.read_bytes() == data, "parse failure modified the source"
        verify("invalid_source_preserved", malformed)

        def existing_format_contract():
            path = directory / "existing.tn"
            source = ROOT / "tests/conformance/dx/fmt/control_flow.input.tn"
            expected = ROOT / "tests/conformance/dx/fmt/control_flow.formatted.tn"
            path.write_bytes(source.read_bytes())
            run("fmt", path)
            assert path.read_text() == expected.read_text(), "existing formatting contract changed"
            run("fmt", path, "--check")
        verify("existing_control_flow_format_contract", existing_format_contract)

        def indentation_widths():
            path = directory / "indentation.tn"
            path.write_bytes(
                b"class Meter:\n"
                b"\tvalue:int\n"
                b"\tfn read(self:*Meter) -> int:\n"
                b"\t\tret self.value\n"
                b"\n"
                b"async fn ready() -> int:\n"
                b"\tret 0\n"
            )
            run("fmt", path)
            lines = path.read_text().splitlines()
            assert lines[1] == "    value:int"
            assert lines[3] == "        ret self.value"
            assert lines[-1] == "    ret 0"
            run("fmt", path, "--check")
            run("fmt", path, "--indent-size", "2")
            lines = path.read_text().splitlines()
            assert lines[1] == "  value:int"
            assert lines[3] == "    ret self.value"
            run("fmt", path, "--check", "--indent-size", "2")
            run("fmt", path, "--check", status=1)
            run("fmt", path, "--indent-size", "4")
            run("fmt", path, "--check")
        verify("four_space_default_for_preserved_declarations_and_two_space_override", indentation_widths)

        def layout_round_trip():
            path = directory / "mixed layout.tn"
            path.write_bytes(
                b"fn main() -> int:\r\n"
                b"\t// Keep a blank line and a literal containing punctuation.\r\n\r\n"
                b"    if text_equals(\"a: //\\tb\", \"a: //\\tb\"):\r\n"
                b"\t  if 0xff_ff == 65535:\r\n"
                b"\t    ret 0\r\n"
                b"    ret 1"
            )
            for size in ("4", "2", "4"):
                run("check", path)
                run("run", path, "--bc")
                run("fmt", path, "--indent-size", size)
                formatted = path.read_bytes()
                run("fmt", path, "--indent-size", size)
                assert path.read_bytes() == formatted, size
                run("fmt", path, "--check", "--indent-size", size)
                run("run", path, "--bc")
        verify("mixed_tabs_comments_escapes_and_crlf_round_trip", layout_round_trip)

        def editor_diagnostics():
            path = directory / "editor changes.tn"
            broken = "fn main() -> int:\n    ret unknown_result\n"
            fixed = broken.replace("unknown_result", "0")
            path.write_bytes(broken.encode())
            lint = run("lint", path, status=1)
            message = "unknown name 'unknown_result'"
            assert ":2:9: tezzc error: " + message in lint.stderr, lint.stderr
            incomplete = broken.replace("unknown_result", "(")
            path.write_bytes(incomplete.encode())
            assert ":2:10: tezzc error: expected expression" in run("lint", path, status=1).stderr
            path.write_bytes(fixed.encode())
            run("lint", path)

            # The editor overlay is allowed to differ from the on-disk file.
            uri = path.as_uri()
            packets = []

            def send(method, params, request_id=None):
                body = {"jsonrpc": "2.0", "method": method, "params": params}
                if request_id is not None:
                    body["id"] = request_id
                data = json.dumps(body).encode()
                packets.append(b"Content-Length: %d\r\n\r\n" % len(data) + data)

            send("initialize", {"capabilities": {}}, 1)
            send("initialized", {})
            send("textDocument/didOpen", {"textDocument": {
                "uri": uri, "version": 1, "languageId": "tezznative", "text": broken}})
            for version, text in ((2, fixed), (3, incomplete), (4, fixed), (5, broken)):
                send("textDocument/didChange", {"textDocument": {"uri": uri, "version": version},
                                                "contentChanges": [{"text": text}]})
            send("textDocument/didClose", {"textDocument": {"uri": uri}})
            send("shutdown", None, 2)
            send("exit", None)
            process = subprocess.run([args.compiler.resolve(), "lsp", "--stdio"], env=env, cwd=ROOT,
                                     input=b"".join(packets), capture_output=True, timeout=60, check=True)
            stream = process.stdout
            replies = []
            while stream:
                headers, stream = stream.split(b"\r\n\r\n", 1)
                size = int(next(line.split(b":", 1)[1] for line in headers.splitlines()
                                if line.lower().startswith(b"content-length:")))
                assert 0 < size <= len(stream)
                replies.append(json.loads(stream[:size]))
                stream = stream[size:]
            assert replies[0]["id"] == 1 and replies[0]["result"]["capabilities"]["textDocumentSync"]["change"] == 1
            assert replies[-1]["id"] == 2 and replies[-1]["result"] is None
            updates = [r["params"] for r in replies if r.get("method") == "textDocument/publishDiagnostics"]
            assert [u.get("version") for u in updates] == [1, 2, 3, 4, 5, None], updates
            assert all(u["uri"] == uri for u in updates)
            syntax, = updates[2]["diagnostics"]
            assert syntax["severity"] == 1 and syntax["message"] == "expected expression", syntax
            assert syntax["range"]["start"] == {"line": 1, "character": 9}, syntax
            for update in updates[::4]:
                error, = update["diagnostics"]
                assert error["severity"] == 1 and error["message"] == message, error
                assert error["range"]["start"] == {"line": 1, "character": 8}
            assert all(not u["diagnostics"] for u in updates[1::2])
            assert path.read_bytes() == fixed.encode()
        verify("lint_and_lsp_agree_and_clear_diagnostics_on_fix_and_close", editor_diagnostics)

        def speech_module():
            path = directory / "speech_text.tn"
            path.write_bytes((ROOT / "lib/tts/text.tn").read_bytes())
            run("fmt", path)
            formatted = path.read_bytes()
            run("fmt", path, "--check")
            assert path.read_bytes() == formatted
        verify("actual_speech_module_format_is_valid_and_idempotent", speech_module)

        def pointer_casts():
            path = directory / "cast_precedence.tn"
            path.write_bytes((ROOT / "tests/regression/formatter/cast_precedence.tn").read_bytes())
            run("check", path)
            run("run", path, "--bc")
            run("fmt", path)
            formatted = path.read_bytes()
            run("check", path)
            run("run", path, "--bc")
            executable = directory / ("cast_precedence.exe" if os.name == "nt" else "cast_precedence")
            run("buildexe", path, executable, "--verify")
            subprocess.run([str(executable)], cwd=ROOT, env=env, check=True, capture_output=True, timeout=60)
            run("fmt", path, "--check")
            assert path.read_bytes() == formatted
        verify("pointer_address_dereference_and_unary_casts_preserve_behavior", pointer_casts)

    report = {"results": results, "passed": sum(r["status"] == "pass" for r in results),
              "failed": sum(r["status"] == "fail" for r in results)}
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
