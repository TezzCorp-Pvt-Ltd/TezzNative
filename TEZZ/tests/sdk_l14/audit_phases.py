"""Check a pre-L15 evidence directory. No device or release approval is inferred."""
import argparse
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
TARGETS = {"x86_64", "linux", "tezzos-x86_64"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def audit(work):
    # Core, I/O and backend tests can precede the final painter build.
    final = work / "qualified"
    release = final / "publish"
    package = read(release / "report.json")
    kit = package["kit"]
    archive, = release.glob("*.zip")
    require(package["reproducible"] and package["original_intact"] and package["resolved"],
            "reproduction, project upgrade or source mapping failed")
    require(digest(archive.read_bytes()) == package["archive"], "archive digest")
    with ZipFile(archive) as z:
        inventory = z.read("TEZZOS-SDK/SHA256SUMS")
        require(digest(inventory) == package["inventory"], "inventory digest")
        for line in inventory.decode().splitlines():
            expected, name = line.split("  ", 1)
            require(digest(z.read("TEZZOS-SDK/" + name)) == expected, name)
        for name in ("core.tn", "core/messages.tn", "core/state.tn", "gui.tn", "gui/kitpaint.tn"):
            source = (ROOT / "TEZZ/lib" / name).read_bytes()
            require(z.read("TEZZOS-SDK/lib/" + name) == source, "rebuild SDK for " + name)
        for item, name in (("compiler", "tezzc.exe"), ("runtime", "tnrt.dll"), ("guest", "sdk.iso")):
            require(digest(z.read("TEZZOS-SDK/bin/" + name)) == kit[item], name)
    moved = read(release / "independent.json")
    require(moved["archive"] == package["archive"] and len(moved["roots"]) == 2, "relocation")
    for install in moved["roots"]:
        require(install["inventory"] == package["inventory"] and install["compiler"] == kit["compiler"]
                and install["guest"] == "Playing" and install["native_exit"] == 0, "relocated execution")
        for key in ("build", "image", "draft"):
            require(install[key] and install[key] == moved["roots"][0][key], "relocated " + key)

    result = dict(kit=kit, archive=package["archive"], inventory=package["inventory"],
                  relocations=2, suites={})
    data = {}
    for name in ("abi", "passes", "t3", "t4", "host", "t5", "t7", "text", "backend"):
        base = final if name in ("abi", "t4", "host", "text", "t7") else work
        path = base / name / "report.json"
        row = data[name] = read(path)
        require(row["compiler"] == kit["compiler"], name + " compiler")
        if name != "backend":
            require(row["passed"] and not row.get("failures"), name)
        info = result["suites"][name] = {"report_sha256": digest(path.read_bytes())}
        if name in ("host", "text"):
            require(row["runtime"] == kit["runtime"] and row["runs"], name + " runtime")
            info["runs"] = len(row["runs"])
        if name in ("t3", "t4", "t5", "t7"):
            require(row["vm"] == kit["guest"] and row["guest"], name + " guest")
            info["guest"] = len(row["guest"]) + len(row.get("tasks", {}))
        if name in ("host", "t4"):
            # T4 records one diagnostic per source after both modes reject it.
            info["rejected"] = row["rejections"] if name == "host" else 2 * len(row["rejections"])
            require(info["rejected"] > 0, name + " missing negative cases")
        if name in ("host", "text", "backend"):
            continue
        targets = row["targets"]
        require(set(targets) == TARGETS and targets["linux"], name + " targets")
        count = 0
        for target, cases in targets.items():
            require(cases.keys() == targets["linux"].keys(), name + " case mismatch")
            for case, record in cases.items():
                require(record["input_sha256"] == targets["linux"][case]["input_sha256"], case)
                require({"none", "default", "all"} <= record["modes"].keys(), case)
                if name == "passes":
                    require(set("fold promote copy gvn dce licm inline".split()) <= record["modes"].keys(), case)
                for mode in record["modes"].values():
                    require("failure" not in mode, case)
                    count += 1
        require(count == row["checks"], name + " check count")
        info["checks"] = count

    abi = data["abi"]["targets"]["linux"]
    for relative in ("generics/trait_defaults_import_bad", "libraries/reactive_owners",
                     "libraries/local_messages", "libraries/kit_controls", "libraries/kit_damage"):
        src = ROOT / "TEZZ/tests/regression" / (relative + ".tn")
        body = src.read_text(encoding="utf8")
        record = abi[src.stem]
        require(record["input_sha256"] == digest(body.encode()), "stale " + relative)
        if src.stem.endswith("_bad"):
            line = next(i for i, text in enumerate(body.splitlines(), 1) if "defaults.adjusted" in text)
            require(f"input.tn:{line}:" in record["diagnostic"] and "Temperature" in record["diagnostic"],
                    "imported constraint diagnostic")
    for task in ("file_session", "editor_session", "media_session", "task_snapshot", "kit_controls",
                 "reactive_owners", "local_messages", "kit_damage", "glass_scene", "component_gallery"):
        for mode in ("default", "combined"):
            require(data["t4"]["tasks"][task + "/" + mode]["exit"] == 0, task)
    require(any(x["program"] == "group_parallel" and x["workers"] > 1 and x["exit"] == 0
                for x in data["host"]["runs"]), "missing parallel rendezvous")
    require("portable_transaction/combined" in data["t3"]["guest"], "allocation fault injection")
    require("streams_durability/combined" in data["t5"]["guest"], "stream durability")
    require("session_windows/combined" in data["t7"]["guest"], "multiwindow provider")
    perf = data["backend"]
    require(perf["trials"] >= 3, "insufficient backend trials")
    samples = result["backend"] = {}
    for case in ("scalar", "registers", "stream_scalar", "stream_vector"):
        exp = perf["experiments"][case]
        sample = samples[case] = {k: exp[k] for k in ("rx_bytes", "stores", "reloads", "expected")}
        for key in ("compile_ns", "run_ns"):
            require(len(exp[key]) == perf["trials"] and min(exp[key]) > 0, case)
            sample[key] = median(exp[key])
    for left, right in (("scalar", "registers"), ("stream_scalar", "stream_vector")):
        require(samples[left]["expected"] == samples[right]["expected"], left)
    windows = result["windows_key_to_ack"] = {}
    for name in ("retained", "gdi", "full"):
        measurements = []
        for trial in range(1, 4):
            row = read(final / f"{name}-{trial}.json")
            require(row["runtime_sha256"] == kit["runtime"] and row["logical_size"] == [1366, 768], name)
            require(row["damage"] == ("full" if name == "full" else "button"), name)
            require(row["request"] == ("gdi" if name == "gdi" else "hardware"), name)
            require(row["modes"] == ([0] if name == "gdi" else [1]), name + " provider changed")
            require(row["warmups"] == 4 and len(row["samples"]) == 28, name + " samples")
            column = row["columns"].index("key_to_ack_ns")
            measurements.extend(item[column] for item in row["samples"][row["warmups"]:])
        ordered = sorted(measurements)
        require(ordered[0] > 0, name + " invalid timer")
        windows[name] = dict(samples=len(ordered), median_ns=median(ordered),
                             p95_ns=ordered[ceil(.95*len(ordered))-1], peak_ns=ordered[-1], raw_ns=measurements)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    print(json.dumps(audit(parser.parse_args().work), indent=2))
