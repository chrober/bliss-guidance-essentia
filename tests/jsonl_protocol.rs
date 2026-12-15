// SPDX-License-Identifier: GPL-3.0-only
use bliss_playlist_guidance_spi::{decode_response, decode_v3_manifest, GuidanceResponse};
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static NEXT: AtomicU64 = AtomicU64::new(0);

struct Fixture {
    dir: PathBuf,
    db: PathBuf,
    prepare: Value,
}
impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}
fn fixture() -> Fixture {
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let serial = NEXT.fetch_add(1, Ordering::Relaxed);
    let dir = std::env::temp_dir().join(format!(
        "essentia-v3-{}-{stamp}-{serial}",
        std::process::id()
    ));
    fs::create_dir(&dir).unwrap();
    let db = dir.join("features.sqlite");
    let conn = Connection::open(&db).unwrap();
    conn.execute_batch("PRAGMA user_version=3;
        CREATE TABLE feature_models(model_key TEXT PRIMARY KEY, preprocessing_version TEXT, aggregation TEXT, classes_json TEXT, validated_against_essentia INTEGER);
        CREATE TABLE feature_tracks(track_file TEXT, model_id TEXT, capability TEXT, model_key TEXT, scores_f32_le BLOB, PRIMARY KEY(track_file,model_id));").unwrap();
    let labels: Vec<_> = (0..87).map(|i| format!("label{i}")).collect();
    conn.execute(
        "INSERT INTO feature_models VALUES ('fixture-model','pre-v1','mean',?1,0)",
        [serde_json::to_string(&labels).unwrap()],
    )
    .unwrap();
    for (i, key) in ["seed", "a", "b"].iter().enumerate() {
        let bytes: Vec<u8> = (0..87)
            .flat_map(|j| (((j + i * 3) % 87) as f32 / 100.0).to_le_bytes())
            .collect();
        conn.execute(
            "INSERT INTO feature_tracks VALUES (?1,'genre','genre','fixture-model',?2)",
            params![key, bytes],
        )
        .unwrap();
    }
    drop(conn);
    let artifact = dir.join("identities.json");
    let bytes = serde_json::to_vec(&json!({"schema":"essentia-exact-track-keys-v1","schema_version":1,"job_id":"test","tracks":[{"track_id":"seed","track_file":"seed"},{"track_id":"a","track_file":"a"},{"track_id":"b","track_file":"b"}]})).unwrap();
    fs::write(&artifact, &bytes).unwrap();
    let prepare = json!({"type":"prepare","spi_version":3,"job_id":"test","options":{"model_id":"genre","metric":"affine_centered_cosine_v1","expected_model_key":"fixture-model","experimental_preview_opt_in":true},"artifacts":[{"kind":"essentia-exact-track-keys-v1","path":artifact,"sha256":format!("{:x}",Sha256::digest(bytes))}],"resources":[{"kind":"essentia-feature-sqlite-v3","path":db,"access":"read_only","consistency":{"kind":"snapshot","generation":format!("sha256:{:x}",Sha256::digest(fs::read(&db).unwrap()))}}],"anchors":[{"anchor_id":"seed","candidate_id":"seed"}],"selected_channels":[]});
    Fixture { dir, db, prepare }
}

struct Process {
    child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
}
impl Process {
    fn new() -> Self {
        let mut child = Command::new(env!("CARGO_BIN_EXE_bliss-guidance-essentia"))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let input = child.stdin.take().unwrap();
        let output = BufReader::new(child.stdout.take().unwrap());
        Self {
            child,
            input,
            output,
        }
    }
    fn exchange(&mut self, value: &Value) -> Value {
        writeln!(self.input, "{value}").unwrap();
        self.input.flush().unwrap();
        let mut line = String::new();
        assert!(self.output.read_line(&mut line).unwrap() > 0);
        serde_json::from_str(&line).unwrap()
    }
    fn describe(&mut self) {
        let m = self.exchange(&json!({"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3","supported_scopes":["global"],"supported_host_policies":["bounded_influence"],"preparation_capabilities":["bounded_score_batches_v1"]}));
        let manifest = decode_v3_manifest(&m.to_string(), "essentia-guidance").unwrap();
        assert_eq!(manifest.channels.len(), 3);
        assert_eq!(manifest.max_candidates_per_score.unwrap().get(), 200);
        assert!(manifest.channels.iter().all(|c| c
            .required_capabilities
            .iter()
            .any(|x| x == "bounded_score_batches_v1")));
    }
    fn close(mut self) {
        let v = self.exchange(&json!({"type":"close","spi_version":3}));
        assert!(matches!(
            decode_response(&v.to_string()).unwrap(),
            GuidanceResponse::Closed { .. }
        ));
        assert!(self.child.wait().unwrap().success());
    }
}
impl Drop for Process {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
fn score(ids: &[&str]) -> Value {
    json!({"type":"score","spi_version":3,"request_id":"r","context":{"scope":"global","context_track_ids":["seed"]},"candidates":ids.iter().map(|id|json!({"candidate_id":id})).collect::<Vec<_>>()})
}
#[test]
fn actual_v3_session_repeated_and_singleton_batches_are_neutral() {
    let f = fixture();
    let original = fs::read(&f.db).unwrap();
    let mut p = Process::new();
    assert_eq!(
        p.exchange(&json!({"type":"describe","spi_version":2}))["type"],
        "error"
    );
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    p.describe();
    assert_eq!(p.exchange(&f.prepare)["type"], "prepared");
    for ids in [&["a", "b"][..], &["b"][..], &["a"][..]] {
        let r = p.exchange(&score(ids));
        assert_eq!(r["type"], "scores");
        assert_eq!(r["signals"], json!([]));
        assert_eq!(
            r["diagnostics"]["state"],
            "shadow_evaluated_no_active_signals"
        );
    }
    let r = p.exchange(&score(&["missing"]));
    assert_eq!(r["diagnostics"]["state"], "neutral_fallback");
    let mut wrong = score(&["a"]);
    wrong["context"]["context_track_ids"] = json!(["unprepared"]);
    assert_eq!(p.exchange(&wrong)["type"], "error");
    p.close();
    assert_eq!(fs::read(&f.db).unwrap(), original);
}

#[test]
fn active_selection_and_failed_prepare_clear_prior_state() {
    let f = fixture();
    let mut p = Process::new();
    p.describe();
    assert_eq!(p.exchange(&f.prepare)["type"], "prepared");
    let mut active = f.prepare.clone();
    active["selected_channels"] = json!([{"channel":"essentia_experimental_shadow","policy":"bounded_influence","weight":0.0}]);
    assert_eq!(p.exchange(&active)["type"], "error");
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    let mut live = f.prepare.clone();
    live["resources"][0]["consistency"] = json!({"kind":"live"});
    assert_eq!(p.exchange(&live)["code"], "IMMUTABLE_SNAPSHOT_REQUIRED");
    assert_eq!(p.exchange(&f.prepare)["type"], "prepared");
    let mut invalid = f.prepare.clone();
    invalid["artifacts"][0]["sha256"] = json!("0".repeat(64));
    assert_eq!(p.exchange(&invalid)["code"], "ARTIFACT_SHA256_MISMATCH");
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    p.close();
}

#[test]
fn mutated_snapshot_refuses_scoring_and_clears_state() {
    let f = fixture();
    let mut p = Process::new();
    p.describe();
    assert_eq!(p.exchange(&f.prepare)["type"], "prepared");
    let conn = Connection::open(&f.db).unwrap();
    conn.execute("UPDATE feature_models SET validated_against_essentia=1", [])
        .unwrap();
    drop(conn);
    assert_eq!(
        p.exchange(&score(&["a"]))["code"],
        "SNAPSHOT_GENERATION_MISMATCH"
    );
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    p.close();
}

#[test]
fn active_opt_in_signs_batch_independence_and_host_weights() {
    let f = fixture();
    let conn = Connection::open(&f.db).unwrap();
    let labels: Vec<_> = (0..56).map(|i| format!("mood{i}")).collect();
    conn.execute(
        "INSERT INTO feature_models VALUES ('mood-model','pre-v1','mean',?1,0)",
        [serde_json::to_string(&labels).unwrap()],
    )
    .unwrap();
    for (key, inverse) in [("seed", false), ("a", true)] {
        let bytes: Vec<u8> = (0..56)
            .flat_map(|i| {
                let v = i as f32 / 64.0;
                (if inverse { 1.0 - v } else { v }).to_le_bytes()
            })
            .collect();
        conn.execute(
            "INSERT INTO feature_tracks VALUES (?1,'moodtheme','mood_theme','mood-model',?2)",
            params![key, bytes],
        )
        .unwrap();
    }
    drop(conn);
    let original = fs::read(&f.db).unwrap();
    let mut prep = f.prepare.clone();
    prep["resources"][0]["consistency"]["generation"] =
        json!(format!("sha256:{:x}", Sha256::digest(&original)));
    prep["options"] = json!({"experimental_guidance_opt_in":true,"experimental_preview_opt_in":true,"genre_model_key":"fixture-model","moodtheme_model_key":"mood-model"});
    prep["selected_channels"] = json!([{"channel":"essentia_genre","policy":"bounded_influence","weight":0.2},{"channel":"essentia_mood","policy":"bounded_influence","weight":0.3}]);
    let mut p = Process::new();
    p.describe();
    let mut no_opt_in = prep.clone();
    no_opt_in["options"]["experimental_guidance_opt_in"] = json!(false);
    assert_eq!(
        p.exchange(&no_opt_in)["code"],
        "EXPERIMENTAL_GUIDANCE_OPT_IN_REQUIRED"
    );
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    let single = p.exchange(&score(&["a"]));
    let signals = single["signals"].as_array().unwrap();
    assert_eq!(signals.len(), 2);
    let mood = signals
        .iter()
        .find(|s| s["channel"] == "essentia_mood")
        .unwrap();
    assert!((mood["score"].as_f64().unwrap() + 1.0).abs() < 1e-10);
    let genre = signals
        .iter()
        .find(|s| s["channel"] == "essentia_genre")
        .unwrap();
    assert!(genre["score"].as_f64().unwrap() > 0.0);
    let multi = p.exchange(&score(&["missing", "a", "b"]));
    let valid_a: Vec<_> = multi["signals"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|s| s["candidate_id"] == "a")
        .cloned()
        .collect();
    assert_eq!(valid_a, *signals);
    assert_eq!(multi["signals"].as_array().unwrap().len(), 3);
    prep["selected_channels"][0]["weight"] = json!(0.9);
    prep["selected_channels"][1]["weight"] = json!(0.8);
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    assert_eq!(p.exchange(&score(&["a"]))["signals"], single["signals"]);
    prep["selected_channels"] =
        json!([{"channel":"essentia_genre","policy":"bounded_influence","weight":0.2}]);
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    assert_eq!(
        p.exchange(&score(&["a"]))["signals"]
            .as_array()
            .unwrap()
            .len(),
        1
    );
    p.close();
    assert_eq!(fs::read(&f.db).unwrap(), original);
}

#[test]
fn multi_anchor_partial_coverage_and_large_snapshot() {
    let f = fixture();
    let conn = Connection::open(&f.db).unwrap();
    // Two usable anchors with opposite geometry and one missing head.
    let bytes: Vec<u8> = (0..87)
        .flat_map(|j| (1.0_f32 - j as f32 / 100.0).to_le_bytes())
        .collect();
    conn.execute(
        "INSERT INTO feature_tracks VALUES ('other','genre','genre','fixture-model',?1)",
        [bytes],
    )
    .unwrap();
    // Real SQLite payload exceeds the old 4 MiB limit, not a trailing-byte trick.
    conn.execute_batch(
        "CREATE TABLE unrelated(payload BLOB); INSERT INTO unrelated VALUES(zeroblob(5242880));",
    )
    .unwrap();
    drop(conn);
    let original = fs::read(&f.db).unwrap();
    assert!(original.len() > 4 * 1024 * 1024);
    let mut prep = f.prepare.clone();
    let artifact = PathBuf::from(prep["artifacts"][0]["path"].as_str().unwrap());
    let mut doc: Value = serde_json::from_slice(&fs::read(&artifact).unwrap()).unwrap();
    let tracks = doc["tracks"].as_array_mut().unwrap();
    tracks.push(json!({"track_id":"other","track_file":"other"}));
    tracks.push(json!({"track_id":"absent","track_file":"absent"}));
    let bytes = serde_json::to_vec(&doc).unwrap();
    fs::write(&artifact, &bytes).unwrap();
    prep["artifacts"][0]["sha256"] = json!(format!("{:x}", Sha256::digest(&bytes)));
    prep["resources"][0]["consistency"]["generation"] =
        json!(format!("sha256:{:x}", Sha256::digest(&original)));
    prep["anchors"] = json!([{"anchor_id":"seed","candidate_id":"seed"},{"anchor_id":"other","candidate_id":"other"},{"anchor_id":"absent","candidate_id":"absent"}]);
    prep["options"] = json!({"experimental_guidance_opt_in":true,"experimental_preview_opt_in":true,"genre_model_key":"fixture-model"});
    prep["selected_channels"] =
        json!([{"channel":"essentia_genre","policy":"bounded_influence","weight":0.2}]);
    let mut p = Process::new();
    p.describe();
    assert_eq!(p.exchange(&prep)["code"], "SNAPSHOT_SIZE_OR_TYPE_INVALID");
    prep["options"]["large_snapshot_opt_in"] = json!(true);
    let mut invalid = prep.clone();
    invalid["resources"][0]["consistency"]["generation"] = json!("sha256:wrong");
    assert_eq!(p.exchange(&invalid)["code"], "SNAPSHOT_GENERATION_MISMATCH");
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    let one = p.exchange(&score(&["a"]));
    let v = one["signals"][0]["score"].as_f64().unwrap();
    let mut req = score(&["a", "missing", "b"]);
    req["context"]["context_track_ids"] = json!(["seed", "absent"]);
    let partial = p.exchange(&req);
    let first = &partial["signals"][0];
    assert_eq!(first["candidate_id"], "a");
    assert_eq!(first["score"].as_f64().unwrap(), v);
    assert_eq!(first["confidence"].as_f64().unwrap(), 0.5);
    req["context"]["context_track_ids"] = json!(["other", "seed", "absent"]);
    let combined = p.exchange(&req);
    // Opposite nonconstant centered profiles cancel within floating point tolerance.
    for signal in combined["signals"].as_array().unwrap() {
        assert!(signal["score"].as_f64().unwrap().abs() < 1e-6);
        assert!((signal["confidence"].as_f64().unwrap() - 2.0 / 3.0).abs() < 1e-12);
    }
    assert_eq!(combined["diagnostics"]["details"]["lookup_batches"], 1);
    let mut large_batch = score(&["a"]);
    let candidates = large_batch["candidates"].as_array_mut().unwrap();
    for i in 0..100 {
        candidates.push(json!({"candidate_id":format!("unknown-{i}")}));
    }
    let result = p.exchange(&large_batch);
    assert_eq!(result["signals"], one["signals"]);
    assert_eq!(result["diagnostics"]["details"]["lookup_batches"], 1);
    p.close();
    assert_eq!(fs::read(&f.db).unwrap(), original);
}

#[test]
fn generation_identity_coverage_is_explicit_and_never_scores_denied_head() {
    let f = fixture();
    let mut prep = f.prepare.clone();
    let artifact = PathBuf::from(prep["artifacts"][0]["path"].as_str().unwrap());
    let mut doc: Value = serde_json::from_slice(&fs::read(&artifact).unwrap()).unwrap();
    let rows = doc["tracks"].as_array_mut().unwrap();
    for row in rows.iter_mut() {
        row["allowed_models"] = if row["track_id"] == "b" {
            json!([])
        } else {
            json!(["genre"])
        };
    }
    for i in 0..520 {
        rows.push(json!({"track_id":format!("extra-{i}"),"track_file":format!("extra-{i}"),"allowed_models":[]}));
    }
    let bytes = serde_json::to_vec(&doc).unwrap();
    fs::write(&artifact, &bytes).unwrap();
    prep["artifacts"][0]["sha256"] = json!(format!("{:x}", Sha256::digest(&bytes)));
    prep["options"] = json!({"experimental_guidance_opt_in":true,"experimental_preview_opt_in":true,"genre_model_key":"fixture-model","large_snapshot_opt_in":true,"verified_head_coverage_opt_in":true});
    prep["selected_channels"] =
        json!([{"channel":"essentia_genre","policy":"bounded_influence","weight":0.2}]);
    let mut p = Process::new();
    p.describe();
    let mut no_mode = prep.clone();
    no_mode["options"]["verified_head_coverage_opt_in"] = json!(false);
    assert_eq!(p.exchange(&no_mode)["type"], "error");
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    let r = p.exchange(&score(&["a", "b", "extra-1"]));
    assert_eq!(r["signals"].as_array().unwrap().len(), 1);
    assert_eq!(r["signals"][0]["candidate_id"], "a");
    assert_eq!(r["signals"][0]["confidence"], 1.0);
    // A mapped anchor can be unavailable even though its actual row exists.
    doc["tracks"][0]["allowed_models"] = json!([]);
    let bytes = serde_json::to_vec(&doc).unwrap();
    fs::write(&artifact, &bytes).unwrap();
    prep["artifacts"][0]["sha256"] = json!(format!("{:x}", Sha256::digest(&bytes)));
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    assert_eq!(p.exchange(&score(&["a"]))["signals"], json!([]));
    // Missing coverage declarations fail closed.
    doc["tracks"][0]
        .as_object_mut()
        .unwrap()
        .remove("allowed_models");
    let bytes = serde_json::to_vec(&doc).unwrap();
    fs::write(&artifact, &bytes).unwrap();
    prep["artifacts"][0]["sha256"] = json!(format!("{:x}", Sha256::digest(&bytes)));
    assert_eq!(
        p.exchange(&prep)["code"],
        "EXPLICIT_HEAD_COVERAGE_REQUIRED_OR_UNEXPECTED"
    );
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    p.close();
}

#[test]
fn old_host_cannot_activate_bounded_channels_and_oversized_score_fails_closed() {
    let f = fixture();
    let mut prep = f.prepare.clone();
    prep["options"] = json!({"experimental_guidance_opt_in":true,"experimental_preview_opt_in":true,"genre_model_key":"fixture-model"});
    prep["selected_channels"] =
        json!([{"channel":"essentia_genre","policy":"bounded_influence","weight":0.0}]);
    let mut old = Process::new();
    assert_eq!(old.exchange(&json!({"type":"describe","spi_version":3,"protocol":"bliss-guidance-jsonl-v3","supported_scopes":["global"],"supported_host_policies":["bounded_influence"],"preparation_capabilities":[]}))["type"], "manifest");
    assert_eq!(
        old.exchange(&prep)["code"],
        "ACTIVE_CHANNEL_NEGOTIATION_FAILED"
    );
    old.close();
    let mut p = Process::new();
    p.describe();
    assert_eq!(p.exchange(&prep)["type"], "prepared");
    let mut request = score(&["a"]);
    let candidates = request["candidates"].as_array_mut().unwrap();
    for i in 0..199 {
        candidates.push(json!({"candidate_id":format!("missing-{i}")}));
    }
    assert_eq!(p.exchange(&request)["signals"].as_array().unwrap().len(), 1);
    request["candidates"]
        .as_array_mut()
        .unwrap()
        .push(json!({"candidate_id":"last"}));
    assert_eq!(
        p.exchange(&request)["code"],
        "BOUNDED_CANDIDATE_BATCH_REQUIRED"
    );
    assert_eq!(p.exchange(&score(&["a"]))["type"], "error");
    p.close();
}
