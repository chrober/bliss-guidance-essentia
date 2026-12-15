# Native dependency and corresponding-source inventory review — 2026-12-11

## Evidence

Actual artifact [16520189865](https://github.com/chrober/bliss-guidance-essentia/actions/runs/48784211839/artifacts/16520189865) from qualified run 48784211839, commit 04e8d7326018c8b8985f5940d7b771eb6e91d266, downloaded and both internal SHA256SUMS entries verified. The reviewed Cargo.lock SHA-256 is 32ea6f06426878345431fc4577ef8acc7635c50d9e36b19886bd8e3553572dee. This is a technical inventory review, not a legal opinion, and not a release authorization.

53 resolved packages (including root and build/target-specific dependencies): 36 MIT OR Apache-2.0, 6 MIT, 4 legacy MIT/Apache-2.0 expressions, 2 GPL-3.0-only (provider and SPI), 2 BSD-2-Clause OR Apache-2.0 OR MIT, 1 Unlicense OR MIT, 1 MIT OR Apache-2.0 OR LGPL-2.1-or-later, 1 (MIT OR Apache-2.0) AND Unicode-3.0. Preserve original notices, including Unicode; permissive alternative expressions are not evidence of copyleft conflicts by themselves. r-efi 7.2.0 AUTHORS contains the MIT grant and copyright attribution; no separate LICENSE-MIT file required by this inventory check. It appears in resolved source inventory, not evidence that it is linked into the Linux/Windows executables.

Concrete omission: cargo vendor copied the two workspace crates essentia-feature-store and essentia-similarity-core without their repository-root MIT notice. The unchanged root LICENSE from essentia-similarity commit eec0abcd7aecbe108a1a9da055a4151687d70bd1 (Git blob 1f0fae5ac30d0003ba06f47d1f24097e94f22d84) is now included in third-party-licenses/essentia-similarity-MIT.txt. The original historical copyright wording is retained. The generic bundle collector automatically includes supplemental notices.

The archive contains bundled SQLite 3.46.0 amalgamation and header in libsqlite3-sys 0.30.1. Its source carries SQLite's public-domain dedication; the Rust wrapper has its own MIT notice. Unselected SQLCipher source is also present in the vendored crate; do not treat all vendor files as linked dependencies. The 341 DLL/executable/library-extension members inspected were all zero-byte vcpkg test fixtures, not actual redistributed binaries. No Essentia C++, ONNX model, FFmpeg or ONNX Runtime package is in the reviewed Cargo graph. This is separate from the analyser distribution gate.

## Qualification changes

The source job now validates the exact reviewed lock hash, inventory counts, notice bytes, upstream MIT blob, regular archive members, SQLite sources and absence of unexpected compiled/model payloads. Each target job downloads that same run's source/notice artifact, verifies checksums and commit, and stages matching source, notices, binary, licence and provenance together. Linux jobs also generate an ELF ABI report for physical Pi compatibility review. The dependency graph is locked; any lock or licensing inventory change requires explicit review rather than silently accepting it.

Binary upload is still disabled. Source-only artifact retention remains seven days. A future paired research artifact upload must retain the matching source/notice bundle and exact provenance; no release or extension feed update is authorized here. Physical Raspberry Pi ABI/runtime, final distribution approval, full toolchain/image pinning and canonical host integration remain outstanding. No claim of comprehensive legal clearance (including platform runtime redistribution or all transitive source rights). For local development, build from the pinned source with cargo build --locked --release.

## SPI batching dependency review — 2026-12-14

The packaging gate correctly refused the changed lock. Compared the exact
prior reviewed lock (32ea6f06426878345431fc4577ef8acc7635c50d9e36b19886bd8e3553572dee) with the new lock
(74d129837c5cc030ab1bcd408324d906e4e5be09b1ba0763a3fd6a2760d42b0b): the only change is the SPI git revision
351e6a76 -> 2c22d85c (both rev and resolved commit in its source URL).
The upstream SPI Cargo.toml and LICENSE are byte-identical across those
pins; package name/version, serde dependencies and GPL-3.0-only remain
unchanged. Compared upstream commit range: docs, schemas, library and
tests only. No package or checksum addition/removal. Advance the exact
reviewed hash, retain all 53-package license-count, source and notice
checks. Fresh archive qualification required; binary upload remains
disabled, no legal clearance or public release authorization.
