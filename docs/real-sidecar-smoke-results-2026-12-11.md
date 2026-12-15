# First real-feature native SPI v3 conformance result — 2026-12-11

User-run Windows locked release build and offline smoke on the previously completed R6 240-track research sidecar, with the corresponding local Bliss database. This is aggregate evidence from the supplied console and report, not a CI reproduction of the private library. No private paths, track keys, fingerprints, raw signals or user data published. Current full-library analysis was not accessed.

## Provenance and result

- Native source: fafb76e6c34cb5f43e2401e86584ce74c465a3ec; SPI v3 pin 351e6a76c392bd7bee9967e0641e552383aaa817; shared Essentia feature-store/core pin eec0abcd7aecbe108a1a9da055a4151687d70bd1.
- Committed Cargo.lock blob 9ee4a49eabee8e7297b3ede5230651c7af622471. Windows checkout had 462 CRLF endings. LF-normalized SHA-256 matched reviewed lock 32ea6f06426878345431fc4577ef8acc7635c50d9e36b19886bd8e3553572dee. Locked release build succeeded (107 seconds with one build job). Native version 0.1.0, provider essentia-guidance, SPI 3, experimental_opt_in. Both exact model pins resolved.
- Report schema essentia-native-real-sidecar-smoke-v1, PASS. Two anchors, 200 candidates, 203 score requests. 199 complete dual-head candidates, zero partial, one unavailable. 199 Genre and 199 Mood signals in the primary full-batch result (398 total; not total across repeated queries). The bounded cohort selector deliberately includes unavailable candidates when possible. 99.5% usable dual-head coverage in this selected cohort only.
- Independent Python geometry/confidence match (1e-10 score tolerance), original/reversed order and singleton equivalence, unchanged source databases and private copies all PASS. The single unavailable candidate emitted no signal.
- Native session wall time 0.545 seconds includes process startup, prepare, all 203 score requests and close; excludes snapshot copying, independent Python reference evaluation and post-run digest checks. No isolated per-request latency, full-library throughput or Pi performance claim. The scanner ran concurrently on Windows.
- Audio bytes verified=false, actual LMS Track objects=false, catalog generation verified=false, quality validation=false. Separate synthetic actual-Track-object gate already passed in lms-guidance-essentia run 48786305777. Combining those two distinct results is not proof of a real-library LMS host session. No new normalization, fitting or listening. Production factory remains unavailable.

## Next gate

Retain this conformance result. Do not rerun or expand similarity research merely to select weights. Wait for canonical SPI v3 host/kit contract before active integration; actual physical Pi ABI and source/catalog provenance still need qualification. Full-library scan can continue independently. Use a completed immutable generation for later verification, never an actively written DB.
