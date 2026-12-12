# Native Essentia Guidance provider

**Experimental SPI v3 host integration handover — 12 December 2026.** This branch consolidates the tested native implementation, paired source packaging and real-feature smoke evidence. It is not a production release.

The provider reads precomputed Genre87 and Mood56 vectors from a standalone SQLite-v3 feature generation. It uses the independent [essentia-similarity](https://github.com/chrober/essentia-similarity) feature store and geometry, and the canonical pinned [Guidance SPI v3](https://github.com/chrober/bliss-playlist-guidance-spi). The separate [Lyrion plugin](https://github.com/chrober/lms-guidance-essentia) owns trusted identity mapping, per-head eligibility, generation publication and resource leases. The generic host admits candidates, chooses policies and applies influence; no provider-specific host runtime.

- Two independently opt-in active global channels, `essentia_genre` and `essentia_mood`, using signed centered cosine (affine score mapped back to [-1,1]). Arithmetic mean over usable anchors, confidence=usable/requested anchors. Missing or invalid features abstain. No learned quality calibration or production weights.
- Legacy passive shadow mode remains neutral. Public process protocol is v3 only; historical v2 executable/probe must not be mixed with it.
- Active generation mode: up to 4096 job identities, 4 MiB identity artifact, 32 context anchors and 200 candidates per scoring request, pinned SQLite read transaction. Immutable standalone snapshot up to 2 GiB with explicit opt-in; digest at prepare and metadata drift checks under owner-held immutable lease. No active scanner DB.
- Exact model fingerprints and explicit trusted per-head allowlists; no identity inference from tags, no catalog retrieval or audio processing. No queue changes.
- Normal Lyrion discovery/factory remains unavailable pending canonical v3 host integration and trusted source provenance.

## Build and verification

Rust 1.97.1 and committed Cargo.lock:

```sh
cargo +1.97.1 test --locked --all-targets
cargo +1.97.1 build --locked --release
cargo +1.97.1 run --locked -- version --json
```

Windows checkouts use LF for Cargo.lock via .gitattributes; existing CRLF checkouts may verify the exact committed blob and LF-normalized SHA-256. No dependency change.

## Evidence and contracts

- [SPI v3 migration](docs/spi-v3-passive-migration-2026-12-11.md)
- [Experimental signed channels](docs/experimental-signed-guidance.md)
- [Scalable scoring](docs/scalable-experimental-scoring.md)
- [Generation identity and coverage policy](docs/generation-identity-coverage.md)
- [Native packaging](docs/native-research-packaging.md) and [distribution inventory](docs/native-distribution-inventory-2026-12-11.md): four-platform qualification, source and notices paired; limited authorized ARM64 research artifact only, no tags or releases.
- [Offline real-sidecar smoke](docs/offline-real-sidecar-smoke.md) and [actual Windows result](docs/real-sidecar-smoke-results-2026-12-11.md): 2 anchors, 200 candidates, 203 requests, 398 primary batch signals, 545 ms complete native session. Technical conformance only.
- [Physical Pi scoring](docs/physical-pi-real-sidecar-results-2026-12-12.md), [SSH harness](docs/ssh-real-sidecar-smoke.md) and [ARM64 research packaging](docs/pi-arm64-research-artifact.md).
- [Canonical native host transport and remaining lifecycle gate](docs/canonical-host-snapshot-gate-2026-12-12.md).
- [Analyser compatibility and host handover](docs/analyser-consumer-contract-2026-12-12.md).
- [Consolidated baseline and remaining gates](docs/experimental-integration-baseline.md).

Historical v2 design is preserved in the earlier [research revision](https://github.com/chrober/bliss-guidance-essentia/blob/a0ff8270ad38371e352ee2b5825841297957e567/README.md) and its integration documents. The offline producer remains [essentia-analyser](https://github.com/chrober/essentia-analyser); its separate native distribution gate is unchanged. No additional inference or normalization research is required for the first experimental Guidance pilot.
