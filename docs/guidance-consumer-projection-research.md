# Consumer projection — research only

Physical 287.43 MiB full-library snapshot Prepare took ~2.56 seconds
on Pi 4B. Before changing architecture, isolate sequential read and
sha256sum on the retained physical snapshot. SHA tool timing is not
Rust verify_large timing.

Reviewed native feature-store source at eec0abcd7aecbe108a1a9da055a4151687d70bd1:
feature_tracks join feature_models, seven lookup fields; provider
V3GenerationBundle uses feature_models validation and feature_tracks
join feature_track_state for exact keys, model pins, audio digests,
and size. Existing Python cohort selection uses same three tables.
Prototype copies the union of required columns and ALL rows, including
retired models, stale or unusable heads, conflicting identities.
No pin filtering, score transforms or history rewrite. WITHOUT ROWID
avoids duplicate primary-key index storage in projected tables.
Duplicate/null keys or any SQLite storage-type/value drift fail closed.
Full ordered row comparison (including BLOB bytes), source checksums,
quick_check and no-companion guard. Source must be operator-closed.

Projection is a private research DB, not a scanner-compatible database
or published FeatureGeneration. No source mutation, live ingestion,
runtime pin, provider, generic-host, dependency or release changes.
The aggregate report records bytes and row counts, not private keys
or vectors. It deliberately does not claim native or host parity.
CI tests compare exact cohort selection and independently verified
native results for source/projection on synthetic data. Next use actual
closed source locally to measure attainable size. Physical projection
timing and exact native signal maps on real inputs still required;
production publication must preserve separately verifiable source
provenance and lease semantics. Never treat a projection digest as
the original analyser generation digest. No change to native SHA checks.

## Physical I/O profile and qualified projection (2026-12-15)

Operator report essentia-pi-snapshot-io-profile-v1 PASS, same retained
301387776-byte generation as physical full-library timing; SHA-256
verified, no remote writes. Pi /proc/uptime 10 ms resolution, three
warm/unspecified-cache sequential reads 130/130/140 ms and sha256sum
4790/4790/4790 ms. Median throughput ~2211 MiB/s and 60 MiB/s,
respectively. These are warm-cache observations, not SD-card throughput.
sha256sum is NOT the Rust native backend; do not subtract its time from
native Prepare or infer a native hash duration. Pre/post 61.8/64.7 C,
throttle flag unchanged 0xe0000 (historical), load average 0.19/0.43
(one minute). Results support CPU hashing as the main optimization
candidate rather than storage I/O. No cache invalidation or thermal stress.

All seven workflows at 53384683d9567cd6b74498861d5e3519923907f1 passed,
including local Windows/Linux projection row equality, cohort/reference
parity, native source/projection independent score validation and
OpenSSH smoke (49502780698). Native scores independently match the
reference tolerance; exact bitwise cross-projection comparison not yet
performed. Next create the private local projection from the actual
closed source, require full row/type/blob equality and report actual
size. No private source upload; no new native binary, Pi transfer or
benchmark until projection size is known. Current physical executable
can be reused for a later research-only projection benchmark, subject
to the same exact hash and closed-input guards. No SHA dependency change,
publication or production claim.

## Actual projection and paired target gate (2026-12-15)

Operator projection PASS: 301387776 -> 95600640 bytes (31.7201% retained,
68.2799% reduction), 3.404 s creation. Two models, 130056 feature and
130056 state rows exactly equal including SQLite types and BLOB bytes.
Original SHA matches earlier physical baseline. Projection digest is
f2a7a0c8c07149ae9e7a041a98ed672e508a90cdb12d95cd6a6ab926da02f98b.
No native or host parity yet. Linear size scaling of the 2.56 s Prepare
suggests ~0.81 s only as an estimate; physical paired timing required.
New offline A/B harness reuses exact original remote snapshot and
identity artifact (regenerated cohort/artifact hash must match), stages
only projected snapshot and same identity artifact, alternates paired
sessions in both anchor groups, independently validates all responses
and compares decoded binary64 score/confidence bits and key sets across
all runs within each group. Six sessions per variant, no host deadline
claim. Inputs and remote checksums verified before/after; original
retained even on failure. No runtime, analyser or host changes. CI
loopback gate required before user physical execution.

## Physical paired result — 2026-12-15

Operator aggregate essentia-guidance-projection-ab-v1 PASS. All seven
workflows at e704d983 passed (including 49590960236). Same qualified
binary b692f5ea7393d63146cb519aaf77748b0ac467cdb1358f925d618dbd9717fc00,
original SHA 8ea929a2c243e8a2df2d720d73e2fa06aff9e68b24ee9348c6849a8652e877d2,
projection SHA f2a7a0c8c07149ae9e7a041a98ed672e508a90cdb12d95cd6a6ab926da02f98b.
Same cohort/reference and exact original artifact verified, no original
retransfer, three alternating pairs per anchor group, 12 sessions.
401 candidates, 400 dual head, one unavailable; 800 emitted signals per
session, bitwise equal decoded score/confidence across variants and
repeats within each group. Independent geometry/confidence matched;
local sources and remote snapshots/executable unchanged. Projection
staging 10420.657 ms, not per-request latency. Warm/unspecified cache,
no eviction. Pre/post 60.8/64.2 C, throttle flags unchanged 0xe0000.

| Median ms | Original 1 | Projected 1 | Original 32 | Projected 32 |
|---|---:|---:|---:|---:|
| Describe | 263.259 | 253.496 | 264.376 | 266.695 |
| Prepare | 2535.672 | 810.859 | 2548.414 | 814.676 |
| Score 200 | 59.068 | 61.508 | 103.520 | 109.826 |
| Score 200 | 50.069 | 52.467 | 94.123 | 93.361 |
| Score 1 | 3.869 | 5.573 | 11.029 | 11.927 |
| Session | 2933.290 | 1202.136 | 3028.244 | 1313.639 |

Prepare ~3.13x faster (68% lower), session ~2.44x / 2.31x faster.
All six projected prepare exchanges 810.009–815.996 ms. Five of six
projected full SSH sessions below 1500 ms; one 1556.362 ms, with a
511.217 ms describe roundtrip. Do not equate SSH process setup/exit
with native-only timing or independent remote reap. Host deadlines
and actual host parity not exercised; no production readiness or
musical relevance claim. No relaxed SHA integrity or new dependency.

Decision: stop standalone performance tuning; carry projection into
provider-owned offline generation publication as an explicit opt-in.
Existing FeatureGeneration lease, canonical descriptor and native
full hash of actual projected bytes must be retained. Preserve source
provenance separately, with offline independent byte/type row parity,
source digest and distinct projection digest bound to publication.
No per-job projection, no changes to analyser, no Python target runtime
requirement, no generic host change. Qualify actual Perl mapping and
native responses on original vs projection including stale/conflicting
heads and refusal/lease lifecycle before physical Lab pilot. Generic
HTTP 413 at mixer 3f6997b remains independent blocker.
