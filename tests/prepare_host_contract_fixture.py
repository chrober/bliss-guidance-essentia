"""Synthetic fixture for the actual canonical mixer host compatibility gate."""
import json
import os
from pathlib import Path
import sys
from test_verify_real_sidecar import SmokeTest, smoke


def main():
    root=Path(sys.argv[1]).resolve()
    root.mkdir(mode=0o700)
    binary=Path(sys.argv[2]).resolve(strict=True)
    b,s=SmokeTest().fixture(root)
    pins={m:m+"-pin" for m in smoke.HEADS}
    # Prove independently that the identical current fixture is scoreable
    # directly by the provider before exercising the upstream host.
    report=smoke.smoke(binary,s,b,pins,True,6,root)
    assert report["status"]=="PASS" and sum(report["emitted_signals"].values())>0
    with smoke.closing(smoke.readonly(b)) as bc, smoke.closing(smoke.readonly(s)) as sc:
        anchors,candidates,allowed,vectors=smoke.select_cohort(bc,sc,pins,True,6)
    ids={k:"track-"+str(i) for i,k in enumerate(anchors+candidates)}
    job="canonical-host-snapshot-fixture"
    artifact=root/"identities.json"
    artifact.write_bytes(json.dumps({
        "schema":"essentia-exact-track-keys-v1","schema_version":1,"job_id":job,
        "tracks":[{"track_id":ids[k],"track_file":k,"allowed_models":allowed[k]}
                  for k in anchors+candidates]},separators=(",",":")).encode())
    resource={"kind":"essentia-feature-sqlite-v3","path":str(s),"access":"read_only",
              "consistency":{"kind":"snapshot","generation":"sha256:"+smoke.digest(s)}}
    options={"experimental_guidance_opt_in":True,"experimental_preview_opt_in":True,
             "large_snapshot_opt_in":True,"verified_head_coverage_opt_in":True,
             **{m+"_model_key":key for m,key in pins.items()}}
    selections=[{"channel":ch,"policy":"bounded_influence","weight":0.2}
                for ch,_,_ in smoke.HEADS.values()]
    req={"request_version":"guidance_host_request_v1","job_id":job,"request_id":"r",
         "deadline_ms":10000,
         "provider":{"provider_id":"essentia-guidance","program":str(binary),
                     "argv":[],"options":options,"artifacts":[{"kind":"essentia-exact-track-keys-v1",
                        "path":str(artifact),"sha256":smoke.digest(artifact)}],"resources":[],"resources_v3":[resource]},
         "policy":{"selected_channels":selections},
         "anchors":[{"anchor_id":ids[k],"candidate_id":ids[k],"database_file":k} for k in anchors],
         "context":{"scope":"global","context_track_ids":[ids[k] for k in anchors]},
         "candidates":[{"candidate_id":ids[k],"database_file":k} for k in candidates]}
    # Also verify this exact artifact/resource/anchor/context combination
    # directly. Do not mask an unrelated provider failure as host loss.
    import subprocess
    requests=[{"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3",
               "supported_scopes":["global","edge"],"supported_host_policies":["bounded_influence"],
               "preparation_capabilities":["bounded_score_batches_v1"],"aggregation_capabilities":["bounded_signal_families_v1"]},
              {"type":"prepare","spi_version":3,"job_id":job,"options":options,
               "resources":[resource],"artifacts":req["provider"]["artifacts"],
               "anchors":req["anchors"],"selected_channels":selections},
              {"type":"score","spi_version":3,"request_id":"r","context":req["context"],
               "candidates":req["candidates"]},{"type":"close","spi_version":3}]
    payload="".join(json.dumps(r)+"\n" for r in requests).encode()
    p=subprocess.run([str(binary)],input=payload,capture_output=True,check=True,timeout=30)
    replies=[json.loads(line) for line in p.stdout.splitlines()]
    assert not p.stderr and len(replies)==4 and replies[1]["type"]=="prepared" and replies[3]["type"]=="closed"
    scores=smoke.signals(replies[2],smoke.expect(anchors,candidates,allowed,vectors,ids))
    assert scores
    (root/"host-request.json").write_text(json.dumps(req),encoding="utf-8")
    (root/"direct-scores.json").write_text(json.dumps(replies[2]["signals"]),encoding="utf-8")
    print("PASS: exact synthetic snapshot and identities score directly; canonical host gate follows")


if __name__=="__main__":
    main()
