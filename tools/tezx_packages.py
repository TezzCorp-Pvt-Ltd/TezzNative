"""Offline TEZ2 admission using the private SDK's verifier and trusted OS grants.

This tool never derives policy from the installer or runs the approved image.
Use a policy and public keys supplied independently by the target owner.
"""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Decision:
    identity: str
    version: str
    publisher: str
    owner: int
    role: str
    rights: tuple
    package_sha256: str
    image_sha256: str
    resources: tuple


@contextmanager
def trusted_policy(path):
    """Take one validated snapshot, including the public keys referenced by it."""
    from tezsdk import project
    from tezx_policy import render

    path = Path(path)
    document = project.document(path)
    grants = document.get("publishers")
    if not isinstance(grants, list) or not 1 <= len(grants) <= 32:
        raise ValueError("invalid publisher grants")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        keys = {}
        for grant in grants:
            name = grant.get("public") if isinstance(grant, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,126}", name):
                raise ValueError("expected a local public key filename")
            if name not in keys:
                # Use generated names in the snapshot, even on case-folding hosts.
                key = folder / f"publisher-{len(keys)}.public"
                key.write_bytes(project.read(path.parent / name, 256))
                keys[name] = key.name
            grant["public"] = keys[name]
        policy = folder / "policy.json"
        policy.write_text(json.dumps(document), encoding="utf-8")
        # Reuse the actual kernel grant generator's schema, rights, fixed URL,
        # UID, role, publisher and uniqueness checks.
        render(policy)
        table = {(g["uid"], g["id"]): g for g in grants}

        def authorize(data, *, identity, uid, os_version, os_build):
            from tezsdk import package

            if type(uid) is not int or not isinstance(identity, str) or (uid, identity) not in table:
                raise ValueError("no grant for this owner and application")
            grant = table[uid, identity]
            if os_version is None or os_build is None:
                raise ValueError("target version and build required")
            info = package.verify(data, folder / grant["public"], identity,
                                  os_version=os_version, os_build=os_build,
                                  revoked=document["revoked"])
            if info["signature_suite"] != 2:
                raise ValueError("preview publisher required")
            if info["role"] != grant["role"] or not set(info["rights"]) <= set(grant["rights"]):
                raise ValueError("role or rights exceed grant")
            if tuple(map(int, info["app_version"].split("."))) < tuple(map(int, grant["min_version"].split("."))):
                raise ValueError("application below policy floor")
            return Decision(identity, info["app_version"], info["publisher_key_id"], uid,
                            info["role"], tuple(info["rights"]), sha256(data).hexdigest(),
                            info["image_sha256"],
                            tuple((r["path"], r["length"], r["sha256"]) for r in info["resources"]))
        yield authorize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--os-version", required=True)
    parser.add_argument("--os-build", type=int, required=True)
    args = parser.parse_args()
    # Support the development tree and the same layout in a staged SDK.
    tools = Path(__file__).resolve().parent
    if not (tools / "tezsdk").is_dir():
        sys.path.insert(0, str(tools.parent / "TEZZ-OS/tools"))
    from tezsdk import project
    try:
        with trusted_policy(args.policy) as authorize:
            result = authorize(project.read(args.package), identity=args.identity, uid=args.uid,
                               os_version=args.os_version, os_build=args.os_build)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(vars(result), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
