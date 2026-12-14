#!/usr/bin/env python3
"""Exercise the actual optional SHA backend with masked HWCAP in CI only."""
import argparse
import json
import os
from pathlib import Path
import platform
import statistics

from benchmark_native_phases import digest, requests, run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("binary","resource","interposer","workspace"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if platform.machine()!="aarch64" or platform.system()!="Linux":
        raise RuntimeError("native ARM64 Linux runner required")
    if os.environ.get("LD_PRELOAD"):
        raise RuntimeError("unexpected inherited preload")
    binary,resource_path,interposer=(x.resolve(strict=True)
        for x in (a.binary,a.resource,a.interposer))
    root=a.workspace.resolve()
    root.mkdir(mode=0o700,exist_ok=False)
    resource=json.loads(resource_path.read_text(encoding="utf-8"))
    db=Path(resource["path"]).resolve(strict=True)
    sha=digest(db)
    if resource["consistency"]!={"kind":"snapshot","generation":"sha256:"+sha}:
        raise RuntimeError("snapshot digest mismatch")
    binary_sha=digest(binary)
    env=dict(os.environ, LD_PRELOAD=str(interposer))
    groups=[]
    for anchors in (1,32):
        req=requests(root,resource,anchors)
        samples=[]
        for i in range(5):
            marker=root/f"hwcap-{anchors}-{i}.txt"
            # New native process on every sample: cpufeatures caches detection.
            sample=run(binary,req,process_env=dict(env,ESSENTIA_SHA_MASK_EVIDENCE=str(marker)))
            # The interposer is inherited only by the actual provider child.
            # Prove at least one SHA2-bearing HWCAP read was masked per child.
            if not marker.is_file():
                raise RuntimeError("provider did not query masked HWCAP")
            pids={int(line) for line in marker.read_text().splitlines()}
            if len(pids)!=1 or min(pids)<=0:
                raise RuntimeError("unexpected HWCAP evidence")
            samples.append(sample)
        groups.append({"anchors":anchors,"candidates":401,"batches":[200,200,1],
                       "samples":samples,
                       "median_prepare_ms":statistics.median(s["prepare_ms"] for s in samples),
                       "median_session_ms":statistics.median(s["session_ms"] for s in samples)})
    if digest(db)!=sha or digest(binary)!=binary_sha:
        raise RuntimeError("snapshot or executable changed")
    result={"schema":"essentia-arm64-masked-sha-fallback-v1","status":"PASS",
            "generation_sha256":sha,"native_executable_sha256":binary_sha,
            "sessions":10,"masked_hwcap_observed_per_session":True,
            "all_802_signals_per_session_verified":True,"source_unchanged":True,
            "physical_non_sha2_cpu_test":False,"groups":groups}
    (root/"fallback.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
