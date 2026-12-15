#!/usr/bin/env python3
"""Offline research projection of closed schema-v3 data for Guidance.

All rows of the three consumer tables are copied, not just matching pins.
Not an analyser DB, production generation, provenance repair or publication.
"""
import argparse
from contextlib import closing
import itertools
import json
from pathlib import Path
import sqlite3
import time

from verify_real_sidecar import digest, stamp, readonly

TABLES = {
    "feature_models": (
        ("model_key", "preprocessing_version", "aggregation", "classes_json",
         "validated_against_essentia"),
        ("model_key",),
        ("TEXT", "TEXT", "TEXT", "TEXT", "INTEGER")),
    "feature_tracks": (
        ("track_file", "model_id", "capability", "model_key", "audio_sha256",
         "scores_f32_le"),
        ("track_file", "model_id"),
        ("TEXT", "TEXT", "TEXT", "TEXT", "TEXT", "BLOB")),
    "feature_track_state": (
        ("track_file", "model_id", "model_key", "file_size"),
        ("track_file", "model_id"),
        ("TEXT", "TEXT", "TEXT", "INTEGER")),
}


def ordered_rows(conn, table, columns, keys):
    return conn.execute(
        "SELECT " + ",".join(columns) + " FROM " + table +
        " ORDER BY " + ",".join(k + " COLLATE BINARY" for k in keys))


def equal_row(a, b):
    return (a is not None and b is not None and len(a) == len(b)
            and all(type(x) is type(y) and x == y for x, y in zip(a, b)))


def project(source, workspace):
    source = Path(source).absolute()
    workspace = Path(workspace).absolute()
    if source.is_symlink() or workspace.exists() or workspace.is_symlink():
        raise ValueError("closed regular input and new workspace required")
    before = stamp(source)
    original_sha = digest(source)
    started = time.perf_counter()
    # A new owner-controlled workspace; no overwrite, no auto-publication.
    workspace.mkdir(mode=0o700, exist_ok=False)
    destination = workspace / "guidance-projection.sqlite"
    with destination.open("xb"):
        pass
    with closing(readonly(source)) as src, closing(sqlite3.connect(destination)) as dst:
        if src.execute("PRAGMA user_version").fetchone()[0] != 3:
            raise ValueError("schema v3 required")
        if src.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("source quick_check failed")
        dst.execute("PRAGMA journal_mode=DELETE")
        dst.execute("PRAGMA page_size=4096")
        dst.execute("PRAGMA user_version=3")
        counts = {}
        for table, (columns, keys, types) in TABLES.items():
            kind = src.execute(
                "SELECT type FROM sqlite_master WHERE name=? COLLATE BINARY",
                (table,)).fetchall()
            if kind != [("table",)]:
                raise ValueError("required source table missing")
            # No normalization, pin filtering, invalid-row removal or
            # reconstruction. Duplicate/null primary keys fail on insert.
            schema = ",".join(c+" "+t for c,t in zip(columns,types))
            dst.execute("CREATE TABLE "+table+"("+schema+
                        ",PRIMARY KEY("+",".join(keys)+")) WITHOUT ROWID")
            dst.executemany("INSERT INTO "+table+" VALUES ("+
                            ",".join("?" for _ in columns)+")",
                            ordered_rows(src,table,columns,keys))
        dst.commit()
        if dst.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("projection quick_check failed")
        for table,(columns,keys,_) in TABLES.items():
            n=0
            for old,new in itertools.zip_longest(
                    ordered_rows(src,table,columns,keys),
                    ordered_rows(dst,table,columns,keys)):
                if not equal_row(old,new):
                    raise ValueError("consumer row or SQLite value type changed")
                n+=1
            counts[table]=n
    if stamp(source)!=before or digest(source)!=original_sha or stamp(source)!=before:
        raise ValueError("source changed during projection")
    size = stamp(destination)[2]
    projected_sha = digest(destination)
    destination.chmod(0o400)
    result = {
        "schema":"essentia-guidance-projection-research-v1","status":"PASS",
        "source_bytes":before[2],"projection_bytes":size,
        "source_sha256":original_sha,"projection_sha256":projected_sha,
        "retained_fraction":size/before[2],
        "rows_verified":counts,"all_consumer_rows_and_types_equal":True,
        "source_unchanged":True,"all_model_keys_retained":True,
        "native_signal_parity_verified":False,"actual_host_parity_verified":False,
        "production_generation":False,
        "elapsed_seconds":round(time.perf_counter()-started,3),
    }
    (workspace/"projection-report.json").write_text(
        json.dumps(result,indent=2)+"\n",encoding="utf-8")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--closed-snapshot-opt-in",action="store_true")
    args=p.parse_args()
    if not args.closed_snapshot_opt_in:
        p.error("explicit closed, owner-controlled source required")
    try:
        report=project(args.db,args.workspace)
    except (OSError,ValueError,sqlite3.Error) as exc:
        # A partial output is private, not qualified; no PASS report.
        raise SystemExit("Projection failed: "+type(exc).__name__) from None
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
