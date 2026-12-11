# Native provider research packaging

Reference: Library Signals v3 dea02ba and Last.fm fc180a2, shared release conventions; source/notice helper scripts and tests copied unchanged from Library Signals (GPL-3.0-only project). No generic host changes.

Research workflow only: exact PR head commit (not a synthetic merge), pinned Rust 1.97.1, committed lockfile prerequisite, tests and fmt, vendored matching source and license/notice inventory, offline check, locked release builds for Linux x86_64, aarch64, armhf and Windows x86_64. Cross 0.2.5 checksum follows other providers. ARM cross tests are emulated, not Raspberry Pi tests. Staged names match existing provider convention. No public binary uploads yet: source/notice inventory is not a license clearance. Source-only workflow artifact is short-lived; binary files staged and checksummed inside the runner only. No release creation, tags, extension feed updates or plugin activation. macOS deferred. The dependency graph does not include Essentia C++, FFmpeg, ONNX Runtime or model weights as intended; verify source inventory before binary distribution. The analyser's separate native distribution gate remains in force.

Bootstrap: if Cargo.lock is not tracked, CI prints a generated lockfile between explicit markers and runs tests, but skips source and binary jobs. Commit exact generated lockfile, then re-run; no package stage can silently resolve a different dependency graph. Later after audit permit short-lived paired native artifacts and wrapper staging from exact verified run; do not use unverified binary sources or release tags. Pi OS ABI must be verified before installation.

## ARM child-process qualification

Initial locked run [48777511153](https://github.com/chrober/bliss-guidance-essentia/actions/runs/48777511153): native x86_64 Linux/Windows builds/tests, source/notice archive and offline check passed. Both ARM release builds and 15 unit tests per target passed; all six JSONL tests failed when the emulated test process attempted to execute the ARM provider as a child (shell syntax/empty reply). Cross v0.2.5 /linux-runner uses explicit user-mode QEMU, and its target images set QEMU_LD_PREFIX for the target sysroot. Register host-kernel binfmt handlers with fixed interpreter (F flag) for nested exec via docker/setup-qemu-action; verify registration before testing. Reference: https://github.com/cross-rs/cross/wiki/FAQ#exec-format-error . Keep all real child-process tests mandatory, no skipping or substitution with host binaries. This is a CI-only change, not a physical Pi or OS ABI qualification. QEMU action image follows the action default; a later release should pin/audit the full emulation and compiler image chain.

## Dependency inventory follow-up

See [native distribution inventory review](native-distribution-inventory-2026-12-11.md). Paired binary/source staging and a locked inventory gate are implemented; binary uploads remain disabled.
