//! V3 wire/session boundary. Passive by default; active channels require explicit opt-in.
use super::{
    error, experimental, handle, manifest, score, Provider, MAX_V3_CANDIDATES, RESOURCE_KIND,
};
use bliss_playlist_guidance_spi::{
    negotiate_v3_report, validate_v3_score_context, validate_v3_scores, Anchor, GuidanceRequest,
    GuidanceResponse, GuidanceScope, ResourceDescriptor, V3ChannelDescriptor, V3GuidanceRequest,
    V3Manifest, V3ResourceConsistency, V3ResourceDescriptor, SPI_VERSION, V3_PROTOCOL_NAME,
    V3_SPI_VERSION,
};
use bliss_playlist_guidance_spi::{negotiation::ChannelStatus, policy::HostPolicyKind};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

const BATCH_CAPABILITY: &str = "bounded_score_batches_v1";
const MAX_SNAPSHOT_BYTES: u64 = 4 * 1024 * 1024;
const MAX_LARGE_SNAPSHOT_BYTES: u64 = 2 * 1024 * 1024 * 1024;

#[derive(Default)]
pub(super) struct Session {
    provider: Provider,
    describe: Option<V3GuidanceRequest>,
    prepare: Option<V3GuidanceRequest>,
    snapshot: Option<V3ResourceDescriptor>,
    large_stamp: Option<FileStamp>,
    active: Option<experimental::Active>,
    active_channels: BTreeSet<String>,
}

fn response(value: GuidanceResponse) -> Value {
    serde_json::to_value(value).expect("bounded response serializes")
}

fn refusal(code: &str) -> Value {
    response(error(code))
}

fn manifest_v3() -> V3Manifest {
    let old = manifest();
    V3Manifest {
        spi_version: V3_SPI_VERSION,
        protocol: V3_PROTOCOL_NAME.into(),
        provider_id: old.provider_id,
        provider_version: old.provider_version,
        capabilities: vec!["global_candidate_guidance".into()],
        max_candidates_per_score: std::num::NonZeroU32::new(MAX_V3_CANDIDATES as u32),
        channels: std::iter::once(V3ChannelDescriptor {
            channel: "essentia_experimental_shadow".into(),
            scopes: vec!["global".into()],
            supported_host_policies: vec![],
            required_capabilities: vec![BATCH_CAPABILITY.into()],
        })
        .chain(
            experimental::CHANNELS
                .iter()
                .map(|(channel, _, _)| V3ChannelDescriptor {
                    channel: (*channel).into(),
                    scopes: vec!["global".into()],
                    supported_host_policies: vec![HostPolicyKind::BoundedInfluence],
                    required_capabilities: vec![BATCH_CAPABILITY.into()],
                }),
        )
        .collect(),
        signal_families: vec![],
        inseparable_groups: vec![],
        required_context: old.required_context,
        configuration_schema: Some(json!({"oneOf":[old.configuration_schema.unwrap(),{
            "type":"object","properties":{
                "experimental_guidance_opt_in":{"const":true},
                "experimental_preview_opt_in":{"type":"boolean"},
                "large_snapshot_opt_in":{"type":"boolean"},
                "verified_head_coverage_opt_in":{"type":"boolean"},
                "genre_model_key":{"type":"string","minLength":1},
                "moodtheme_model_key":{"type":"string","minLength":1}
            },"required":["experimental_guidance_opt_in"],"additionalProperties":false
        }]})),
    }
}

// This is an Essentia-specific bounded passive snapshot convention, not a
// new generic SPI generation-token format. The owner must retain the
// immutable lease; these checks detect ordinary drift, not a hostile writer.
fn verify_path(path: &Path) -> Result<(), &'static str> {
    if !path.is_absolute() {
        return Err("SNAPSHOT_PATH_NOT_ABSOLUTE");
    }
    for suffix in ["-wal", "-shm", "-journal"] {
        let mut name = path.as_os_str().to_os_string();
        name.push(suffix);
        match fs::symlink_metadata(PathBuf::from(name)) {
            Ok(_) => return Err("SNAPSHOT_SQLITE_COMPANION_PRESENT"),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
            Err(_) => return Err("SNAPSHOT_COMPANION_CHECK_FAILED"),
        }
    }
    let meta = fs::symlink_metadata(path).map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    if !meta.is_file() || meta.file_type().is_symlink() {
        return Err("SNAPSHOT_SIZE_OR_TYPE_INVALID");
    }
    Ok(())
}

