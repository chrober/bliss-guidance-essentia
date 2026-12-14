# Physical full-library native phase qualification — 2026-12-14

## Scope and pinned evidence

Use the qualified native and harness revision
`368ab7125a95cd6899bd726981687768ad583898` as the baseline.
All seven workflows at this exact revision passed, including the
actual SSH loopback test (49384575955) and complete packaging gate
(49384575861). The ARM64 SHA acceleration and masked capability
fallback remain separate experiments; do not add sha2-asm to this
baseline. No analyser code, model, recipe, feature schema, host,
live plugin or queue changes are part of this test.

The previous physical Pi run used 9c77b4857d82faa68062401450487b7cfbd0b08e.
It predates the required batch capability and is not the executable
for this test. Do not select binaries by version string alone.

## Gate A — authorized executable

The prior authorization was restricted to the named historical
same-repository research PR and its specific build. It does not cover
a new binary, additional dependency, release or extension feed.
The qualified baseline packaging currently stages binaries inside
the runner only. Before a new operator download, obtain explicit
authorization for a separate short-lived ARM64 research artifact.
If authorized, prepare a dedicated packaging-only branch based on
the qualified baseline, restrict upload to its exact same-repository
PR head/base and ARM64 target, keep the seven-day retention and
matching corresponding source, original license/notices, inventory,
build provenance, checksums and ELF ABI report. No tags, release,
feed, automatic install or generic-host changes.

Require the complete packaging run to pass, not just the ARM64
build job. Verify the run head, binary and every manifest member,
reviewed lock hash, target, ELF64 AArch64 interpreter and GLIBC
requirements <=2.40. On the existing SSH-authenticated Pi, verify
hostname, installed loader dependency resolution, binary hash and
version in a new private owner-controlled persistent directory.
Do not overwrite the old executable. Do not enable the experimental
SHA dependency merely to run the baseline.

## Gate B — inputs and physical conditions

Read-only preflight: architecture, CPU SHA2 flag, available space,
CPU temperature/throttle indication (where available), existing
persistent workspace and explicit local feature/Bliss database
paths and byte sizes. No opening or copying a running database.
The absence of SQLite companions is necessary but not sufficient
to establish closed/immutable status; obtain operator confirmation
and use distinct closed copies. Never stop or restart a running
analyser to force this. Avoid benchmarking while the analyser or
another performance experiment is running on the Pi. Record physical
conditions before and after the benchmark, including any unavailable
telemetry. Do not clear the filesystem cache or change cooling,
governor, affinity or NAS mounts.

Pin one unambiguous genre and moodtheme model key from each
closed feature snapshot. If multiple model keys are present,
explicitly select the correct recipe; do not choose arbitrarily.
The harness checks schema, SQLite integrity, model metadata,
exact key eligibility, head coverage and source hashes. The local
historical Bliss snapshot is not a live Lyrion catalog witness.
The feature database and exact-key artifact may contain private
music metadata; transfer only to the owner's Pi, never upload to CI.

## Gate C — actual timing

Use the qualified checkout of the harness (Python on operator
workstation only). Require at least 401 candidates plus the selected
anchors; if unavailable choose an explicitly smaller research cohort
and report that limit rather than silently dropping candidates.
Use one fresh remote job directory under the existing private root,
separate from the executable directory. The harness stages one
snapshot and one exact artifact, retains them on success and failure,
and never copies Bliss to the Pi.

Example invocation (all paths and pins are operator supplied):

```text
python scripts/benchmark_real_sidecar_phases.py
  --binary ABSOLUTE_REMOTE_EXECUTABLE
  --db CLOSED_LOCAL_FEATURE_DB
  --bliss-db CLOSED_LOCAL_BLISS_DB
  --workspace EXISTING_PRIVATE_LOCAL_REPORT_DIRECTORY
  --genre-model-key EXPLICIT_GENRE_PIN
  --moodtheme-model-key EXPLICIT_MOOD_PIN
  --candidates 401
  --anchor-counts 1 32
  --repeats 3
  --ssh-target USER@HOST
  --ssh-hostname VERIFIED_HOSTNAME
  --remote-workspace NEW_PRIVATE_PERSISTENT_JOB_DIRECTORY
  --remote-binary-sha256 VERIFIED_BINARY_DIGEST
  --experimental-preview-opt-in
  --closed-snapshot-opt-in
```

The example is argument layout, not a multiline shell command.
Use preview opt-in only for an explicitly authorized preview model.
The actual operator command should preserve the independently
selected pins and full cohort. If the physical machine is too hot,
or another benchmark is running, defer physical execution. Do not
retry blindly after a timeout; remote reader reap is not independently
proven by an SSH failure and resources remain retained.

Keep the aggregate JSON (no track IDs/paths/vectors), thermal and
load observations in the private research workspace. Check source and
remote checksums, independent geometry/confidence, repeated signals,
all three batches, coverage and complete native lifecycle. Separate
copy/transfer/reference time from SSH phase and session timings;
SSH round trips include connection/transport and host-side overhead,
not native-only timings. Local native phase times also include JSONL
exchange and validation overhead at their documented boundaries.
No cache eviction and no formal host deadline proof.

## Gate D — decision

Use physical measurements and CPU flags to decide whether SHA
hardware acceleration or a different provider-internal improvement
is worth pursuing. On a CPU without SHA2 instructions the current
experiment predicts no hardware speedup, not proven physical
performance. Any adoption requires a separate dependency/source
inventory review and full packaging/runtime requalification.
Do not weaken the full SHA-256 integrity check.

The next end-to-end Lab test is separate: the generic host must
accept the full frozen HTTP cohort, report reader lifecycle and
retain leases on uncertain failures. At this checkpoint the
generic mixer pin remains 3f6997b and the 401-candidate 98,221-byte
HTTP request fails with 413. Do not truncate identities, run separate
HTTP sessions or modify generic host code in this workstream.
Physical baseline timing is not active/passive DSTM production
qualification. No deployment until the appropriate gates pass.
