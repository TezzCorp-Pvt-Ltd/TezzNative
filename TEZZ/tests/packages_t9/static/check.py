"""Rebuild a pinned source library, link three consumers, and run them on TEZX."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "TEZZ-OS/tools")]
from library_package import verified_library_sources
from tezsdk import guest, image
from tezsdk.project import document
import tezx_static as static


def check(cc, vm, out, report):
    sdk = ROOT / "TEZZ/lib"
    spec = HERE / "library.json"
    verified = verified_library_sources(ROOT)
    report["sdk_files"] = len(verified)
    report["pins"] = sum(1 for row in (ROOT / "tezz.mod").read_text().splitlines()
                         if row.startswith("dep."))
    library = static.pack(cc, spec, sdk)
    report["archive"] = static.digest(library)
    report["library_bytes"] = len(library)
    path = out / "static.json"
    path.write_bytes(library)
    # Rebuild from a second root and opposite newline convention.
    staged = out / "copy"
    for module in document(spec)["modules"]:
        name = static.module_path(module)
        (staged / name).parent.mkdir(exist_ok=True, parents=True)
        (staged / name).write_bytes((sdk / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert static.pack(cc, spec, staged) == library
    for entry in (HERE / "audio.tn", HERE.parent / "providers/delivery.tn", HERE / "service.tn"):
        consumer = entry.stem
        data = static.link(cc, path, report["archive"], entry)
        assert data == static.link(cc, path, report["archive"], entry)
        info = image.inspect_image(data)
        result = guest.run(data, vm)
        assert (result["reason"], result["value"], result["stdout_hex"]) == ("exit", 42, ""), result
        (out / (consumer + ".tezx")).write_bytes(data)
        report["linked"][consumer] = dict(sha256=info["sha256"], file_bytes=len(data),
                                          mapped_bytes=info["image_bytes"], guest=result)
        print("PASS", consumer, len(data), "bytes, identical independent links, guest exit 42")

    def reject(reason, function):
        try:
            function()
        except ValueError as err:
            assert reason in str(err), (reason, str(err))
            report["rejected"].append(reason)
            return
        raise AssertionError("accepted " + reason)

    def changed(mutate, message):
        obj = document(spec)
        mutate(obj)
        modified = out / "changed.json"
        modified.write_bytes(static.canonical(obj))
        reject(message, lambda: static.pack(cc, modified, staged))

    changed(lambda s: s.update(abi="1.1"), "incompatible abi")
    changed(lambda s: s.update(target="linux"), "incompatible target")
    changed(lambda s: s.update(services="2.0"), "incompatible services")
    changed(lambda s: s.update(sdk="1.0.1"), "incompatible sdk")
    changed(lambda s: s["modules"].pop("media.audio"), "missing dependencies")
    changed(lambda s: s["modules"]["media.audio_wave"].update(requires=[]), "undeclared dependency")
    changed(lambda s: s["modules"]["media.audio"].update(requires=["media.audio_wave"]), "cyclic")
    bad = out / "bad.json"
    bad.write_bytes(library + b" ")
    reject("digest mismatch", lambda: static.link(cc, bad, report["archive"], entry))
    obj = json.loads(library)
    obj["bindings"]["core.providers"] = "{}"
    bad.write_bytes(static.canonical(obj))
    reject("ABI drift", lambda: static.link(cc, bad, static.digest(bad.read_bytes()), entry))
    obj["manifest"]["modules"]["core.providers"]["abi_sha256"] = static.digest(b"{}")
    bad.write_bytes(static.canonical(obj))
    reject("invalid ABI document", lambda: static.link(cc, bad, static.digest(bad.read_bytes()), entry))
    unknown = out / "unknown.tn"
    unknown.write_text('import "core.memory"\nfn main() -> int: ret 42\n', encoding="ascii")
    reject("only library modules", lambda: static.link(cc, path, report["archive"], unknown))
    provider = staged / "core/providers.tn"
    original = provider.read_bytes()
    renumbered = original.replace(b"PROVIDER_READY = 24", b"PROVIDER_READY = 29")
    assert renumbered != original
    provider.write_bytes(renumbered)
    reject("source drift", lambda: static.pack(cc, spec, staged))
    drift = original.replace(b"stdout_token:int", b"stdout_token:i32")
    assert drift != original
    provider.write_bytes(drift)
    source_pin = static.digest(drift.replace(b"\r\n", b"\n"))
    changed(lambda s: s["modules"]["core.providers"].update(source_sha256=source_pin), "ABI drift")
    # Give a changed source an internally consistent archive hash while
    # preserving the exported contract. The compiler must detect drift.
    obj = json.loads(library)
    obj["sources"]["core.providers"] = drift.decode().replace("\r\n", "\n")
    obj["manifest"]["modules"]["core.providers"]["source_sha256"] = source_pin
    bad.write_bytes(static.canonical(obj))
    reject("ABI VERIFY FAILED", lambda: static.link(cc, bad, static.digest(bad.read_bytes()), entry))
    provider.write_bytes(original)
    subprocess.run([cc, "cheader", provider, "providers.h", "--freestanding"],
                   cwd=out, check=True, timeout=30)
    assert "ProviderSession" in (out / "providers.h").read_text()
    error = subprocess.run([cc, "buildexe", provider, "invalid.tezx", "--target", static.TARGET],
                           capture_output=True, cwd=out, timeout=30)
    assert error.returncode == 1 and b"needs main()" in error.stderr and not (out / "invalid.tezx").exists()
    report["rejected"].append("library used as executable")
    print("PASS", report["sdk_files"], "SDK sources,", report["pins"], "pins,",
          len(report["rejected"]), "negative tests")


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "guest", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    cc = args.tezzc.resolve(strict=True)
    vm = args.guest.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    report = dict(passed=False, compiler=static.digest(cc.read_bytes()),
                  vm=static.digest(vm.read_bytes()), linked={}, rejected=[])
    try:
        check(cc, vm, out, report)
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
