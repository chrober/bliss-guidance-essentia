#!/usr/bin/env python3
"""Synthetic release-only timing experiment; never opens a user database."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import sqlite3
import struct
import subprocess
import threading
import time
from contextlib import closing

TRACKS = 65136
CANDIDATES = 401
REPEATS = 5
HEADS = (("genre", "genre", 87), ("moodtheme", "mood_theme", 56))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def elapsed(start):
    return round((time.perf_counter_ns() - start) / 1e6, 3)


def fixture(root):
    dbpath = root / "features.sqlite"
    with closing(sqlite3.connect(dbpath)) as db:
        db.executescript("""PRAGMA user_version=3;
            CREATE TABLE feature_models(model_key TEXT PRIMARY KEY,preprocessing_version TEXT,
                aggregation TEXT,classes_json TEXT,validated_against_essentia INTEGER);
            CREATE TABLE feature_tracks(track_file TEXT,model_id TEXT,capability TEXT,
                audio_sha256 TEXT,model_key TEXT,scores_f32_le BLOB,PRIMARY KEY(track_file,model_id));
            CREATE TABLE feature_track_state(track_file TEXT,model_id TEXT,file_size INTEGER,
                model_key TEXT,PRIMARY KEY(track_file,model_id));""")
        for model, capability, n in HEADS:
            pin = model + "-timing-pin"
            db.execute("INSERT INTO feature_models VALUES(?,?,?,?,0)",
                       (pin, "pre", "mean", json.dumps([f"label-{i}" for i in range(n)])))
            up = [i/100 for i in range(n)]
            blobs = [struct.pack("<"+"f"*n, *v) for v in (up, [1-x for x in up])]
            db.executemany("INSERT INTO feature_tracks VALUES(?,?,?,?,?,?)",
                           ((f"synthetic/track-{i:05d}.mp3", model, capability,
                             "a"*64, pin, blobs[i%2 if model=="moodtheme" else 0])
                            for i in range(TRACKS)))
            db.executemany("INSERT INTO feature_track_state VALUES(?,?,?,?)",
                           ((f"synthetic/track-{i:05d}.mp3", model, 100, pin)
                            for i in range(TRACKS)))
        db.commit()
        assert db.execute("SELECT count(*) FROM feature_tracks").fetchone()[0] == 2*TRACKS
        assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    dbpath.chmod(0o400)
    sha = digest(dbpath)
    resource = {"kind":"essentia-feature-sqlite-v3","path":str(dbpath),"access":"read_only",
                "consistency":{"kind":"snapshot","generation":"sha256:"+sha}}
    (root/"resource.json").write_text(json.dumps(resource),encoding="utf-8")
    return dbpath, sha, resource


def requests(root, resource, anchors):
    key = lambda i: f"synthetic/track-{i:05d}.mp3"
    ident = lambda i: f"track-{i}"
    # Even anchor indices: all anchors have identical positive profiles.
    seeds = [2*i for i in range(anchors)]
    candidates = list(range(64, 64+CANDIDATES))
    job = "synthetic-phase-timing"
    artifact = root / f"identities-{anchors}.json"
    artifact.write_text(json.dumps({"schema":"essentia-exact-track-keys-v1",
        "schema_version":1,"job_id":job,"tracks":[{"track_id":ident(i),
        "track_file":key(i),"allowed_models":["genre","moodtheme"]} for i in seeds+candidates]}),
        encoding="utf-8")
    artifact.chmod(0o400)
    describe = {"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3",
        "supported_scopes":["global"],"supported_host_policies":["bounded_influence"],
        "preparation_capabilities":["bounded_score_batches_v1"]}
    prepare = {"type":"prepare","spi_version":3,"job_id":job,
        "options":{"experimental_guidance_opt_in":True,"experimental_preview_opt_in":True,
            "large_snapshot_opt_in":True,"verified_head_coverage_opt_in":True,
            "genre_model_key":"genre-timing-pin","moodtheme_model_key":"moodtheme-timing-pin"},
        "resources":[resource],"artifacts":[{"kind":"essentia-exact-track-keys-v1",
            "path":str(artifact),"sha256":digest(artifact)}],
        "anchors":[{"anchor_id":ident(i),"candidate_id":ident(i),"database_file":key(i)} for i in seeds],
        "selected_channels":[{"channel":c,"policy":"bounded_influence","weight":0.0}
            for c in ("essentia_genre","essentia_mood")]}
    batches = [candidates[i:i+200] for i in range(0,len(candidates),200)]
    scores = [{"type":"score","spi_version":3,"request_id":f"batch-{b}",
        "context":{"scope":"global","context_track_ids":[ident(i) for i in seeds]},
        "candidates":[{"candidate_id":ident(i),"database_file":key(i)} for i in batch]}
        for b,batch in enumerate(batches)]
    return describe, prepare, scores, batches


def run(binary, request_set, verify_batch=None, process_env=None, process_argv=None):
    describe, prepare, scores, batches = request_set
    start = time.perf_counter_ns()
    argv=[str(binary)] if process_argv is None else process_argv
    proc = subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,env=process_env)
    # A bounded local child (native provider or SSH client). An SSH
    # failure is not proof of remote reap; remote staging is retained.
    watchdog = threading.Timer(30, proc.kill)
    watchdog.start()
    try:
        def exchange(request, kind):
            before = time.perf_counter_ns()
            proc.stdin.write(json.dumps(request,separators=(",",":")).encode()+b"\n")
            proc.stdin.flush()
            line = proc.stdout.readline(4*1024*1024+1)
            duration = elapsed(before)
            if not line.endswith(b"\n") or len(line)>4*1024*1024:
                raise RuntimeError("native response missing or exceeds bound")
            reply = json.loads(line)
            if reply.get("type")!=kind or reply.get("provider_id")!="essentia-guidance":
                raise RuntimeError("unexpected native phase response: "+str(reply.get("code")))
            return reply,duration
        manifest,describe_ms=exchange(describe,"manifest")
        assert manifest["max_candidates_per_score"]==200
        assert all("bounded_score_batches_v1" in c["required_capabilities"] for c in manifest["channels"])
        _,prepare_ms=exchange(prepare,"prepared")
        score_ms=[]
        for request,batch in zip(scores,batches):
            reply,ms=exchange(request,"scores")
            assert reply["request_id"]==request["request_id"]
            if verify_batch is not None:
                verify_batch(reply,batch)
            else:
                expected={(f"track-{i}",c):(-1 if c=="essentia_mood" and i%2 else 1)
                          for i in batch for c in ("essentia_genre","essentia_mood")}
                for s in reply["signals"]:
                    value=expected.pop((s["candidate_id"],s["channel"]))
                    assert abs(s["score"]-value)<1e-10 and s["confidence"]==1 and s["scope"]=="global"
                assert not expected
            score_ms.append(ms)
        _,close_ms=exchange({"type":"close","spi_version":3},"closed")
        proc.stdin.close()
        before=time.perf_counter_ns()
        assert proc.wait(timeout=5)==0
        reap_ms=elapsed(before)
        assert not proc.stderr.read() and not proc.stdout.read()
        return {"describe_ms":describe_ms,"prepare_ms":prepare_ms,"score_batch_ms":score_ms,
                "close_ms":close_ms,"reap_ms":reap_ms,"session_ms":elapsed(start)}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        watchdog.cancel()
        for stream in (proc.stdin,proc.stdout,proc.stderr):
            stream.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary",type=Path,required=True)
    parser.add_argument("--workspace",type=Path,required=True)
    args=parser.parse_args()
    binary=args.binary.resolve(strict=True)
    root=args.workspace.resolve()
    root.mkdir(mode=0o700,parents=False,exist_ok=False)
    db,sha,resource=fixture(root)
    groups=[]
    for anchors in (1,32):
        req=requests(root,resource,anchors)
        samples=[run(binary,req) for _ in range(REPEATS)]
        groups.append({"anchors":anchors,"candidates":CANDIDATES,"batches":[200,200,1],
                       "samples":samples})
    assert digest(db)==sha
    report={"schema":"essentia-synthetic-phase-timing-v1","status":"PASS",
            "feature_tracks":TRACKS,"feature_heads":2*TRACKS,"generation_bytes":db.stat().st_size,
            "runner_machine":platform.machine(),"runner_kernel":platform.release(),
            "generation_sha256":sha,
            "repeats_per_group":REPEATS,"cache_policy":"warm_or_unspecified_no_eviction",
            "native_executable_sha256":digest(binary),"all_802_signals_per_session_verified":True,
            "source_unchanged":True,"actual_audio_or_pi":False,"groups":groups}
    (root/"timings.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
