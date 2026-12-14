// Test-only adapter compiled in a disposable checkout of the actual mixer.
// Retain synthetic files throughout the test; no remote or Lyrion lease claims.
#[path = "../src/guidance.rs"]
mod guidance;

use bliss_playlist_guidance_spi::{GuidanceHostRequestV1, ReaderLifecycleV1};
use serde_json::{json, Value};
use std::collections::BTreeMap;

fn request() -> Value {
    let path = std::env::var("ESSENTIA_HOST_REQUEST").expect("synthetic host fixture");
    serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap()
}

fn signal_map(values: &Value) -> BTreeMap<(String, String), (f64, f64)> {
    let mut result = BTreeMap::new();
    for signal in values.as_array().unwrap() {
        assert_eq!(signal["scope"], "global");
        let key = (
            signal["candidate_id"].as_str().unwrap().to_owned(),
            signal["channel"].as_str().unwrap().to_owned(),
        );
        assert!(result.insert(key, (
            signal["score"].as_f64().unwrap(),
            signal["confidence"].as_f64().unwrap(),
        )).is_none());
    }
    result
}

// Compile as a test-only example, not with cfg(test): upstream guidance.rs
// includes its own tests referencing the mixer's binary-root api module.
fn main() {
    let raw = request();
    let resource = raw["provider"]["resources_v3"][0].clone();
    assert_eq!(resource["consistency"]["kind"], "snapshot");
    let path = resource["path"].as_str().unwrap();
    let original = std::fs::read(path).unwrap();
    let request: GuidanceHostRequestV1 = serde_json::from_value(raw.clone()).unwrap();
    let encoded = serde_json::to_value(&request).unwrap();
    assert_eq!(encoded["provider"]["resources_v3"][0], resource);
    let response = guidance::score(request);
    assert!(response.valid, "{}", response.diagnostic);
    assert_eq!(response.reader_lifecycle_v1, Some(ReaderLifecycleV1::Reaped));
    let fixture_path = std::path::PathBuf::from(std::env::var("ESSENTIA_HOST_REQUEST").unwrap());
    let direct: Value = serde_json::from_slice(
        &std::fs::read(fixture_path.with_file_name("direct-scores.json")).unwrap()
    ).unwrap();
    let expected = signal_map(&direct);
    let result = serde_json::to_value(&response).unwrap();
    let actual = signal_map(&result["signals"]);
    let v3 = signal_map(&result["v3_signals"]);
    assert!(!expected.is_empty());
    assert_eq!(actual.len(), expected.len());
    assert_eq!(actual, v3);
    assert_eq!(result["reader_lifecycle_v1"], "reaped");
    for (key, (score, confidence)) in expected {
        let (actual_score, actual_confidence) = actual[&key];
        assert!((actual_score-score).abs() <= 1e-10);
        assert_eq!(actual_confidence, confidence);
    }
    assert!(response.selection_trace.is_some());
    assert_eq!(std::fs::read(path).unwrap(), original);
    // Negative cases still fail closed, not merely transport a digest.
    for (consistency, code) in [
        (json!({"kind":"live"}), "IMMUTABLE_SNAPSHOT_REQUIRED"),
        (json!({"kind":"snapshot","generation":format!("sha256:{}", "0".repeat(64))}), "SNAPSHOT_GENERATION_MISMATCH"),
    ] {
        let mut bad = raw.clone();
        bad["provider"]["resources_v3"][0]["consistency"] = consistency;
        let response = guidance::score(serde_json::from_value(bad).unwrap());
        assert!(!response.valid && response.signals.is_empty() && response.v3_signals.is_empty());
        assert!(response.diagnostic.contains(code), "{}", response.diagnostic);
        assert_eq!(response.reader_lifecycle_v1, Some(ReaderLifecycleV1::Reaped));
    }
    // A request rejected before a reader starts may release its lease.
    let mut no_program = raw.clone();
    no_program["provider"]["program"] = json!("");
    let response = guidance::score(serde_json::from_value(no_program).unwrap());
    assert!(!response.valid && response.signals.is_empty() && response.v3_signals.is_empty());
    assert_eq!(response.reader_lifecycle_v1, Some(ReaderLifecycleV1::NotStarted));
    assert_eq!(serde_json::to_value(response).unwrap()["reader_lifecycle_v1"], "not_started");

    let mut legacy = raw.clone();
    legacy["provider"]["resources"] = json!([resource]);
    legacy["provider"].as_object_mut().unwrap().remove("resources_v3");
    assert!(serde_json::from_value::<GuidanceHostRequestV1>(legacy).is_err());
    assert_eq!(std::fs::read(path).unwrap(), original);
    println!("PASS: canonical native mixer snapshot transport, real provider scores and native lifecycle evidence; no Lyrion lease lifecycle tested");
}
