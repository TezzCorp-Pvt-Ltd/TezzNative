"""Test TEZX target diagnostics and the compiler LSP over real stdio."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import catalog

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SDK = ROOT / "TEZZ-OS/sdk/v1"
TARGET = "tezzos-x86_64"
APP = """import "./os/abi"
import "./os/gui"
import "./os/net"
import "./os/thread"
fn main() -> int:
  let width = os.gui.width()
  let clip = len("😀") + os.gui.copy("x")
  let network = os.net.begin()
  ret os.thread.tid()
"""


def packet(method, identifier=None, **params):
    msg = dict(jsonrpc="2.0", method=method, params=params)
    if identifier is not None:
        msg["id"] = identifier
    body = json.dumps(msg).encode()
    return f"Content-Length: {len(body)}\r\n\r\n".encode() + body


def inspect_lsp(cc, env, root, services, providers, rights, role, denied):
    uri = (root / "main.tn").as_uri()
    doc = dict(uri=uri)
    module = root / "os/gui.tn"
    gui = module.read_text(encoding="utf8")
    lines = APP.splitlines()
    number = next(n for n, line in enumerate(lines) if "os.gui.copy" in line)
    prefix = lines[number].split("copy(")[0]
    column = len(prefix.encode("utf-16-le")) // 2

    def request(method, identifier, character):
        return packet("textDocument/" + method, identifier, textDocument=doc,
                      position=dict(line=number, character=character))

    def change(text, version):
        return packet("textDocument/didChange", textDocument=dict(doc, version=version),
                      contentChanges=[dict(text=text)])

    traffic = b"".join([
        packet("initialize", 0, capabilities={}), packet("initialized"),
        packet("textDocument/didOpen", textDocument=dict(doc, text=APP, version=1)),
        request("completion", 1, column), request("hover", 2, column + 1),
        request("definition", 3, column + 1),
        # Exercise the file opened by Go to Definition, including ./abi resolution.
        packet("textDocument/didOpen", textDocument=dict(uri=module.as_uri(), text=gui, version=1)),
        change(APP.replace("copy(", "missing("), 2),
        change("fn main() -> int:\n  ret 42\n", 3),
        packet("textDocument/didClose", textDocument=doc),
        packet("shutdown", 4), packet("exit")
    ])
    session = dict(env, TEZZ_EDITOR_TARGET=TARGET, TEZZ_EDITOR_SERVICES=services,
                   TEZZ_EDITOR_PROVIDERS=providers, TEZZ_EDITOR_RIGHTS=rights, TEZZ_EDITOR_ROLE=role)
    proc = subprocess.run([cc, "lsp", "--stdio"], cwd=root, env=session, input=traffic,
                          capture_output=True, check=True, timeout=45)
    assert proc.stderr == b"", proc.stderr[:300]
    stream = io.BytesIO(proc.stdout)
    results, diagnostics = {}, {}
    while header := stream.readline():
        assert header.startswith(b"Content-Length: ") and stream.readline() == b"\r\n"
        data = json.loads(stream.read(int(header.split(b":")[1])))
        if "id" in data:
            results[data["id"]] = data["result"]
        else:
            params = data["params"]
            if params["uri"] == uri:
                diagnostics[params.get("version")] = params["diagnostics"]
            elif params["uri"] == module.as_uri():
                assert not params["diagnostics"], params
    assert results[0]["capabilities"]["positionEncoding"] == "utf-16"
    assert results[4] is None
    labels = {item["label"]: item["detail"] for item in results[1]}
    hover = results[2]["contents"]["value"]
    assert "tezzos-x86_64 services " + services in hover and "right clipboard" in hover
    assert "1..255 printable ASCII bytes" in hover
    assert "_text" not in labels and "time_ms" in labels and "begin" in labels
    assert ("copy" in labels) == ("copy" not in denied), labels
    assert ("width" in labels) == ("width" not in denied), labels
    assert ("Unavailable." in hover) == ("copy" in denied), hover
    if "copy" in labels:
        assert "right clipboard" in labels["copy"]
    assert results[3]["uri"] == module.as_uri()
    decl = results[3]["range"]["start"]
    assert gui.splitlines()[decl["line"]][decl["character"]:].startswith("copy(")
    # A clean first open has no previous diagnostic group to clear.
    assert len(diagnostics.get(1, [])) == len(denied), diagnostics
    for name in denied:
        item = next(d for d in diagnostics[1] if "." + name + " " in d["message"])
        if name == "copy":
            assert item["range"] == dict(start=dict(line=number, character=column),
                                         end=dict(line=number, character=column + 4))
    assert any("unknown function 'missing'" in i["message"] for i in diagnostics[2]), diagnostics
    assert diagnostics[3] == [] and not (root / "main.tn").exists()
    return dict(services=services, providers=providers, rights=rights, role=role,
                denied=denied, completions=sorted(labels))


def check(cc, out, report, extension):
    catalog.verify()
    env = {k: v for k, v in os.environ.items() if not k.startswith("TEZZ_EDITOR_")}
    env.update(TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"))
    work = out / "probe project"
    shutil.copytree(SDK / "os", work / "os")
    source = work / "check.tn"
    profile = ["--target", TARGET]
    full = ["--providers", "threads,package,window,network", "--rights", "clipboard,network"]

    def check_cli(label, text, args, expected=(), cmd="check"):
        source.write_text(text, encoding="utf8")
        proc = subprocess.run([cc, cmd, source.name, *args], env=env, cwd=work, timeout=30,
                              capture_output=True)
        log = proc.stderr.decode("utf8", "replace")
        assert proc.returncode == int(bool(expected)), (label, proc.returncode, log[:420])
        for phrase in expected:
            assert phrase in log, (label, phrase, log[:420])
        report["checks"][label] = log.count("tezzc error:")
        return log

    check_cli("native", "fn main() -> int: ret 42\n", [])
    check_cli("app", APP, profile + full)
    check_cli("version", APP, profile + full + ["--services=1.0"], ["requires services 1.1"])
    check_cli("baseline", 'import "./os/process"\nfn main() -> int: ret os.process.monotonic_ns()\n',
              profile + ["--services=1.0", "--providers=none", "--rights=none"])
    denied = check_cli("recovery", "extern fn host_a() -> int\nextern fn host_b() -> int\n" + APP,
                       profile + ["--providers", "package,window", "--rights", "none"],
                       ["'clipboard' right", "'network' provider", "'threads' provider",
                        "TEZX does not support external function imports"])
    assert denied.count("tezzc error:") == 5
    many = APP.replace("  ret os.thread.tid()", "  os.net.begin()\n" * 25 + "  ret 0")
    assert check_cli("bound", many, profile, ["'package' provider"]).count("tezzc error:") == 16
    service = 'import "./os/service"\nfn app_main(data:*u8) -> int: ret os.service.ready()\n'
    check_cli("service", service, profile + ["--providers=package", "--role", "service"])
    check_cli("role", service, profile + ["--providers=package"], ["requires a service"])
    check_cli("service-window", APP, profile + full + ["--role=service"], ["requires an app window"])
    raw = 'import "./os/abi"\nfn main() -> int: ret os.abi.tezzos_call(35,0,0,0)\n'
    check_cli("dispatch", raw, profile + ["--providers=package,window"], ["'clipboard' right"])
    check_cli("reserved", raw.replace("(35,", "(29,"), profile, ["unknown service number"])
    read = 'import "./os/fs"\nfn main() -> int:\n  dst:[u8;2]\n  unsafe: ret os.fs.read(1,&dst[0],2)\n'
    check_cli("absent", read, profile, ["OS_UNSUPPORTED"])
    check_cli("bad version", APP, profile + ["--services", "1.2"], ["expected --services"])
    check_cli("bad rights", APP, profile + ["--rights", "root"], ["invalid --rights"])
    check_cli("bad extension", APP, profile + ["--providers=threads,threads"], ["invalid --providers"])
    check_cli("wrong command", APP, profile, ["TEZX is for offline"], cmd="run")
    check_cli("duplicate target", APP, profile + ["--target=native"], ["duplicate target"])
    check_cli("host options", APP, ["--services=1.1"], ["require --target"])
    assert not list(work.rglob("*.tezx"))
    print("PASS", len(report["checks"]), "compiler cases", flush=True)
    for args in [
        ("1.0", "threads,package,window,network", "network,clipboard", "app", ["width", "copy", "begin", "tid"]),
        ("1.1", "threads,async", "console", "app", ["width", "copy", "begin"]),
        ("1.1", "threads,package,window", "none", "app", ["copy", "begin"]),
        ("1.1", "threads,package,window,network", "network,clipboard", "app", []),
        ("1.1", "threads,package,window,network", "network,clipboard", "service", ["width", "copy"]),
    ]:
        report["lsp"].append(inspect_lsp(cc, env, work, *args))
    print("PASS", len(report["lsp"]), "LSP sessions", flush=True)
    if extension:
        subprocess.run(["node", HERE / "extension.js", cc], cwd=work, env=env, timeout=30, check=True)
        report["extension"] = "mock client passed"


def main():
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tezzc", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--skip-extension", action="store_true", help="for hosts without Node")
    args = cli.parse_args()
    cc, out = args.tezzc.resolve(strict=True), args.out.resolve()
    out.mkdir(parents=True)
    report = dict(compiler=sha256(cc.read_bytes()).hexdigest(), checks={}, lsp=[],
                  extension="skipped", passed=False)
    try:
        check(cc, out, report, not args.skip_extension)
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
