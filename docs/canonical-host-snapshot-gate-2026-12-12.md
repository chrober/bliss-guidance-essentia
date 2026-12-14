# Canonical host snapshot transport and remaining lifecycle blocker — 2026-12-12

## Evening update

Pin the actual native mixer at 7e330f3e88e4d1fa2d537d1658549efd481cf06e
(reader lifecycle evidence). The unchanged native provider and locked
dependencies are tested through the actual upstream guidance::score
function. Require reaped on success and native rejection of bad digest
or live consistency, not_started on an empty program, and the exact
serialized response state. Synthetic fixture, no real Lyrion, no
deployment, no change to provider scoring or SPI dependency.
Upstream mixer and SPI CI green; this new downstream gate requires
fresh CI. Lab can now accept registered durable leases; provider-side
bridge and remaining frozen job-context blockers are documented in
lms-guidance-essentia. The optimizer/BCB lifecycle remains open.

## Current status (15:20 CET update)

Transport is now implemented on shared feature branches. SPI 1ff99b51324db8d3847dcc24b74753204a36b8dd defines optional resources_v3, rejects consistency in legacy resources; mixer 16ca6f034e4dea55f2a9ee69a4558b2c4cf2b035 and optimizer d77910f841eb903c54b45757db94dc462c0b3972 preserve descriptors. Mixer validates child exit success. Perl host c8283989d01ff0fac02ccdff1459eeac845aa180 and Provider Kit 6e63474862b58ce624d25eecc35d54e955e9a4fd support v3 contract. Lab cf757c0b123fb9bda83e772b1ade089c324688c5 and Better Call Bliss bd248d6c6a41a514975d3644d3a3f2b92ba73a1e intentionally refuse immutable resources pending lease lifecycle. Optimizer exit status handling remains open. Feature branches only, no release/deploy.

The old negative test passed workflow 48972398192 at 0514123ab2e58f13764eb898e07f72c7d63e5633. Replace it with a positive isolated native mixer acceptance gate at new pin, using resources_v3, actual child, direct independently verified expected scores, v3 signal preservation, wrong digest/live/legacy consistency rejection, unchanged synthetic snapshot. Retain all synthetic files for the entire local test; no remote/Lyrion lease management or optimizer runtime claims. CI result pending at authoring. Provider code and lock unchanged. No new physical run. Full Lab/BCB tests remain blocked, never bypass their guard. No main changes.

## Historical audit (superseded transport findings)

Provider-side generation and exact profile inventory are qualified; no more standalone physical tests needed. Audit of shared native hosts revealed a concrete contract gap independent of the still-unavailable Perl v3 migration.

Pinned sources:
- SPI f1c86876d4bce130fa891f34da6dcd1aab4db1d4: src/lib.rs GuidanceHostRequestV1.provider is GuidanceProviderConfig, resources Vec<ResourceDescriptor> with only kind/path/access; V3ResourceDescriptor separately requires consistency. Ordinary deserialization loses a supplied consistency field.
- bliss-mixer 3490efbf7d46b39ca2ee85b8b43171967ff9fe6d src/guidance.rs exchange_session_v3 reconstructs each resource with V3ResourceConsistency::Live. This is the actual host score path, not provider logic.
- bliss-playlist-optimizer 6db993c04cf3e681758e408a5b737f71f9c2955d src/guidance.rs ProviderPreparation also stores legacy ResourceDescriptor; its v3 prepare conversion sets Live.
- Essentia v3 verify_large/verify_snapshot require Snapshot and a matching sha256 generation. Correct refusal IMMUTABLE_SNAPSHOT_REQUIRED, not a feature or scoring failure. Never relax it or tunnel a provider-specific pseudo-consistency field through options. No host modifications in this branch.

## Original generic coordination requirements (transport portion implemented)

Shared SPI/host owner should define a backwards-compatible, explicitly versioned host request/resource transport for full v3 descriptors (including Snapshot, GenerationGuard and Live), preserve them through Perl provider kit/host acquisition and native mixer/optimizer preparation, and retain legacy v2 behavior without coercing an explicit snapshot or generation guard to live. Choose canonical envelope shape in shared work, not here. Preserve all anchors, exact identity artifacts, host-selected channels and weights, validated v3_signals and structured explanations. Resource ownership belongs to provider integration; hold immutable lease and private job artifact until the native reader has actually exited/reaped, including error, timeout and transport failures. Native host currently treats any child exit status after successful exchange as success; coordinate explicit exit status validation and proof of reap before releasing a remote-host lease. Do not infer death solely from timeout or terminal notification.