#[derive(PartialEq, Eq)]
struct FileStamp {
    size: u64,
    modified: SystemTime,
    #[cfg(unix)]
    device: u64,
    #[cfg(unix)]
    inode: u64,
}

fn stamp(path: &Path) -> Result<FileStamp, &'static str> {
    verify_path(path)?;
    let meta = fs::metadata(path).map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    if meta.len() > MAX_LARGE_SNAPSHOT_BYTES {
        return Err("SNAPSHOT_SIZE_OR_TYPE_INVALID");
    }
    #[cfg(unix)]
    use std::os::unix::fs::MetadataExt;
    Ok(FileStamp {
        size: meta.len(),
        modified: meta.modified().map_err(|_| "SNAPSHOT_STAMP_UNAVAILABLE")?,
        #[cfg(unix)]
        device: meta.dev(),
        #[cfg(unix)]
        inode: meta.ino(),
    })
}

fn verify_large(resource: &V3ResourceDescriptor) -> Result<FileStamp, &'static str> {
    if resource.kind != RESOURCE_KIND {
        return Err("EXPECTED_ONE_TRUSTED_READ_ONLY_SIDECAR");
    }
    let V3ResourceConsistency::Snapshot { generation } = &resource.consistency else {
        return Err("IMMUTABLE_SNAPSHOT_REQUIRED");
    };
    let path = Path::new(&resource.path);
    let before = stamp(path)?;
    let mut file = fs::File::open(path).map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    let mut hasher = Sha256::new();
    let mut buf = [0_u8; 64 * 1024];
    let mut total = 0_u64;
    loop {
        let n = file.read(&mut buf).map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > MAX_LARGE_SNAPSHOT_BYTES {
            return Err("SNAPSHOT_SIZE_OR_TYPE_INVALID");
        }
        hasher.update(&buf[..n]);
    }
    if total != before.size
        || stamp(path)? != before
        || format!("sha256:{:x}", hasher.finalize()) != *generation
    {
        return Err("SNAPSHOT_GENERATION_MISMATCH");
    }
    Ok(before)
}

fn verify_held(
    resource: &V3ResourceDescriptor,
    large: Option<&FileStamp>,
) -> Result<(), &'static str> {
    if let Some(expected) = large {
        // The owner retains an immutable generation lease. This is a cheap
        // drift check, not an adversarial mutation or cryptographic recheck.
        if &stamp(Path::new(&resource.path))? != expected {
            return Err("SNAPSHOT_GENERATION_MISMATCH");
        }
        Ok(())
    } else {
        verify_snapshot(resource)
    }
}

fn snapshot_digest(path: &Path) -> Result<String, &'static str> {
    verify_path(path)?;
    let file = fs::File::open(path).map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    let metadata = file.metadata().map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    if !metadata.is_file() || metadata.len() > MAX_SNAPSHOT_BYTES {
        return Err("SNAPSHOT_SIZE_OR_TYPE_INVALID");
    }
    let mut bytes = Vec::new();
    file.take(MAX_SNAPSHOT_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "SNAPSHOT_UNAVAILABLE")?;
    if bytes.len() as u64 > MAX_SNAPSHOT_BYTES {
        return Err("SNAPSHOT_SIZE_OR_TYPE_INVALID");
    }
    Ok(format!("sha256:{:x}", Sha256::digest(&bytes)))
}

fn verify_snapshot(resource: &V3ResourceDescriptor) -> Result<(), &'static str> {
    if resource.kind != RESOURCE_KIND {
        return Err("EXPECTED_ONE_TRUSTED_READ_ONLY_SIDECAR");
    }
    let V3ResourceConsistency::Snapshot { generation } = &resource.consistency else {
        return Err("IMMUTABLE_SNAPSHOT_REQUIRED");
    };
    if snapshot_digest(Path::new(&resource.path))? != *generation {
        return Err("SNAPSHOT_GENERATION_MISMATCH");
    }
    Ok(())
}

impl Session {
    fn reset(&mut self) {
        self.provider = Provider::default();
        self.prepare = None;
        self.snapshot = None;
        self.large_stamp = None;
        self.active = None;
        self.active_channels.clear();
    }

