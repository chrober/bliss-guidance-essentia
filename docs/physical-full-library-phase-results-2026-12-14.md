# Physical full-library native phase result — 2026-12-14

## Provenance and scope

Operator's returned aggregate report schema
essentia-real-sidecar-phase-timing-v1, PASS. Qualified baseline runtime
from authorized packaging-only commit 9d2598f16862588fb2356ab5d1adf599a0bcf33f,
run 49393360094. Binary SHA-256
b692f5ea7393d63146cb519aaf77748b0ac467cdb1358f925d618dbd9717fc00
matches operator's package verification. Deployment wrapper needed a
piCorePlayer-compatible ownership check (stat absent); corrected wrapper
reused the verified package. No runtime source change.

Physical Pi 4B, AArch64, CPU flags fp asimd evtstrm crc32 cpuid, no SHA2.
Preflight 63.7 C, load average 0.23/0.23/0.24, historical throttled
0xe0000, no current low-bit throttle flags reported. Postflight telemetry
not supplied in the aggregate report; no sustained-temperature claim.
Full closed feature snapshot 301,387,776 bytes (287.43 MiB), schema 3,
65,028 rows per head reported by operator. Both selected heads are
experimental unvalidated model previews. No private database, paths,
identity keys, vectors or catalog contents committed.

## Reported performance

Three fresh sessions per group, same 401 candidates, score batches
200/200/1, nested anchor sets. Warm or unspecified cache, no eviction.
One remote transfer (16302.306 ms staging including checks), local
copy/digest 846.144 ms, cohort/reference preparation 1700.165 ms.
SSH timing includes round trips, process setup and host-side overhead;
no direct native-only Pi timings or independent remote reader reap proof.

| Median ms | 1 anchor | 32 anchors |
|---|---:|---:|
| Describe | 253.637 | 445.335 |
| Prepare | 2557.742 | 2566.318 |
| Score 200 | 61.779 | 107.648 |
| Score 200 | 50.489 | 117.689 |
| Score 1 | 4.395 | 11.961 |
| Close | 4.345 | 3.976 |
| SSH client exit | 5.068 | 4.896 |
| Session | 2974.261 | 3227.057 |

Prepare ranges 2537.114–2586.429 and 2559.032–2633.897 ms.
Ratio of median prepare to median session about 86% and 80%.
Medians need not add. The measured prepare roundtrip alone exceeds
the configured 1500 ms native host budget, but that deadline was not
exercised in this harness. Actual host latency requires separate
measurement. Earlier synthetic ARM64 evidence implicates full snapshot
SHA-256 verification; no isolated physical native hash timing yet.

## Correctness

400 complete dual-head candidates, one unavailable, 400 genre and
400 mood signals per session, independent geometry/confidence match,
repeat invariance, unchanged local sources and retained unchanged
remote snapshot/executable. No remote Bliss DB, audio bytes verified,
actual LMS track objects, catalog generation witness, host deadline,
quality validation or independently confirmed remote reap. PASS is
functional offline qualification, not production readiness.

## Next decision

Do not repeat full scan, copy private data into CI, adopt SHA hardware
acceleration for this CPU or relax integrity checks/deadline. Measure
separately warm sequential read and independent SHA256 on the already
retained remote snapshot; record actual algorithm/tool differences
rather than equating BusyBox SHA timing with Rust verify_large.
Consider a compact provider-owned consumer projection containing only
necessary pinned model metadata and feature/state data, with separately
verified source provenance, exact feature and abstention parity,
immutable generation lease and complete digest on the new snapshot.
This is a research candidate, not an accepted production design.
The generic HTTP 413 is an independent integration blocker.