Acceptance: identical snapshot+digest reaches v3 prepare; real Essentia child returns independently verified nonzero signals for eligible heads, missing/mixed exact heads abstain; wrong digest/Live fails closed, no fallback to v2; source/generation unchanged, no playback side effects. Include positive/negative/zero host weights, trace contribution once, v2 regression, timeout/reap and lease retention. For full-library operation avoid rehash/reprepare per tiny scoring batch; validate actual session reuse and budget (current mixer score path one child per request). Keep default discovery disabled until canonical contract and actual host pilot pass. No automatic scanner, publication or reanalysis; analyser history/profile semantics unchanged.

## Historical known-blocker gate (replaced by positive transport test)

Workflow canonical-host-snapshot-gate.yml builds the existing native provider with its lock, creates only synthetic feature/Bliss rows and verifies direct exact-resource scoring with the existing independent reference. It checks out actual bliss-mixer pinned source, adds a test-only file in disposable checkout and runs cargo test --locked invoking its unchanged guidance::score. The test asserts the legacy envelope discards consistency and native provider returns IMMUTABLE_SNAPSHOT_REQUIRED, no signals or trace. A green run means the known incompatibility is reproduced safely, NOT host compatibility or activation. No full HTTP/Lyrion session, optimizer runtime test, real music, or distribution. Optimizer gap source-reviewed separately. After canonical changes, replace the negative gate with a positive acceptance gate against the new exact pins, do not keep pretending known old pins qualify new host. Current physical binary remains unchanged. Shared repository changes are owned by parallel migration work.

## Bounded score batches (2026-12-14)

Pin SPI 2c22d85 and mixer 3f6997b. Declare max_candidates_per_score=200
and require bounded_score_batches_v1 on every v3 manifest channel.
Selected channels fail negotiation without the capability. Preserve
legacy internal v2 limit of 50; the v3 diagnostic shadow path now also
allows 200 (one anchor + 200 lookups < feature store limit 256). Active
path shares the same bound; v3 oversized score is a protocol error and
invalidates prepared state rather than a silent partial success. Existing
opt-in, generation verification, per-head abstention and similarity
math unchanged. Older direct shadow-only sessions with no selected
channels remain diagnostic-only. Update direct research harnesses to
advertise the capability and obey the bound. Later batch diagnostic
aggregation, optimizer batching, and live Pi performance remain open.

## Synthetic native phase timing experiment

A separate research CI workflow builds the unchanged runtime in release mode
and exercises real JSONL sessions on a newly generated 65,136-track indexed
synthetic sidecar, 401 candidates, 1 or 32 even-index anchors, both heads,
zero-weight selection and 200/200/1 batches. Five repeated sessions per
anchor count; exact 802 scores, confidence, lifecycle and source digest
checked. Record describe/prepare/per-score/close/reap/session wall times.
A separate ignored Rust unit test invokes the original verify_large helper
five times on that exact snapshot, timing hashing plus file checks. These
are independent measurements, not additive in-process instrumentation;
do not subtract them to claim an exact residual. No cache eviction, no
actual scanner schema beyond the consumer tables, no Pi/NAS, no host
deadline changes, no runtime API changes or additional dependencies.

### Measured baseline and next architecture gate (2026-12-14)

Run 49358406437 succeeded with all 802 signals per session. Generation
77,774,848 bytes. Five-sample median prepare/session (ms): 1 anchor
51.105/65.066; 32 anchors 51.449/78.433. Independent verify_large median
49.776 ms. Score batches (median, ms) 1 anchor 4.951/4.472/0.236;
32 anchors 11.392/10.965/0.753. Timing the hash separately is not an
additive decomposition. On this runner the hash dominates, so defer
anchor-cache/geometry optimization and keep all integrity checks.
Add a native ubuntu-24.04-arm runner to the same locked release workflow,
with explicit machine check and separate evidence artifacts. Cloud ARM64
is not Raspberry Pi 4B, no claim of thermal, storage or real-library
qualification. No production source changes. The large real Lab HTTP
gate independently failed with HTTP 413 before a native result; generic
transport budget remains a host issue, not native score batching.

### Native ARM64 measurement and SHA backend investigation