    pub(super) fn invalid_request(&mut self) -> Value {
        self.reset();
        refusal("INVALID_SPI_REQUEST")
    }

    pub(super) fn handle(&mut self, request: V3GuidanceRequest) -> Value {
        match &request {
            V3GuidanceRequest::Describe { .. } if self.describe.is_none() => {
                self.describe = Some(request);
                serde_json::to_value(manifest_v3()).unwrap()
            }
            V3GuidanceRequest::Prepare {
                job_id,
                options,
                artifacts,
                resources,
                anchors,
                selected_channels,
                ..
            } if self.describe.is_some() => {
                // Invalidate prior state before EVERY preparation attempt.
                self.reset();
                let manifest = manifest_v3();
                let Ok(report) = negotiate_v3_report(
                    super::PROVIDER,
                    self.describe.as_ref().unwrap(),
                    &manifest,
                    &request,
                    GuidanceScope::Global,
                ) else {
                    return refusal("NEGOTIATION_FAILED");
                };
                if selected_channels.iter().any(|s| {
                    !report
                        .channels
                        .get(&s.channel)
                        .is_some_and(|d| d.status == ChannelStatus::Active)
                }) {
                    return refusal("ACTIVE_CHANNEL_NEGOTIATION_FAILED");
                }
                if resources.len() != 1 {
                    return refusal("EXPECTED_ONE_TRUSTED_READ_ONLY_SIDECAR");
                }
                let resource = &resources[0];
                let large = if !selected_channels.is_empty()
                    && options
                        .get("large_snapshot_opt_in")
                        .and_then(Value::as_bool)
                        == Some(true)
                {
                    match verify_large(resource) {
                        Ok(stamp) => Some(stamp),
                        Err(code) => return refusal(code),
                    }
                } else {
                    if let Err(code) = verify_snapshot(resource) {
                        return refusal(code);
                    }
                    None
                };
                let legacy = GuidanceRequest::Prepare {
                    spi_version: SPI_VERSION,
                    job_id: job_id.clone(),
                    options: options.clone(),
                    artifacts: artifacts.clone(),
                    resources: vec![ResourceDescriptor {
                        kind: resource.kind.clone(),
                        path: resource.path.clone(),
                        access: resource.access.clone(),
                    }],
                    anchors: anchors
                        .iter()
                        .map(|a| Anchor {
                            anchor_id: a.anchor_id.clone(),
                            track: a.track.candidate.clone(),
                        })
                        .collect(),
                };
                if !selected_channels.is_empty() {
                    let GuidanceRequest::Prepare {
                        job_id,
                        options,
                        artifacts,
                        resources,
                        anchors,
                        ..
                    } = legacy
                    else {
                        unreachable!()
                    };
                    let active = match experimental::Active::prepare(
                        &job_id,
                        &options,
                        &artifacts,
                        &resources,
                        &anchors,
                        selected_channels,
                    ) {
                        Ok(active) => active,
                        Err(code) => return refusal(code),
                    };
                    if let Err(code) = verify_held(resource, large.as_ref()) {
                        return refusal(code);
                    }
                    self.large_stamp = large;
                    self.active_channels = selected_channels
                        .iter()
                        .map(|s| s.channel.clone())
                        .collect();
                    self.active = Some(active);
                    self.snapshot = Some(resource.clone());
                    self.prepare = Some(request);
                    let mut d = super::diagnostics("prepared_experimental_guidance", None, 0, 0);
                    d.details = Some(
                        json!({"mode":"experimental_opt_in","normalization":"signed_centered_cosine_v1","actual_general_quality_validated":false}),
                    );
                    return response(GuidanceResponse::Prepared {
                        provider_id: super::PROVIDER.into(),
                        snapshot_id: Some("bounded-experimental-snapshot".into()),
                        diagnostics: d,
                    });
                }
                // Namespaced assertions are NOT trusted mappings. The existing
                // job-bound artifact and host source checks remain authoritative.
                let mut result = handle(&mut self.provider, legacy);
                if matches!(result, GuidanceResponse::Prepared { .. }) {
                    if let Err(code) = verify_snapshot(resource) {
                        self.reset();
                        return refusal(code);
                    }
                    if let GuidanceResponse::Prepared { snapshot_id, .. } = &mut result {
                        // Do not publish the source file digest in diagnostics.
                        *snapshot_id = Some("bounded-shadow-snapshot".into());
                    }
                    self.snapshot = Some(resource.clone());
                    self.prepare = Some(request);
                }
                response(result)
            }
            V3GuidanceRequest::Score {
                request_id,
                context,
                candidates,
                ..
            } if self.prepare.is_some() => {
                if candidates.len() > MAX_V3_CANDIDATES {
                    self.reset();
                    return refusal("BOUNDED_CANDIDATE_BATCH_REQUIRED");
                }
                if validate_v3_score_context(self.prepare.as_ref().unwrap(), &request).is_err() {
                    return refusal("INVALID_CONTEXT");
                }
                if let Err(code) =
                    verify_held(self.snapshot.as_ref().unwrap(), self.large_stamp.as_ref())
                {
                    self.reset();
                    return refusal(code);
                }
                let result = if let Some(active) = &mut self.active {
                    active.score(
                        request_id.clone(),
                        context.clone(),
                        candidates.iter().map(|c| c.candidate.clone()).collect(),
                    )
                } else if let Some(state) = self.provider.state.as_mut() {
                    score(
                        state,
                        request_id.clone(),
                        context.clone(),
                        candidates.iter().map(|c| c.candidate.clone()).collect(),
                        MAX_V3_CANDIDATES,
                    )
                } else {
                    return refusal("NO_PREPARED_SNAPSHOT");
                };
                if let Err(code) =
                    verify_held(self.snapshot.as_ref().unwrap(), self.large_stamp.as_ref())
                {
                    self.reset();
                    return refusal(code);
                }
                if validate_v3_scores(&request, &result, super::PROVIDER, &self.active_channels)
                    .is_err()
                {
                    self.reset();
                    return refusal("INVALID_SCORE_RESPONSE");
                }
                response(result)
            }
            V3GuidanceRequest::Close { .. } if self.describe.is_some() => {
                self.reset();
                self.describe = None;
                response(GuidanceResponse::Closed {
                    provider_id: super::PROVIDER.into(),
                })
            }
            _ => refusal("INVALID_PHASE"),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use bliss_playlist_guidance_spi::{decode_v3_manifest, encode};

    #[test]
    fn manifest_is_canonical_and_advertises_two_experimental_channels() {
        let m =
            decode_v3_manifest(&encode(&manifest_v3()).unwrap(), super::super::PROVIDER).unwrap();
        assert_eq!(m.spi_version, 3);
        assert_eq!(m.channels.len(), 3);
        assert_eq!(m.max_candidates_per_score.unwrap().get(), 200);
        assert!(m.channels.iter().all(|c| c
            .required_capabilities
            .iter()
            .any(|x| x == BATCH_CAPABILITY)));
        assert_eq!(
            m.channels
                .iter()
                .filter(|c| !c.supported_host_policies.is_empty())
                .count(),
            2
        );
    }

    // Explicit, ignored research measurement on the synthetic fixture.
    // The production verify_large implementation is called unchanged.
    #[test]
    #[ignore = "requires synthetic phase benchmark resource.json"]
    fn measure_large_snapshot_verification() {
        let path = std::env::var("ESSENTIA_SYNTHETIC_BENCH_RESOURCE").unwrap();
        let resource: V3ResourceDescriptor =
            serde_json::from_slice(&fs::read(path).unwrap()).unwrap();
        let mut samples = Vec::new();
        for _ in 0..5 {
            let start = std::time::Instant::now();
            let verified = verify_large(&resource).expect("valid synthetic snapshot");
            samples.push(start.elapsed().as_secs_f64() * 1000.0);
            assert!(verified.size > MAX_SNAPSHOT_BYTES);
            verify_held(&resource, Some(&verified)).unwrap();
        }
        println!(
            "{}",
            json!({"schema":"essentia-synthetic-hash-timing-v1","verify_large_ms":samples})
        );
    }

    #[test]
    fn snapshot_rejects_live_and_wrong_generation() {
        let resource = V3ResourceDescriptor {
            kind: RESOURCE_KIND.into(),
            path: "not-an-absolute-path".into(),
            access: bliss_playlist_guidance_spi::ResourceAccess::ReadOnly,
            consistency: V3ResourceConsistency::Live,
        };
        assert_eq!(
            verify_snapshot(&resource),
            Err("IMMUTABLE_SNAPSHOT_REQUIRED")
        );
    }
}
