"""Check an extracted Windows x86 network SDK and deliberately incomplete copies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.release import sdk_payload as sdk


def check_removals(source, manifest):
    # Recompute the manifest after each removal to test dependency validation
    # independently of file checksums. Never move files from the input SDK.
    omissions = [f"bin/{dll}" for group in sdk.WIN32_NETWORK.values() for dll in group]
    omissions += ["bin/libcurl.dll", "bin/tezzhttp.dll"]
    omissions += [f"licenses/{group}/" for group in (*sdk.WIN32_NETWORK, "curl-client")]
    with tempfile.TemporaryDirectory(prefix="tezz-x86-payload-") as work:
        target = Path(work) / "sdk"
        shutil.copytree(source, target)
        for omission in omissions:
            excluded = Path(work) / "excluded"
            (target / omission).rename(excluded)
            files = {key: value for key, value in manifest["files"].items()
                     if not key.startswith(omission)}
            (target / sdk.MANIFEST).write_text(json.dumps(dict(manifest, files=files)), encoding="utf8")
            try:
                sdk.verify_payload(target, "windows", "x86")
            except (FileNotFoundError, ValueError) as error:
                if "SHA-256" in str(error) or Path(omission).name not in str(error):
                    raise
            else:
                raise RuntimeError(f"Accepted an incomplete SDK without {omission}")
            excluded.rename(target / omission)
    print(f"PASS refused {len(omissions)} missing runtime or notice groups with updated manifests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--previous", type=Path, help="also verify an earlier extracted x86 SDK")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("the protocol probe runs a Windows executable")
    if args.previous:
        old = sdk.verify_payload(args.previous.resolve(), "windows", "x86")
        print("PASS previous SDK", len(old["files"]), "files")
    source = args.sdk.resolve()
    manifest = sdk.verify_payload(source, "windows", "x86")
    if manifest.get("win32_network") is not True:
        parser.error("expected an x86 SDK with the full provider bundle")
    print("PASS network SDK", len(manifest["files"]), "files")
    system = Path(os.environ["SystemRoot"])
    env = dict(os.environ, PATH=os.pathsep.join(map(str, (system / "System32", system))))
    sdk.check_client_provider(source, source / "bin/tezzc.exe", "windows", env)
    print("PASS HTTP/2 and HTTP/3 without SDK or third-party providers on PATH")
    check_removals(source, manifest)


if __name__ == "__main__":
    main()