Run 49371184159: identical synthetic 77,774,848-byte snapshot, 802
signals per session, all checks PASS. ARM Neoverse-N2 (SHA2 flag present)
median independent verification 203.499 ms, prepare/session 205.473/222.543
ms (1 anchor), 205.976/243.644 ms (32 anchors). AMD EPYC runner verification
42.679 ms, prepare/session 44.873/56.750 and 45.020/67.406 ms respectively.
The pinned sha2 0.10.9 source (RustCrypto/hashes tag sha2-v0.10.9,
sha2/src/sha256.rs and aarch64.rs) uses software on AArch64 unless asm is
enabled; its assembly-enabled path checks CPU SHA2 support at runtime
and falls back to software. No global +sha2 target flag. Compare unchanged
baseline vs optional sha2/asm in an isolated detached worktree; explicitly
reject unrelated dependency lock changes, record the experimental lock,
run all native tests and compare exact fixture digests and scores. No
experimental binary upload, no production dependency/feature change, no
claim of license clearance. A Pi without SHA2 instructions will not gain
hardware acceleration; verify actual CPU features separately. Cloud ARM
performance does not predict physical Pi latency or storage behaviour.

### SHA experiment correction

Run 49375101710 passed the locked baseline but stopped at the strict
optional-dependency lock gate, before any experimental build. CLI-only
metadata downloaded sha2-asm 0.6.4; the lock comparison did not find
exactly one added package. The precise lock delta was not logged in
that run. The detached experiment now explicitly enables asm in its
own Cargo.toml, resolves and prints the lock delta before the same
fail-closed package comparison, validates actual resolved SHA features,
checks that only the intended manifest line changed, and retains both
experimental manifest and lock as evidence. Main worktree remains
unchanged. No relaxation of dependency admission or binary upload.

### Closed real-sidecar phase timing

A separate local-only harness scripts/benchmark_real_sidecar_phases.py
uses closed_copy and the existing independently checked real-sidecar
cohort selection. Explicit model pins, preview and closed-snapshot
opt-ins; no audio, live database, scanner, HTTP, SSH or player. Select
up to 32 anchors and up to 401 exact candidates, reuse the same admitted
cohort across requested nested anchor counts (default 1/32), 1..5
fresh sessions per group. No silent reduction if the requested cohort
is unavailable. Batch sizes 200/200/1 by default, full source digest,
exact independent geometry/confidence checks and same-platform repeated
signal map equality. Aggregate JSON only (including snapshot and binary
hashes, no paths/keys/vectors). Copy/digest and independent-reference
preparation are reported separately from native phase exchange times.
Python validation overhead is included in full-session wall time, not
in per-exchange phase times. No host deadline, cache eviction, actual
catalog witness or Pi qualification. Windows/Linux actual-native tests
reuse the bounded fixture and companion rejection. Local harness is
ready for CI; no user-side execution or binary distribution assumed.

### Measured SHA A/B result (2026-12-14)

Corrected experiment at ce1f4fd, run 49378805850/job 151971470536,
PASS. Only sha2-asm 0.6.4 added to the disposable lock, checksum
b845214d6175804686b2bd482bcffe96651bb2d1200742b712003504a2dac1ab.
Production lock unchanged. Same generation digest, all independent
802 signals per session verified, 15+7 normal native tests passed
(one separate ignored timing test executed explicitly). Medians (ms):

| Metric | Baseline | asm |
|---|---:|---:|
| verify_large | 202.494016 | 56.392858 |
| 1 anchor prepare | 204.750 | 58.209 |
| 1 anchor session | 221.442 | 74.759 |
| 32 anchor prepare | 204.831 | 58.444 |
| 32 anchor session | 240.791 | 94.468 |

Approx. 3.59x verification speedup on this SHA2-capable Neoverse-N2
runner. No change to generation integrity or similarity algorithm.
Keep this research-only until CPU fallback, dependency/source/license
inventory, supported build matrix and target platform qualification
are reviewed. Pi 4B CPU flags not yet measured in this workstream;
no Pi acceleration claim. Do not schedule simultaneous physical
benchmarks with the analyser. A read-only /proc/cpuinfo query is
sufficient for feature discovery without scanner interruption.
The 401-candidate real HTTP test is still blocked by generic 413
handling; no host edits. Real-sidecar local phase harness added at
7bd6f0e and batched test at b6cd984; new CI pending.

### Runtime fallback qualification gate

