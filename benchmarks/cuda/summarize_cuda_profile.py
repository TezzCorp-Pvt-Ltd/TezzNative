"""Summarize a full-process Nsight Systems CUDA trace exported as SQLite."""

import argparse
import json
from contextlib import closing
from pathlib import Path
import sqlite3


def device_allocations(db):
    # Dynamic device and array allocations are the two kinds in the device
    # allocation graph. The trace lists static and managed memory separately.
    events = db.execute("""
        SELECT globalPid, deviceId, contextId, address, bytes, operation.label
        FROM CUDA_GPU_MEMORY_USAGE_EVENTS AS event
        JOIN ENUM_CUDA_MEM_KIND AS kind ON kind.id = event.memKind
        JOIN ENUM_CUDA_DEV_MEM_EVENT_OPER AS operation ON operation.id = event.memoryOperationType
        WHERE kind.label IN ('Device', 'Array')
        ORDER BY start, event.rowid
    """)
    groups = {}
    live = {}
    for pid, device, context, address, size, operation in events:
        key = pid, device, context, address
        totals = groups.setdefault((pid, device), {
            "trace_process_id": pid,
            "device": device,
            "peak_live_bytes": 0,
            "end_live_bytes": 0,
            "allocations": 0,
            "frees": 0,
            "allocated_bytes_total": 0,
        })
        if operation == "Allocation":
            if key in live:
                raise ValueError("duplicate live allocation in the CUDA trace")
            live[key] = size
            totals["allocations"] += 1
            totals["allocated_bytes_total"] += size
            totals["end_live_bytes"] += size
            totals["peak_live_bytes"] = max(totals["peak_live_bytes"], totals["end_live_bytes"])
        elif operation == "Deallocation":
            if key not in live:
                raise ValueError("CUDA trace started after an allocation was made")
            totals["frees"] += 1
            totals["end_live_bytes"] -= live.pop(key)
        else:
            raise ValueError(f"unknown CUDA memory operation {operation}")
    if not groups:
        raise ValueError("CUDA device memory allocation events are missing")
    return list(groups.values())


def summarize(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        exporter = dict(db.execute("""
            SELECT name, value FROM META_DATA_EXPORT
            WHERE name IN ('EXPORT_PRODUCT_VERSION', 'EXPORT_SCHEMA_VERSION', 'EXPORT_PLATFORM', 'EXPORT_ARCH')
        """))
        allocations = device_allocations(db)
        kernels = db.execute("""
            SELECT value AS name, COUNT(*) AS calls, SUM(end - start) AS total_ns
            FROM CUPTI_ACTIVITY_KIND_KERNEL
            JOIN StringIds ON id = shortName
            GROUP BY value ORDER BY total_ns DESC, name
        """).fetchall()
        runtime = db.execute("""
            SELECT value AS name, COUNT(*) AS calls, SUM(end - start) AS total_ns
            FROM CUPTI_ACTIVITY_KIND_RUNTIME
            JOIN StringIds ON id = nameId
            GROUP BY value ORDER BY total_ns DESC, name
        """).fetchall()
        has_memcpy = db.execute("""
            SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'CUPTI_ACTIVITY_KIND_MEMCPY'
        """).fetchone()
        transfers = db.execute("""
            SELECT label AS direction, COUNT(*) AS events, SUM(bytes) AS bytes, SUM(end - start) AS total_ns
            FROM CUPTI_ACTIVITY_KIND_MEMCPY
            JOIN ENUM_CUDA_MEMCPY_OPER ON id = copyKind
            GROUP BY label ORDER BY bytes DESC, direction
        """).fetchall() if has_memcpy else []
    return {
        "exporter": exporter,
        "device_allocations": allocations,
        "kernel_calls": sum(row["calls"] for row in kernels),
        "kernel_total_ns": sum(row["total_ns"] for row in kernels),
        "kernels": [dict(row) for row in kernels],
        "runtime_calls": [dict(row) for row in runtime],
        "transfers": [dict(row) for row in transfers],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        report = summarize(args.trace)
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Could not summarize {args.trace}: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
