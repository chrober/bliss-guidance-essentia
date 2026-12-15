#!/usr/bin/env python3
"""Paired physical A/B: retained original and freshly staged projection.

Research only. No full-source retransmission, raw signals in output,
remote cleanup, deployment, host deadline claims or live DB access.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shlex
import sqlite3
import statistics
import struct
import subprocess
import tempfile
import time

import verify_real_sidecar as smoke
from benchmark_real_sidecar_phases import request_set
from benchmark_native_phases import run


def signal_bits(signals):
    return {key:struct.pack(">dd", *value) for key,value in signals.items()}


def compare(source, compact, bliss, pins, preview, workspace, original, projected,
            source_sha, compact_sha, repeats=3):
    if not 1<=repeats<=3:
        raise ValueError("repeats outside bound")
    if (original.binary,original.binary_sha,original.target,original.hostname)!=(
            projected.binary,projected.binary_sha,projected.target,projected.hostname):
        raise ValueError("same verified target and executable required")
    if original.workspace==projected.workspace:
        raise ValueError("distinct remote workspaces required")
    source,compact,bliss,workspace=(Path(x).resolve(strict=True)
                                   for x in (source,compact,bliss,workspace))
    files=(source,compact,bliss)
    if any(a.samefile(b) for i,a in enumerate(files) for b in files[i+1:]):
        raise ValueError("distinct input files required")
    stamps={p:smoke.stamp(p) for p in files}
    hashes={p:smoke.digest(p) for p in files}
    if hashes[source]!=source_sha or hashes[compact]!=compact_sha:
        raise ValueError("input generation mismatch")
    if stamps[compact][2]>=stamps[source][2]:
        raise ValueError("projection must be smaller")
    if original.ssh("hostname").decode().strip()!=original.hostname:
        raise ValueError("SSH hostname mismatch")
    with smoke.closing(smoke.readonly(bliss)) as b, smoke.closing(smoke.readonly(source)) as s, smoke.closing(smoke.readonly(compact)) as c:
        cohort=smoke.select_cohort(b,s,pins,preview,401,32)
        if cohort!=smoke.select_cohort(b,c,pins,preview,401,32):
            raise ValueError("cohort/reference mismatch")
    anchors,candidates,allowed,vectors=cohort
    if len(anchors)!=32 or len(candidates)!=401:
        raise ValueError("full requested cohort required")
    ids={k:f"track-{i}" for i,k in enumerate(anchors+candidates)}
    def thermal():
        lines=original.ssh("uptime; if command -v vcgencmd >/dev/null 2>&1; then vcgencmd measure_temp; vcgencmd get_throttled; fi").decode().splitlines()
        for line in lines:
            if line.startswith("temp=") and float(line.split("=")[1].split("'")[0])>=78:
                raise ValueError("target temperature too high")
            if line.startswith("throttled=") and int(line.split("=")[1],16)&15:
                raise ValueError("target currently throttled")
        return lines
    pre=thermal()
    with tempfile.TemporaryDirectory(prefix="projection-ab-",dir=workspace) as temp:
        root=Path(temp)
        largest=request_set(root,source,source_sha,anchors,candidates,allowed,ids,pins,preview)
        artifact=Path(largest[1]["artifacts"][0]["path"])
        ah=smoke.digest(artifact)
        # Exact byte identity with the original retained job. Never stage
        # a replacement original or use a different historic cohort.
        original.verify_after(source_sha,ah)
        thermal()
        start=time.perf_counter()
        projected.stage(compact,artifact,compact_sha,ah)
        stage_ms=round((time.perf_counter()-start)*1000,3)
        variants={"original":(original,source_sha),"projection":(projected,compact_sha)}
        groups=[]
        for count in (1,32):
            seeds=anchors[:count]
            req=largest if count==32 else request_set(root,source,source_sha,seeds,candidates,allowed,ids,pins,preview)
            expected={tuple(batch):smoke.expect(seeds,batch,allowed,vectors,ids) for batch in req[3]}
            samples={name:[] for name in variants}
            reference=None
            order=[]
            for i in range(repeats):
                pair=list(variants) if (i+(count==32))%2==0 else list(reversed(variants))
                order.append(pair)
                for name in pair:
                    thermal()
                    transport,digest=variants[name]
                    wire=deepcopy(req)
                    wire[1]["resources"][0]["path"]=transport.feature
                    wire[1]["resources"][0]["consistency"]["generation"]="sha256:"+digest
                    wire[1]["artifacts"][0]["path"]=transport.artifact
                    wire[1]["artifacts"][0]["sha256"]=ah
                    actual={}
                    def verify(reply,batch):
                        got=smoke.signals(reply,expected[tuple(batch)])
                        if actual.keys() & got.keys():
                            raise ValueError("duplicate signal across batches")
                        actual.update(got)
                    argv=["ssh","-T",*transport.options,transport.target,"exec "+shlex.quote(transport.binary)]
                    samples[name].append(run(transport.binary,wire,verify_batch=verify,process_argv=argv))
                    bits=signal_bits(actual)
                    if reference is None:
                        reference=bits
                    elif reference!=bits:
                        raise ValueError("native signal/confidence bitwise parity failed")
            coverage=Counter(channel for _,channel in reference)
            if any(not coverage[c] for c,_,_ in smoke.HEADS.values()):
                raise ValueError("no nonzero signal for selected head")
            result={"anchors":count,"candidates":401,"batches":[200,200,1],
                    "emitted_signals":dict(coverage),"pair_order":order,"variants":{}}
            for name,rows in samples.items():
                med={k:statistics.median(s[k] for s in rows) for k in (
                    "describe_ms","prepare_ms","close_ms","reap_ms","session_ms")}
                med["score_batch_ms"]=[statistics.median(s["score_batch_ms"][i] for s in rows) for i in range(3)]
                result["variants"][name]={"samples":rows,"median_ms":med}
            groups.append(result)
        original.verify_after(source_sha,ah)
        projected.verify_after(compact_sha,ah)
        post=thermal()
    for p in files:
        if smoke.stamp(p)!=stamps[p] or smoke.digest(p)!=hashes[p] or smoke.stamp(p)!=stamps[p]:
            raise ValueError("local input changed")
    return {"schema":"essentia-guidance-projection-ab-v1","status":"PASS",
            "source_sha256":source_sha,"projection_sha256":compact_sha,
            "source_bytes":stamps[source][2],"projection_bytes":stamps[compact][2],
            "native_executable_sha256":original.binary_sha,
            "same_cohort_and_reference":True,"retained_original_artifact_verified":True,
            "native_signal_confidence_bitwise_equal":True,
            "independent_geometry_and_confidence_match":True,
            "source_databases_unchanged":True,"remote_snapshots_and_executable_unchanged":True,
            "original_retransferred":False,"remote_snapshots_retained":True,
            "remote_reap_independently_verified":False,"actual_host_parity_verified":False,
            "native_only_phase_times":False,"host_deadlines_exercised":False,
            "timing_transport":"ssh_phase_roundtrip","cache_policy":"warm_or_unspecified_no_eviction",
            "projection_staging_ms":stage_ms,"preflight":pre,"postflight":post,
            "repeats_per_variant_group":repeats,
            "candidate_head_coverage":dict(Counter(str(len(allowed[k])) for k in candidates)),
            "groups":groups}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","projection","bliss-db","workspace"):
        p.add_argument("--"+name,type=Path,required=True)
    for name in ("binary","binary-sha256","source-sha256","projection-sha256",
                 "genre-model-key","moodtheme-model-key","ssh-target","ssh-hostname",
                 "original-workspace","projection-workspace"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--closed-snapshot-opt-in",action="store_true")
    p.add_argument("--idle-target-opt-in",action="store_true")
    p.add_argument("--experimental-preview-opt-in",action="store_true")
    a=p.parse_args()
    if not a.closed_snapshot_opt_in or not a.idle_target_opt_in:
        p.error("explicit closed-input and idle-target consent required")
    try:
        old,new=(smoke.SSHTransport(a.ssh_target,a.ssh_hostname,a.binary,w,a.binary_sha256)
                 for w in (a.original_workspace,a.projection_workspace))
        report=compare(a.source,a.projection,a.bliss_db,
            {"genre":a.genre_model_key,"moodtheme":a.moodtheme_model_key},
            a.experimental_preview_opt_in,a.workspace,old,new,a.source_sha256,a.projection_sha256)
    except (OSError,ValueError,RuntimeError,AssertionError,KeyError,sqlite3.Error,subprocess.SubprocessError) as exc:
        raise SystemExit("Projection A/B failed: "+str(type(exc).__name__)+
                         "; private resources retained") from None
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
