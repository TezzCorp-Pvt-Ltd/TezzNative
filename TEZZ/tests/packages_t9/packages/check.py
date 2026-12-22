"""Cross-build and verify the three private SDK examples with disposable keys."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[4]
OS = ROOT / "TEZZ-OS"
sys.path.insert(0, str(OS / "scratch"))
sys.path.insert(0, str(ROOT / "tools"))
from stage_tezx_sdk import stage
from tezx_packages import trusted_policy


def digest(data):
    return sha256(data).hexdigest()


def canonical(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def example(sdk, folder, cc, app, name, role, rights):
    from tezsdk import project

    item = project.new(folder, "console", app)
    item["manifest"].update(name=name, app_version="1.0.0", role=role, rights=rights)
    item["expect"] = dict(exit=0, stdout="")
    (folder / project.PROJECT).write_bytes(canonical(item))
    source = sdk / "apps" / app.split(".")[1]
    shutil.copyfile(source / "native/main.tn", folder / "main.tn")
    for filename in {"local.calculator": ["calculator.tn"], "local.textfind": ["matcher.tn"]}.get(app, []):
        shutil.copyfile(source / filename, folder / filename)
    obj = project.load(folder, "0.1.39", 100)
    data, info, symbols = project.build(folder, str(cc))
    assert info["sha256"] == digest(data) and symbols
    return data, obj["manifest"]


def build(sdk, out, report):
    from tezsdk import package, project
    from tezx_examples import N9_EXAMPLES, FIND, FIND_PUBLIC, PUBLIC
    from tezx_policy import render

    cc = sdk / "bin" / ("tezzc.exe" if os.name == "nt" else "tezzc")
    os.environ.update(TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(out / "cache"), TEZZ_BUILD_CACHE="0")
    assert digest(cc.read_bytes()) == report["compiler"]
    fixtures = project.document(sdk / "docs/tezx/n10-sdk-fixtures-v1.json")
    assert fixtures["profile"] == project.PROFILE
    dest = out / "packages"
    dest.mkdir()
    policy = dest / "policy.json"
    grants = []
    with TemporaryDirectory() as tmp:
        secrets = Path(tmp)
        for key in (PUBLIC, FIND_PUBLIC):
            package.preview_keypair(secrets / key, dest / key)
        for app, _, role, rights in N9_EXAMPLES:
            public = FIND_PUBLIC if app == FIND else PUBLIC
            grant = dict(id=app, public=public, min_version="1.0.0", uid=1000,
                         role=role, rights=rights, url="")
            if role == "app":
                grant["window"] = True
            grants.append(grant)
            (dest / (app + ".pub")).write_bytes(package.preview_public(dest / public))
        policy.write_bytes(canonical(dict(publishers=grants, revoked=[])))
        with trusted_policy(policy) as authorize:
            for details, grant in zip(N9_EXAMPLES, grants):
                app = grant["id"]
                first = out / "first" / app
                image, manifest = example(sdk, first, cc, *details)
                second, copy = example(sdk, out / "second" / app, cc, *details)
                draft = package.pack(image, manifest)
                assert image == second and draft == package.pack(second, copy)
                (dest / (app + ".tezx")).write_bytes(image)
                private = secrets / grant["public"]
                row = report["examples"][app] = dict(image_bytes=len(image), image=digest(image),
                    original_image_matches=digest(image) == fixtures["examples"][app][1],
                    unsigned=digest(draft), packages={})
                for version, suffix in (("1.0.0", ""), ("1.0.1", ".upgrade")):
                    data = draft
                    if suffix:
                        data = package.pack(image, dict(manifest, app_version=version),
                                            {"release.txt": b"T9 disposable upgrade 1.0.1\n"})
                    signed = package.preview_sign(data, private)
                    decision = authorize(signed, identity=app, uid=1000, os_version="0.1.39", os_build=100)
                    assert decision.image_sha256 == row["image"] and decision.version == version
                    path = dest / (app + suffix + ".tez")
                    path.write_bytes(signed)
                    assert digest(project.read(path)) == decision.package_sha256
                    row["packages"][version] = dict(bytes=len(signed), **vars(decision))
                print("PASS", app, len(image), "bytes and two signed versions", flush=True)
        render(policy, n9_preview_build=100)
        boundaries(dest, secrets, report)


def boundaries(dest, secrets, report):
    from tezsdk import package, project
    from tezx_examples import PUBLIC, FIND_PUBLIC
    from test_tezx_n7_verify import build as kernel_build

    app = "local.reminder"
    target = dict(identity=app, uid=1000, os_version="0.1.39", os_build=100)
    folder = dest.parent / "first" / app
    manifest = project.load(folder, "0.1.39", 100)["manifest"]
    raw = (dest / (app + ".tezx")).read_bytes()
    signed = (dest / (app + ".tez")).read_bytes()
    upgraded = (dest / (app + ".upgrade.tez")).read_bytes()
    policy = dest / "policy.json"
    pub = package.preview_public(dest / PUBLIC)

    def reject(label, reason, action):
        try:
            action()
        except ValueError as error:
            assert reason.lower() in str(error).lower(), (label, str(error))
            report["rejected"].append(label)
            return
        raise AssertionError(f"unexpected acceptance of {label}")

    def sign(changes, key=PUBLIC):
        return package.preview_sign(package.pack(raw, {**manifest, **changes}), secrets / key)

    def flip(data, offset):
        result = bytearray(data)
        result[offset] ^= 1
        return bytes(result)

    def oversized():
        return package.pack(raw, manifest, {"content": bytes(limit + 1)})

    with trusted_policy(policy) as authorize, TemporaryDirectory() as tmp:
        def admit(data=signed, **changes):
            return authorize(data, **{**target, **changes})

        assert admit(os_build=97).identity == app
        reject("older OS", "requires OS version", lambda: admit(os_version="0.1.38", os_build=101))
        reject("older build", "requires OS build", lambda: admit(os_version="0.1.40", os_build=96))
        reject("absent target", "target version", lambda: admit(os_version=None, os_build=None))
        reject("other owner", "no grant", lambda: admit(uid=1001))
        reject("unknown identity", "no grant", lambda: admit(identity="local.missing"))
        reject("wrong identity", "package id", lambda: admit(identity="local.calculator"))
        reject("draft", "unsigned", lambda: admit(package.pack(raw, manifest)))
        unknown = sign({}, FIND_PUBLIC)
        reject("different publisher", "untrusted publisher", lambda: admit(unknown))
        reject("version below floor", "below policy", lambda: admit(sign({"app_version": "0.9.99"})))
        reject("role", "exceed grant", lambda: admit(sign({"role": "app", "rights": []})))
        reject("rights", "exceed grant", lambda: admit(sign({"rights": ["console", "network"]})))
        assert admit(sign({"rights": ["console"]})).rights == ("console",)
        reject("service associations", "only apps", lambda: sign({"associations": ["txt"]}))
        reject("repeated right", "duplicate requested rights", lambda: sign({"rights": ["console"] * 2}))
        reject("bad path", "resource path", lambda: package.pack(raw, manifest, {"../item": b""}))
        reject("resource collision", "parent directory", lambda: package.pack(
            raw, manifest, {"a": b"", "a/b": b""}))
        reject("resource count", "resource map", lambda: package.pack(
            raw, manifest, {str(i): b"" for i in range(129)}))
        duplicate = Path(tmp) / "duplicate.json"
        duplicate.write_bytes(b'{"role":"app","role":"service"}')
        reject("duplicate field", "duplicate field", lambda: project.document(duplicate))
        bad = [(flip(signed, 4), "format", "expected TEZ2", -1),
               (flip(signed, 8), "length", "incorrect TEZ2 length", -1),
               (flip(signed, 36), "reserved", "reserved", -1),
               (flip(signed, -1), "signature", "invalid TEZ2 signature", -4),
               (flip(signed, -65), "code", "image digest mismatch", -6),
               (flip(upgraded, -65), "resource", "resource digest mismatch", -7)]
        for data, label, reason, _ in bad:
            reject(label, reason, lambda: admit(data))

        revoked = project.document(policy)
        revoked["revoked"] = [digest(pub)]
        variant = dest / "revoked.json"
        variant.write_bytes(canonical(revoked))
        with trusted_policy(variant) as check:
            reject("revoked", "revoked publisher", lambda: check(signed, **target))
        revoked["publishers"][0]["public"] = "../preview.public"
        variant.write_bytes(canonical(revoked))
        def bad_policy():
            with trusted_policy(variant):
                raise AssertionError("unsafe public key reference")
        reject("public key outside policy", "local public", bad_policy)
        variant.unlink()

        isolated = Path(tmp) / "copy"
        shutil.copytree(folder, isolated)
        (isolated / "os/abi.tn").write_bytes(b"// changed binding\n")
        reject("binding drift", "incompatible SDK binding", lambda: project.load(isolated, "0.1.39", 100))
        config = project.document(isolated / project.PROJECT)
        (isolated / project.PROJECT).write_bytes(canonical(dict(config, sdk="2.0.0")))
        reject("SDK drift", "incompatible sdk", lambda: project.load(isolated, "0.1.39", 100))

        # Both the SDK and the real kernel TEZ2 reader must honor the 32 MiB
        # limit, which includes framing, resource index and 64-byte signature.
        assert package.MAX_BYTES == 32 * 1024 * 1024
        base = package.pack(raw, manifest, {"content": b""})
        limit = package.MAX_BYTES - len(base) - 64
        reject("no signature headroom", "exceeds 32 MiB", oversized)
        maximum = package.preview_sign(package.pack(raw, manifest, {"content": bytes(limit)}),
                                       secrets / PUBLIC)
        assert len(maximum) == package.MAX_BYTES and admit(maximum).resources[0][1] == limit
        reject("over limit", "invalid TEZ2 size", lambda: admit(maximum + b"x"))
        exe = dest.parent / ("kernel.exe" if os.name == "nt" else "kernel")
        kernel_build(exe)
        cases = [(signed, "base", 0), (upgraded, "upgrade", 0), (unknown, "publisher", -3)]
        cases += [(data, name, status) for data, name, _, status in bad]
        cases += [(maximum, "32 MiB", 0), (maximum + b"x", "32 MiB + 1", -1)]
        path = Path(tmp) / "inputs"
        with path.open("wb") as out:
            for data, _, _ in cases:
                out.write(struct.pack("<I65s28sIIIQ", len(data), pub, app.encode(), 0, 1, 39, 100))
                out.write(data)
        lines = subprocess.check_output([exe, path], timeout=90).decode("ascii").splitlines()
        assert len(lines) == len(cases)
        report["kernel"] = {}
        for line, (data, name, expected) in zip(lines, cases):
            fields = line.split()
            assert int(fields[0]) == expected, (name, line)
            if not expected:
                info = admit(data)
                assert (fields[1], fields[3], fields[-2], fields[-1]) == (
                    info.identity, info.version, info.publisher, info.image_sha256)
            report["kernel"][name] = expected
        report["max_bytes"] = len(maximum)
        print("PASS", len(report["rejected"]), "rejections,", len(cases), "kernel checks")


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tezzc", type=Path, required=True)
    cli.add_argument("--guest", type=Path, default=OS / "build/tezx-n10/sdk/bin/sdk.iso")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    sdk = out / "sdk"
    stage(sdk, args.tezzc.resolve(strict=True), args.guest.resolve(strict=True))
    sys.path.insert(0, str(sdk / "tools"))
    report = dict(passed=False, compiler=digest(args.tezzc.read_bytes()),
                  vm=digest(args.guest.read_bytes()), examples={}, rejected=[])
    try:
        build(sdk, out, report)
        report["passed"] = True
    finally:
        (out / "report.json").write_bytes(canonical(report))


if __name__ == "__main__":
    main()