All seven workflows at 2997edd passed, including the new Windows/Linux
real-sidecar phase harness with 401 candidates and 32 anchors. Mixer
pin remains 3f6997b; large HTTP still fails at 413. The pinned cpufeatures
0.2.17 source (RustCrypto/utils tag cpufeatures-v0.2.17,
cpufeatures/src/aarch64.rs) uses libc getauxval(AT_HWCAP) and HWCAP_SHA2
unless compile-time features force the branch. Add an explicitly
research-only Linux/AArch64 LD_PRELOAD test interposer that masks only
HWCAP_SHA2 from the actual provider child, with positive per-child
marker evidence. No global compile target feature and no production
runtime changes. Use the same assembly-enabled binary, generation and
independent expected 802 signals as in the measured A/B study. Five
fresh sessions for 1 and 32 anchors; verify unchanged snapshot and
binary digests. Report timings separately. This tests the real runtime
capability-detection path, not physical absence of the instruction;
it cannot prove no illegal instructions on an older physical CPU.
Never distribute the interposer or experimental binaries. No changes
to the reviewed Cargo manifest/lock or source inventory. Physical
Pi feature flags and timing remain required before any adoption.

### Synthetic qualification checkpoint and physical benchmark transport

All seven workflows at 3f0e177 passed. SHA A/B+masked HWCAP run
49380688521/job 151978209549: exact same generation and asm executable,
ten masked sessions with observed masked HWCAP per child and all 802
signals per session. Median session ms baseline/asm/masked: one anchor
221.699/77.064/223.276; 32 anchors 241.532/97.047/242.502. Independent
verify_large baseline/asm 202.633/58.270 ms. No physical non-SHA2 CPU
qualification, no new distribution dependency. Keep the asm experiment
separate pending target evidence and inventory review; stop further
synthetic optimization unless real target measurements justify it.

Add optional SSH to the real-sidecar phase harness using existing
SSHTransport identity, version, checksum and fresh-directory guards.
Transfer one closed feature snapshot and a single exact artifact for
the union of admitted candidates and largest anchor set. Smaller
anchor groups reuse the same immutable mapping, with their own exact
prepare/score identities. No remote Bliss DB, Python, audio, Lyrion
or scanner access. Local independent reference checks remain mandatory.
Remote artifact and snapshot intentionally retained on success AND
failure; a disconnected SSH client is not proof of remote reap.
Require explicit remote executable hash and existing verified SSH
host key; no overwrite or auto-deployment. The reported phase times
include SSH round trips and client process exit, not native-only
or independent remote reap timings. CPU flag discovery is read-only;
no Pi performance claim until actual target execution. Loopback SSH
fixture exercises both anchor counts and 401 candidates with one
remote copy. Existing normal local behaviour remains unchanged.

### Completed SSH phase benchmark gate

All seven workflows at 368ab7125a95cd6899bd726981687768ad583898 passed.
Actual Windows/Linux and OpenSSH-loopback phase tests: run 49384575955;
all research packaging jobs: 49384575861; ARM SHA experiment: 49384575885.
The reviewed runtime manifest and lock remain unchanged. The new
baseline is eligible for the next physical qualification, but no new
binary distribution is authorized. See the [physical full-library
qualification plan](physical-full-library-phase-qualification-2026-12-14.md).
The earlier Pi executable predates negotiated 200-candidate batching;
never treat version 0.1.0 alone as sufficient identity. Generic mixer
3f6997b still rejects the 98,221-byte 401-candidate request with HTTP
413; do not make a provider workaround. No further synthetic tuning
unless real target evidence warrants it.

### Physical full-library performance result

The operator returned a PASS report from the explicitly authorized ARM64
artifact at 9d2598f16862588fb2356ab5d1adf599a0bcf33f, packaging run
49393360094. See [physical full-library results](physical-full-library-phase-results-2026-12-14.md).
Prepare is the limiting measured phase on the 301,387,776-byte real
snapshot: median 2557.742/2566.318 ms (1/32 anchors), versus total
SSH session 2974.261/3227.057 ms. Native-only hash duration not isolated
on this target; host deadlines not exercised. Pi reports no SHA2 CPU
feature. Do not adopt optional asm solely for this target. Next isolate
snapshot I/O and hashing on the existing retained generation, then
assess a consumer-only generation projection or other measured
optimization without weakening resource integrity. Generic 413 remains
separate. No deadline relaxation, no new binary upload or deployment.
