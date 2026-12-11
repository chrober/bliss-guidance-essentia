#!/usr/bin/env python3
"""Offline native SPI v3 conformance smoke on a closed local scanner sidecar.

No audio, player, live LMS objects, listening or normalization research.
The fixture is a test-only trusted caller, not a provider factory/runtime.
Never point this at an active scan database.
"""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import struct
import subprocess
import tempfile
import time

HEADS = {"genre": ("essentia_genre", "genre", 87),
         "moodtheme": ("essentia_mood", "mood_theme", 56)}
LIMIT = 2 * 1024**3


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stamp(path):
    for suffix in ("-wal", "-shm", "-journal"):
        companion = Path(str(path) + suffix)
        if companion.exists() or companion.is_symlink():
            raise ValueError("closed standalone SQLite snapshots required")
    st = path.stat()
    if not path.is_file() or st.st_size <= 0 or st.st_size > LIMIT:
        raise ValueError("snapshot size/type outside supported bound")
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def closed_copy(source, destination):
    before = stamp(source)
    expected = digest(source)
    shutil.copyfile(source, destination)
    if stamp(source) != before or digest(destination) != expected:
        raise ValueError("source changed or snapshot copy mismatch")
    if stamp(source) != before:
        raise ValueError("source changed during verification")
    return before, expected


def readonly(path):
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    return db


def safe_key(key):
    return (isinstance(key, str) and 0 < len(key.encode("utf-8")) <= 4096
            and "\\" not in key and "\0" not in key and ":" not in key
            and not key.endswith("/") and all(part not in ("", ".", "..")
                                             for part in key.split("/")))


def unit_vector(raw, n):
    if not isinstance(raw, bytes) or len(raw) != 4*n:
        return None
    values = struct.unpack("<" + "f"*n, raw)
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in values):
        return None
    mean = sum(values)/n
    centered = [x-mean for x in values]
    norm2 = sum(x*x for x in centered)
    if norm2/n <= 1e-10 or norm2 <= 1e-12:
        return None
    norm = math.sqrt(norm2)
    return tuple(x/norm for x in centered)


def select_cohort(bliss, db, pins, preview, limit):
    if db.execute("PRAGMA user_version").fetchone()[0] != 3:
        raise ValueError("scanner schema v3 required")
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("sidecar integrity check failed")
    counts = Counter(k for (k,) in bliss.execute(
        "SELECT File FROM TracksV2 WHERE Ignore IS NOT 1"))
    eligible = {k for k, n in counts.items() if n == 1 and safe_key(k)}
    # Stable, identity-independent selection from exact keys, not score ranking.
    order = lambda k: (hashlib.sha256(("guidance-smoke-v1\0"+k).encode()).digest(), k)
    valid = {}
    for model, (_, capability, n) in HEADS.items():
        pin = pins[model]
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", pin):
            raise ValueError("invalid explicit model fingerprint")
        meta = db.execute("""SELECT preprocessing_version,aggregation,classes_json,
            validated_against_essentia FROM feature_models WHERE model_key=? COLLATE BINARY""",
                          (pin,)).fetchall()
        if len(meta) != 1:
            raise ValueError("model pin not unique")
        preprocessing, aggregation, classes, validated = meta[0]
        labels = json.loads(classes)
        if (not preprocessing or not aggregation or validated not in (0,1)
                or (validated == 0 and not preview)
                or not isinstance(labels, list) or len(labels) != n
                or any(not isinstance(x,str) or not x for x in labels)
                or len(set(labels)) != n):
            raise ValueError("unusable model metadata or missing preview opt-in")
        # First acquire matching keys only. Decode actual vectors just for bounded cohort below.
        rows = db.execute("""SELECT t.track_file,t.audio_sha256
            FROM feature_tracks t JOIN feature_track_state st
            ON t.track_file=st.track_file COLLATE BINARY AND t.model_id=st.model_id COLLATE BINARY
            WHERE t.model_id=? COLLATE BINARY AND t.capability=? AND t.model_key=? COLLATE BINARY
            AND st.model_key=t.model_key AND st.file_size>0
            AND typeof(t.scores_f32_le)='blob' AND length(t.scores_f32_le)=?""",
                          (model, capability, pin, 4*n))
        found = {}
        duplicate = set()
        for key, sha in rows:
            if key not in eligible or not isinstance(sha,str) or not re.fullmatch("[a-f0-9]{64}",sha):
                continue
            if key in found:
                duplicate.add(key)
            found[key] = sha
        valid[model] = {k:v for k,v in found.items() if k not in duplicate}
    shared = set(valid["genre"]) & set(valid["moodtheme"])
    conflicts = {k for k in shared if valid["genre"][k] != valid["moodtheme"][k]}
    both = sorted(shared-conflicts, key=order)
    # A full, known-coherent dual-head cohort first; add actual partial/unanalysed keys if present.
    if len(both) < 3:
        raise ValueError("need at least three eligible dual-head records")
    complete = both[:limit+2]
    chosen = complete[:2]
    candidates = complete[2:2+max(1,limit-2)]
    remaining = eligible-set(chosen)-set(candidates)
    partial = sorted((set(valid["genre"]) ^ set(valid["moodtheme"])) & remaining, key=order)
    absent = sorted(remaining-set(valid["genre"])-set(valid["moodtheme"]), key=order)
    for pool in (partial, absent):
        if pool and len(candidates)<limit:
            candidates.append(pool[0])
    candidates.extend(k for k in complete[2:] if k not in candidates and len(candidates)<limit)
    vectors = {}
    allowed = {}
    for key in chosen+candidates:
        allowed[key] = []
        for model, (_, _, n) in HEADS.items():
            if key in conflicts or key not in valid[model]:
                continue
            row = db.execute("""SELECT scores_f32_le FROM feature_tracks
                WHERE track_file=? COLLATE BINARY AND model_id=? COLLATE BINARY
                AND model_key=? COLLATE BINARY""", (key, model, pins[model])).fetchall()
            vec = unit_vector(row[0][0], n) if len(row)==1 else None
            if vec is not None:
                vectors[key,model] = vec
                allowed[key].append(model)
    if any(len(allowed[k])!=2 for k in chosen):
        raise ValueError("selected anchor vector unusable; no arbitrary substitution")
    return chosen, candidates, allowed, vectors


