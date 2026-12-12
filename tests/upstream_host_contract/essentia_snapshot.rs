// Test-only adapter compiled in a disposable checkout of the actual mixer.
// Do not copy or implement its host logic here.
#[path = "../src/guidance.rs"]
mod guidance;

use bliss_playlist_guidance_spi::GuidanceHostRequestV1;
use serde_json::Value;

#[test]
fn pinned_host_loses_snapshot_consistency_and_provider_refuses() {
    let path = std::env::var("ESSENTIA_HOST_REQUEST").expect("synthetic host fixture");
    let raw: Value = serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap();
    assert_eq!(
        raw["provider"]["resources"][0]["consistency"]["kind"],
        "snapshot"
    );
    let request: GuidanceHostRequestV1 = serde_json::from_value(raw).unwrap();
    let encoded = serde_json::to_value(&request).unwrap();
    assert!(
        encoded["provider"]["resources"][0].get("consistency").is_none(),
        "pinned legacy envelope no longer drops consistency; update this gate"
    );
    let response = guidance::score(request);
    assert!(!response.valid, "known blocker unexpectedly resolved");
    assert!(response.signals.is_empty() && response.v3_signals.is_empty());
    assert!(response.selection_trace.is_none());
    assert!(
        response.diagnostic.contains("IMMUTABLE_SNAPSHOT_REQUIRED"),
        "wrong refusal: {}", response.diagnostic
    );
    println!("Verified known upstream blocker: exact immutable snapshot metadata lost, provider safely refuses");
}
