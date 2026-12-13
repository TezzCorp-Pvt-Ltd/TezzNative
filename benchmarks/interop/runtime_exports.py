"""Compare the fixed native import table with a built tnrt library."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

SOURCE = Path(__file__).resolve().parents[2] / "TEZZC/src"
PAIR = re.compile(r'\{\s*"(\w+)"\s*,\s*"(\w+)"\s*\}')


def exports(library):
    if library.suffix.lower() == ".dll":
        raw = subprocess.check_output(["llvm-readobj", "--coff-exports", library], text=True)
        names = set(re.findall(r"^\s*Name: (\w+)$", raw, re.MULTILINE))
    else:
        raw = subprocess.check_output(["nm", "-D", "--defined-only", library], text=True)
        names = {line.split()[-1].split("@")[0] for line in raw.splitlines() if line.strip()}
    if not names:
        raise ValueError(f"no exports in {library}")
    return names


def socket_signatures():
    # This check is limited to tnrt's pointer and 64-bit integer signatures.
    declarations = (SOURCE / "tnrt.c").read_text(encoding="utf8")
    pattern = r"TN_EXPORT\s+(long long|unsigned char\*)\s+(tn_(?:net|tls)_\w+)\(([^)]*)\)"
    result = {}
    for ret, name, params in re.findall(pattern, declarations):
        kinds = ["p" if "*" in ret else "q"]
        for arg in params.split(","):
            if arg.strip() == "void":
                continue
            if "*" in arg:
                kinds.append("p")
            elif arg.strip().startswith("long long "):
                kinds.append("q")
            else:
                raise ValueError(f"unknown argument type for {name}: {arg}")
        result[name] = "".join(kinds)
    if "tn_net_local_port" not in result:
        raise ValueError("missing local port declaration")
    return result


def check_x86_rejection(compiler):
    """Make sure an unmapped hosted ABI fails before writing a PE file."""
    with TemporaryDirectory(prefix="tezz-x86-import-") as tmp:
        source = Path(tmp) / "unsupported.tn"
        target = source.with_suffix(".exe")
        source.write_text('import "net"\nfn main() -> int:\n    ret net.http_versions()\n',
                          encoding="utf8")
        result = subprocess.run([compiler.resolve(), "buildexe", source, target, "--verify"],
                                cwd=tmp, capture_output=True, text=True, timeout=60)
        message = result.stdout + result.stderr
        diagnostic = "x86 hosted ABI is unavailable for 'tn_http_versions'"
        if result.returncode != 1 or diagnostic not in message or target.exists():
            raise ValueError(f"expected an x86 ABI diagnostic and no executable, got {message}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--x86-compiler", type=Path, help="also check unsupported PE imports")
    args = parser.parse_args()
    source = (SOURCE / "native_imports.c").read_text(encoding="utf8")
    table = source.split("runtime_names[] = {", 1)[1].split("};", 1)[0]
    fixed = PAIR.findall(table)
    npu_api = (SOURCE.parent / "include/npu_api.h").read_text(encoding="utf8")
    npu_symbols = re.findall(r"^TN_NPU_API\(\s*(\w+)\s*,", npu_api, re.MULTILINE)
    if '#include "npu_api.h"' not in table or not npu_symbols:
        raise ValueError("check the generated NPU import table")
    fixed.extend((symbol, symbol) for symbol in npu_symbols)
    abi = PAIR.findall((SOURCE / "pe_x86_runtime_abi.h").read_text(encoding="utf8"))
    if not fixed or not abi:
        raise ValueError("empty runtime table")
    mapping = dict(fixed)
    signatures = dict(abi)
    if len(mapping) != len(fixed) or len(abi) != len(signatures):
        raise ValueError("duplicate import or ABI signature")
    sockets = socket_signatures()
    errors = [name for name, sig in sockets.items() if signatures.get(name) != sig]
    if errors:
        raise ValueError(f"missing or inconsistent x86 socket signatures: {errors}")
    available = exports(args.library)
    required = set(mapping.values()) | set(sockets)
    if args.library.suffix.lower() == ".dll":
        required.update(signatures)
    missing = sorted(required - available)
    if args.x86_compiler:
        if "tn_http_versions" in signatures:
            raise ValueError("choose a new unsupported import for the x86 diagnostic test")
        check_x86_rejection(args.x86_compiler)
    report = {"library": args.library.name, "fixed_imports": mapping,
              "imports_without_x86_signature": sorted(set(mapping.values()) - set(signatures)),
              "checked_x86_rejection": bool(args.x86_compiler),
              "windows_x86_signatures": signatures, "socket_signatures": sockets,
              "exports": sorted(available), "missing": missing}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf8")
    if missing:
        raise ValueError(f"missing runtime symbols: {missing}")
    print(f"PASS {len(fixed)} imports, {len(sockets)} socket signatures, {len(available)} exports")


if __name__ == "__main__":
    main()