def expect(anchors, candidates, allowed, vectors, ids):
    result = {}
    for key in candidates:
        for model in allowed[key]:
            pairs = []
            for anchor in anchors:
                if model in allowed[anchor]:
                    x, y = vectors[anchor,model], vectors[key,model]
                    pairs.append(max(-1.,min(1.,sum(a*b for a,b in zip(x,y)))))
            if pairs:
                result[ids[key], HEADS[model][0]] = sum(pairs)/len(pairs), len(pairs)/len(anchors)
    return result


def signals(reply, expected):
    if reply.get("type")!="scores" or reply.get("provider_id")!="essentia-guidance":
        raise ValueError("native scoring failed")
    actual = {}
    for s in reply["signals"]:
        key = s["candidate_id"],s["channel"]
        if key in actual or key not in expected or s.get("scope")!="global":
            raise ValueError("unexpected/duplicate native signal")
        g,c = s["score"],s["confidence"]
        e,ec = expected[key]
        if not math.isfinite(g) or not -1<=g<=1 or abs(g-e)>1e-10 or c!=ec:
            raise ValueError("native geometry/confidence mismatch")
        actual[key] = g,c
    if any(key not in actual and abs(g)>1e-10 for key,(g,c) in expected.items()):
        raise ValueError("expected nonzero signal missing")
    return actual


