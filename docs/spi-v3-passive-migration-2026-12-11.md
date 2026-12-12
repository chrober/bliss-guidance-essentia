# SPI v3 passive migration — 11 December 2026

This stacked research branch preserves the existing v2 draft; executable wire protocol is v3 only, pinned to SPI [351e6a7](https://github.com/chrober/bliss-playlist-guidance-spi/tree/351e6a76c392bd7bee9967e0641e552383aaa817). No active guidance, production availability or release.

## Reference audit

- [Native Library Signals v3 dea02ba](https://github.com/chrober/bliss-guidance-library-signals/tree/dea02baae4dacce7e01f99668400f4b860b5966d): same SPI pin, separates v3 session from existing evidence calculations; canonical decoder, negotiation report, score-context check, selected-channel filtering and actual SQLite process tests. Reuse this separation, not its library-history math or live-resource semantics. Essentia retains bounded input reads and invalidates prior preparation before any new negotiation.
- [Shared host f4242cf](https://github.com/chrober/lms-bliss-guidance-host/tree/f4242cf5df189711b96722aa713b0b7ce3453aaa) and [provider kit 7bdeb32](https://github.com/chrober/lms-bliss-guidance-provider-kit/tree/7bdeb324ef40daad20cc53995e980d74057aa150): visible source still v2; preserve provider-owned defaults, sparse host overrides, explicit zero, generic UI, trusted factory and separate logging. Do not invent a Perl v3 descriptor before the canonical implementation exists.
- [Lyrion Library Signals 33a17e9](https://github.com/chrober/lms-guidance-library-signals/tree/33a17e948d35a7a6239ce004a601a74d43c60b01): reference plugin and exact-credit resource lease. Native v3 branch is not proof of migrated/released Lyrion plugin.
- All shared host/kit/SPI/Library Signals repositories read-only in this task.

## First increment

Canonical V3GuidanceRequest, V3Manifest and negotiate_v3_report, validate_v3_score_context, validate_v3_scores. Preserve the existing evaluator as internal implementation, not public v2 fallback. Shadow-only manifest declares no supported active policies, no signal families or inseparable groups. A trusted manual probe explicitly prepares with selected_channels=[]; normal hosts need not launch it. No weight application, no raw scores returned. Repeated singleton or bounded 1–50 candidate batches from the pinned identity cohort supported. Multi-anchor score context remains neutral, not silently reduced; edge scores remain neutral. Existing exact-key artifact and source binding checks retained; namespaced assertions do not authorize a lookup.

Only bounded immutable SQLite snapshot resources supported, <=4 MiB, no WAL/SHM/journal companions. The local passive producer convention is consistency={kind:"snapshot",generation:"sha256:<lowercase SHA256 of exact file bytes>"}. Not a new generic SPI requirement. Verify the file before/after prepare and each score; reject drift and invalidate state. Requires owner-controlled immutable lease; repeated hashes do not defend against an adversarial concurrent writer or prove audio/source generation. No resource deletion by native process. The owner must retain input until child is reaped. Malformed requests and failed prepare invalidate prior state. Unknown external generation guard and live consistency refused. Existing 512 identity / 256 KiB artifact / 1 MiB wire bounds retained. Existing core and feature-store dependency unchanged.

## Next gates

1. Verify native Linux/Windows CI and v3 process fixtures; no v2 protocol acceptance.
2. Update provider-owned passive Lyrion resource assembly to produce snapshot generation, bind actual LMS Track objects and retain a lease; wait for canonical v3 host/kit descriptor/runtime and use their actual contracts. Do not remove unavailable factory guard. No real host integration claimed.
3. Validate real Windows feature data through the v3 lifecycle in isolated Lyrion; then authorized ARM/Pi staging. Larger changing pools and multi-anchor semantics require explicit design, not arbitrary fallback. Investigate immutable source caching instead of repeated hashing before production.
4. Only later opt-in active Genre and Mood channels with calibrated signed signals, host-owned weights and evidence-based decision on families. Independent General/Personal Metric learning and alternative engine not prerequisites for passive integration.
