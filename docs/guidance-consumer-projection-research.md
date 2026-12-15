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
