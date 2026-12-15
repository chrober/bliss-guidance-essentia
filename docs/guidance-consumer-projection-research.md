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
