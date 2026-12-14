#!/usr/bin/env python3
"""Read-only, offline phase timing on explicitly closed local database copies.

No audio analysis, live scanner database, LMS requests or player actions.
Optional SSH uses a fresh persistent remote workspace, with no Python on target.
The original native binary and database files are never modified.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import shlex
import sqlite3
import statistics
import subprocess
import tempfile
import time

import verify_real_sidecar as smoke
from benchmark_native_phases import run


def request_set(root, feature, sha, anchors, candidates, allowed, ids, pins, preview):
    job="offline-real-phase-timing"
    artifact=root/f"identities-{len(anchors)}.json"
    artifact.write_bytes(json.dumps({"schema":"essentia-exact-track-keys-v1",
        "schema_version":1,"job_id":job,"tracks":[{"track_id":ids[k],
        "track_file":k,"allowed_models":allowed[k]} for k in anchors+candidates]},
        ensure_ascii=False,separators=(",",":")).encode("utf-8"))
    if artifact.stat().st_size>4*1024*1024:
        raise ValueError("identity artifact exceeds native bound")
    artifact.chmod(0o400)
    describe={"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3",
        "supported_scopes":["global"],"supported_host_policies":["bounded_influence"],
        "preparation_capabilities":["bounded_score_batches_v1"]}
    prepare={"type":"prepare","spi_version":3,"job_id":job,
        "options":{"experimental_guidance_opt_in":True,"experimental_preview_opt_in":preview,
            "large_snapshot_opt_in":True,"verified_head_coverage_opt_in":True,
            **{m+"_model_key":v for m,v in pins.items()}},
        "resources":[{"kind":"essentia-feature-sqlite-v3","path":str(feature),
            "access":"read_only","consistency":{"kind":"snapshot","generation":"sha256:"+sha}}],
        "artifacts":[{"kind":"essentia-exact-track-keys-v1","path":str(artifact),
            "sha256":smoke.digest(artifact)}],
        "anchors":[{"anchor_id":ids[k],"candidate_id":ids[k],"database_file":k} for k in anchors],
        "selected_channels":[{"channel":c,"policy":"bounded_influence","weight":0.0}
            for c,_,_ in smoke.HEADS.values()]}
    batches=[candidates[i:i+200] for i in range(0,len(candidates),200)]
    scores=[{"type":"score","spi_version":3,"request_id":f"batch-{i}",
        "context":{"scope":"global","context_track_ids":[ids[k] for k in anchors]},
        "candidates":[{"candidate_id":ids[k],"database_file":k} for k in batch]}
        for i,batch in enumerate(batches)]
    return describe,prepare,scores,batches


def benchmark(binary,sidecar,bliss,pins,preview,limit,anchor_counts,repeats,workspace,transport=None):
    if (not 3<=limit<=401 or not 1<=repeats<=5 or not anchor_counts
            or len(anchor_counts)>4 or len(set(anchor_counts))!=len(anchor_counts)
            or any(not 1<=n<=32 for n in anchor_counts)):
        raise ValueError("invalid bounded benchmark configuration")
    sidecar,bliss,workspace=(Path(p).resolve(strict=True) for p in (sidecar,bliss,workspace))
    if sidecar.samefile(bliss):
        raise ValueError("distinct database inputs required")
    if transport is None:
        binary=Path(binary).resolve(strict=True)
        binary_sha=smoke.digest(binary)
    else:
        if str(binary)!=transport.binary:
            raise ValueError("remote binary mismatch")
        binary_sha=transport.binary_sha
    with tempfile.TemporaryDirectory(prefix="essentia-real-phase-",dir=workspace) as tmp:
        root=Path(tmp)
        f,b=root/"features.sqlite",root/"bliss.sqlite"
        start=time.perf_counter()
        fs,fh=smoke.closed_copy(sidecar,f)
        bs,bh=smoke.closed_copy(bliss,b)
        copy_ms=round((time.perf_counter()-start)*1000,3)
        f.chmod(0o400)
        b.chmod(0o400)
        start=time.perf_counter()
        with smoke.closing(smoke.readonly(b)) as bc, smoke.closing(smoke.readonly(f)) as sc:
            anchors,candidates,allowed,vectors=smoke.select_cohort(
                bc,sc,pins,preview,limit,anchor_count=max(anchor_counts))
        if len(anchors)!=max(anchor_counts) or len(candidates)!=limit:
            raise ValueError("insufficient exact cohort; choose explicit smaller bounds")
        ids={k:f"track-{i}" for i,k in enumerate(anchors+candidates)}
        reference_ms=round((time.perf_counter()-start)*1000,3)
        remote_argv=None
        remote_artifact_sha=None
        remote_machine=None
        remote_sha2=None
        remote_staging_ms=None
        if transport is not None:
            # One immutable artifact covers the full admitted candidate cohort
            # plus the largest anchor set; smaller requests use a subset of
            # those exact mappings. One transfer, no remote Bliss database.
            largest=request_set(root,f,fh,anchors,candidates,allowed,ids,pins,preview)
            artifact=Path(largest[1]["artifacts"][0]["path"])
            remote_artifact_sha=smoke.digest(artifact)
            start=time.perf_counter()
            transport.stage(f,artifact,fh,remote_artifact_sha)
            remote_staging_ms=round((time.perf_counter()-start)*1000,3)
            remote_machine=transport.ssh("uname -m").decode("ascii").strip()
            if remote_machine not in ("aarch64","armv7l","x86_64","i686"):
                raise ValueError("unrecognized remote architecture")
            # No additional runtime install; /proc/cpuinfo is read-only.
            # Report only the SHA2 flag, never host names or full CPU info.
            info=transport.ssh("cat /proc/cpuinfo").decode("utf-8",errors="replace")
            features=[line.split(":",1)[1].split() for line in info.splitlines()
                      if line.startswith("Features") and ":" in line]
            remote_sha2=all("sha2" in row for row in features) if features else None
            remote_argv=["ssh","-T",*transport.options,transport.target,
                         "exec "+shlex.quote(transport.binary)]
        groups=[]
        for count in anchor_counts:
            seeds=anchors[:count]
            if transport is None or count!=max(anchor_counts):
                req=request_set(root,f,fh,seeds,candidates,allowed,ids,pins,preview)
            else:
                req=largest
            if transport is not None:
                req[1]["resources"][0]["path"]=transport.feature
                req[1]["artifacts"][0]["path"]=transport.artifact
                req[1]["artifacts"][0]["sha256"]=remote_artifact_sha
            # Independent Python reference is computed outside timed sessions.
            expected={tuple(batch):smoke.expect(seeds,batch,allowed,vectors,ids)
                      for batch in req[3]}
            maps=[]
            samples=[]
            for _ in range(repeats):
                actual={}
                def verify(reply,batch):
                    scores=smoke.signals(reply,expected[tuple(batch)])
                    if actual.keys() & scores.keys():
                        raise ValueError("duplicate signal across score batches")
                    actual.update(scores)
                samples.append(run(binary,req,verify_batch=verify,process_argv=remote_argv))
                maps.append(actual)
            if any(m!=maps[0] for m in maps[1:]):
                raise ValueError("repeated same-platform score/confidence drift")
            counts=Counter(c for _,c in maps[0])
            if any(not counts[c] for c,_,_ in smoke.HEADS.values()):
                raise ValueError("no nonzero signal for one selected head")
            groups.append({"anchors":count,"candidates":len(candidates),
                "batches":[len(batch) for batch in req[3]],"emitted_signals":dict(counts),
                "samples":samples,
                "median_ms":{k:statistics.median(s[k] for s in samples)
                    for k in ("describe_ms","prepare_ms","close_ms","reap_ms","session_ms")},
                "median_score_batch_ms":[statistics.median(s["score_batch_ms"][i] for s in samples)
                    for i in range(len(req[3]))]})
        if transport is not None:
            transport.verify_after(fh,remote_artifact_sha)
        if (smoke.digest(f)!=fh or smoke.digest(b)!=bh or smoke.stamp(sidecar)!=fs
                or smoke.stamp(bliss)!=bs or smoke.digest(sidecar)!=fh
                or smoke.digest(bliss)!=bh
                or (transport is None and smoke.digest(binary)!=binary_sha)):
            raise ValueError("source, executable or private snapshot changed")
        return {"schema":"essentia-real-sidecar-phase-timing-v1","status":"PASS",
            "generation_bytes":f.stat().st_size,"generation_sha256":fh,
            "native_executable_sha256":binary_sha,
            "machine":remote_machine if transport is not None else platform.machine(),
            "timing_transport":"ssh_phase_roundtrip" if transport is not None else "local_native_jsonl",
            "native_only_phase_times":transport is None,
            **({} if transport is None else {"remote_staging_ms":remote_staging_ms,
                "remote_sha2_cpu_flag":remote_sha2,"remote_snapshot_retained":True,
                "remote_snapshot_and_executable_unchanged":True,
                "remote_bliss_database_transferred":False,
                "remote_reap_independently_verified":False}),
            "cache_policy":"warm_or_unspecified_no_eviction","repeats_per_group":repeats,
            "copy_and_digest_ms":copy_ms,"cohort_reference_ms":reference_ms,
            "candidate_head_coverage":dict(Counter(str(len(allowed[k])) for k in candidates)),
            "independent_geometry_and_confidence_match":True,"repeat_invariance":True,
            "source_databases_unchanged":True,"audio_bytes_verified":False,
            "catalog_generation_verified":False,"actual_lms_track_objects":False,
            "host_deadlines_exercised":False,"quality_validation":False,
            "groups":groups}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary",required=True)
    for name in ("db","bliss-db","workspace"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--ssh-target")
    p.add_argument("--ssh-hostname")
    p.add_argument("--remote-workspace")
    p.add_argument("--remote-binary-sha256")
    p.add_argument("--genre-model-key",required=True)
    p.add_argument("--moodtheme-model-key",required=True)
    p.add_argument("--candidates",type=int,default=401)
    p.add_argument("--anchor-counts",type=int,nargs="+",default=[1,32])
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--experimental-preview-opt-in",action="store_true")
    p.add_argument("--closed-snapshot-opt-in",action="store_true")
    args=p.parse_args()
    if not args.closed_snapshot_opt_in:
        p.error("explicit closed, owner-controlled snapshots required; never use active scan DB")
    remote=(args.ssh_target,args.ssh_hostname,args.remote_workspace,args.remote_binary_sha256)
    if any(remote) and not all(remote):
        p.error("all four SSH options required together")
    try:
        transport=smoke.SSHTransport(args.ssh_target,args.ssh_hostname,args.binary,
            args.remote_workspace,args.remote_binary_sha256) if all(remote) else None
        report=benchmark(args.binary,args.db,args.bliss_db,
            {"genre":args.genre_model_key,"moodtheme":args.moodtheme_model_key},
            args.experimental_preview_opt_in,args.candidates,args.anchor_counts,args.repeats,args.workspace,transport)
    except (OSError,ValueError,RuntimeError,AssertionError,KeyError,sqlite3.Error,subprocess.SubprocessError) as exc:
        # Never publish local paths, private track identities or raw vectors.
        raise SystemExit("Offline phase timing failed: "+type(exc).__name__) from None
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