def smoke(binary, sidecar, bliss, pins, preview, limit, workdir):
    sidecar,bliss,binary = (p.resolve(strict=True) for p in (sidecar,bliss,binary))
    if sidecar.samefile(bliss):
        raise ValueError("input databases must be distinct")
    with tempfile.TemporaryDirectory(prefix="essentia-real-smoke-", dir=workdir) as tmp:
        tmp=Path(tmp)
        feature_copy,bliss_copy=tmp/"features.sqlite",tmp/"bliss.sqlite"
        fs0,fh=closed_copy(sidecar,feature_copy)
        bs0,bh=closed_copy(bliss,bliss_copy)
        with closing(readonly(bliss_copy)) as b, closing(readonly(feature_copy)) as db:
            anchors,candidates,allowed,vectors=select_cohort(b,db,pins,preview,limit)
        ids={k:"track-"+str(i) for i,k in enumerate(anchors+candidates)}
        job="offline-real-sidecar-smoke"
        artifact=tmp/"identities.json"
        artifact.write_bytes(json.dumps({"schema":"essentia-exact-track-keys-v1",
            "schema_version":1,"job_id":job,"tracks":[{"track_id":ids[k],
            "track_file":k,"allowed_models":allowed[k]} for k in anchors+candidates]},
            ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        options={"experimental_guidance_opt_in":True,"experimental_preview_opt_in":preview,
                 "large_snapshot_opt_in":True,"verified_head_coverage_opt_in":True,
                 **{m+"_model_key":v for m,v in pins.items()}}
        describe={"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3",
                  "supported_scopes":["global"],"supported_host_policies":["bounded_influence"],
                  "preparation_capabilities":[]}
        prepare={"type":"prepare","spi_version":3,"job_id":job,"options":options,
            "artifacts":[{"kind":"essentia-exact-track-keys-v1","path":str(artifact),
                          "sha256":digest(artifact)}],
            "resources":[{"kind":"essentia-feature-sqlite-v3","path":str(feature_copy),
                          "access":"read_only","consistency":{"kind":"snapshot","generation":"sha256:"+fh}}],
            "anchors":[{"anchor_id":ids[k],"candidate_id":ids[k],"database_file":k} for k in anchors],
            "selected_channels":[{"channel":channel,"policy":"bounded_influence","weight":0.2}
                                 for channel,_,_ in HEADS.values()]}
        def score(name, keys, seeds):
            return {"type":"score","spi_version":3,"request_id":name,
                "context":{"scope":"global","context_track_ids":[ids[k] for k in seeds]},
                "candidates":[{"candidate_id":ids[k],"database_file":k} for k in keys]}
        queries=[(candidates,anchors),(list(reversed(candidates)),anchors),
                 (candidates,anchors[:1])]+[([k],anchors) for k in candidates]
        requests=[describe,prepare]+[score("q"+str(i),c,a) for i,(c,a) in enumerate(queries)]+[
            {"type":"close","spi_version":3}]
        start=time.monotonic()
        result=subprocess.run([str(binary)],input="".join(json.dumps(r,ensure_ascii=False)+"\n" for r in requests).encode(),
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=False)
        elapsed=time.monotonic()-start
        if result.returncode or result.stderr:
            raise ValueError("native process failed or emitted stderr (private output withheld)")
        replies=[json.loads(line) for line in result.stdout.splitlines()]
        if (len(replies)!=len(requests) or replies[0].get("spi_version")!=3
                or replies[1].get("type")!="prepared" or replies[-1].get("type")!="closed"):
            raise ValueError("incomplete native v3 lifecycle")
        maps=[]
        for i,((c,a),reply) in enumerate(zip(queries,replies[2:-1])):
            if reply.get("request_id")!="q"+str(i):
                raise ValueError("request correlation mismatch")
            maps.append(signals(reply,expect(a,c,allowed,vectors,ids)))
        full=maps[0]
        if full!=maps[1] or full!={k:v for m in maps[3:] for k,v in m.items()}:
            raise ValueError("batch/order/singleton score mismatch")
        counts=Counter(channel for _,channel in full)
        if any(not counts[ch] for ch,_,_ in HEADS.values()):
            raise ValueError("no nonzero signal for one selected head")
        if (digest(feature_copy)!=fh or digest(bliss_copy)!=bh
                or stamp(sidecar)!=fs0 or stamp(bliss)!=bs0
                or digest(sidecar)!=fh or digest(bliss)!=bh):
            raise ValueError("input or private snapshot changed")
        return {"schema":"essentia-native-real-sidecar-smoke-v1",
                "status":"PASS","anchors":len(anchors),"candidates":len(candidates),
                "score_requests":len(queries),"emitted_signals":dict(counts),
                "complete_candidate_heads":sum(len(allowed[k])==2 for k in candidates),
                "partial_candidate_heads":sum(len(allowed[k])==1 for k in candidates),
                "unavailable_candidate_heads":sum(not allowed[k] for k in candidates),
                "independent_geometry_and_confidence_match":True,
                "batch_order_singleton_invariance":True,"source_databases_unchanged":True,
                "native_session_seconds":round(elapsed,3),"audio_bytes_verified":False,
                "actual_lms_track_objects":False,"catalog_generation_verified":False,
                "quality_validation":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("binary","db","bliss-db","workspace"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--genre-model-key",required=True)
    p.add_argument("--moodtheme-model-key",required=True)
    p.add_argument("--candidates",type=int,default=32,choices=range(3,201),metavar="3..200")
    p.add_argument("--experimental-preview-opt-in",action="store_true")
    p.add_argument("--closed-snapshot-opt-in",action="store_true")
    args=p.parse_args()
    if not args.closed_snapshot_opt_in:
        p.error("explicit closed, owner-controlled snapshots required; never use active scan DB")
    try:
        report=smoke(args.binary,args.db,args.bliss_db,
            {"genre":args.genre_model_key,"moodtheme":args.moodtheme_model_key},
            args.experimental_preview_opt_in,args.candidates,args.workspace.resolve(strict=True))
    except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError) as exc:
        # The report deliberately never includes user paths, keys or raw signals.
        raise SystemExit("Offline smoke failed: "+type(exc).__name__) from None
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
