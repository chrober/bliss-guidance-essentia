//! Explicit experimental provider scoring, no distribution fitting.
use super::{diagnostics, neutral, prepare_with_identity_policy, Prepared, PROVIDER};
use essentia_feature_store::{ModelLookup, PinnedFeatureReader};
use essentia_similarity_core::geometric_similarity;

const MAX_ACTIVE_CANDIDATES: usize = 200;
const MAX_ACTIVE_ANCHORS: usize = 32;
use bliss_playlist_guidance_spi::{
    Anchor, ArtifactDescriptor, Candidate, GuidanceResponse, GuidanceScope, GuidanceSignal,
    ResourceDescriptor, ScoreContext, V3ChannelSelection,
};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};

pub(super) const CHANNELS: [(&str, &str, &str); 2] = [
    ("essentia_genre", "genre", "genre_model_key"),
    ("essentia_mood", "moodtheme", "moodtheme_model_key"),
];

pub(super) fn signed_centered_cosine(affine: f64) -> Option<f64> {
    (affine.is_finite() && (0.0..=1.0).contains(&affine)).then(|| 2.0 * affine - 1.0)
}

pub(super) struct Active {
    reader: PinnedFeatureReader,
    heads: BTreeMap<String, Prepared>,
    requests: u64,
}

impl Active {
    pub(super) fn prepare(
        job_id: &str,
        options: &Value,
        artifacts: &[ArtifactDescriptor],
        resources: &[ResourceDescriptor],
        anchors: &[Anchor],
        selected: &[V3ChannelSelection],
    ) -> Result<Self, &'static str> {
        let options = options.as_object().ok_or("INVALID_PREPARE_OPTIONS")?;
        if options
            .get("experimental_guidance_opt_in")
            .and_then(Value::as_bool)
            != Some(true)
        {
            return Err("EXPERIMENTAL_GUIDANCE_OPT_IN_REQUIRED");
        }
        if !options.keys().all(|k| {
            matches!(
                k.as_str(),
                "experimental_guidance_opt_in"
                    | "experimental_preview_opt_in"
                    | "genre_model_key"
                    | "moodtheme_model_key"
                    | "large_snapshot_opt_in"
                    | "verified_head_coverage_opt_in"
            )
        }) {
            return Err("UNSUPPORTED_PREPARE_OPTION");
        }
        let preview = match options.get("experimental_preview_opt_in") {
            Some(value) => value.as_bool().ok_or("INVALID_EXPERIMENTAL_OPT_IN")?,
            None => false,
        };
        if anchors.is_empty() || anchors.len() > MAX_ACTIVE_ANCHORS {
            return Err("ACTIVE_ANCHOR_LIMIT");
        }
        if options
            .get("large_snapshot_opt_in")
            .is_some_and(|v| !v.is_boolean())
        {
            return Err("INVALID_LARGE_SNAPSHOT_OPT_IN");
        }
        let strict_coverage = match options.get("verified_head_coverage_opt_in") {
            Some(value) => value.as_bool().ok_or("INVALID_HEAD_COVERAGE_OPT_IN")?,
            None => false,
        };
        if strict_coverage
            && options
                .get("large_snapshot_opt_in")
                .and_then(Value::as_bool)
                != Some(true)
        {
            return Err("GENERATION_SNAPSHOT_OPT_IN_REQUIRED");
        }
        let mut heads = BTreeMap::new();
        for selection in selected {
            let (channel, model, key) = CHANNELS
                .iter()
                .find(|c| c.0 == selection.channel)
                .ok_or("UNSUPPORTED_ACTIVE_CHANNEL")?;
            let fingerprint = options
                .get(*key)
                .and_then(Value::as_str)
                .ok_or("INVALID_MODEL_FINGERPRINT")?;
            let mut head = prepare_with_identity_policy(
                job_id.to_owned(),
                json!({
                    "model_id":model, "metric":"affine_centered_cosine_v1",
                    "expected_model_key":fingerprint,"experimental_preview_opt_in":preview
                }),
                artifacts.to_vec(),
                resources.to_vec(),
                anchors.to_vec(),
                strict_coverage,
            )?;
            head.experimental_channel = Some((*channel).into());
            heads.insert((*channel).into(), head);
        }
        let resource = resources.first().ok_or("MISSING_FEATURE_RESOURCE")?;
        let reader = PinnedFeatureReader::open(std::path::Path::new(&resource.path))
            .map_err(|_| "PINNED_FEATURE_READER_UNAVAILABLE")?;
        Ok(Self {
            reader,
            heads,
            requests: 0,
        })
    }

    pub(super) fn score(
        &mut self,
        request_id: String,
        context: ScoreContext,
        candidates: Vec<Candidate>,
    ) -> GuidanceResponse {
        self.requests += 1;
        let n = candidates.len();
        if !(1..=MAX_ACTIVE_CANDIDATES).contains(&n) {
            return neutral(
                request_id,
                "BOUNDED_CANDIDATE_BATCH_REQUIRED",
                n,
                self.requests,
            );
        }
        let mut anchor_ids = context.context_track_ids.clone();
        anchor_ids.sort();
        if context.scope != GuidanceScope::Global
            || anchor_ids.is_empty()
            || anchor_ids.len() > MAX_ACTIVE_ANCHORS
            || anchor_ids.windows(2).any(|w| w[0] == w[1])
            || context.left_anchor_id.is_some()
            || context.right_anchor_id.is_some()
            || self
                .heads
                .values()
                .any(|head| anchor_ids.iter().any(|a| !head.anchors.contains(a)))
        {
            return neutral(
                request_id,
                "VERIFIED_GLOBAL_ANCHORS_REQUIRED",
                n,
                self.requests,
            );
        }
        let mut seen = HashSet::new();
        if candidates
            .iter()
            .any(|c| c.candidate_id.is_empty() || !seen.insert(&c.candidate_id))
        {
            return neutral(
                request_id,
                "DUPLICATE_OR_EMPTY_CANDIDATE_ID",
                n,
                self.requests,
            );
        }
        let mut signals = Vec::new();
        let mut unavailable = 0;
        let mut lookup_batches = 0;
        for head in self.heads.values() {
            let channel = head
                .experimental_channel
                .as_ref()
                .expect("active head channel");
            let mut keys: Vec<String> = anchor_ids
                .iter()
                .filter(|id| !head.denied_model_ids.contains(*id))
                .map(|id| head.keys[id].clone())
                .collect();
            let anchor_count = keys.len();
            if anchor_count == 0 {
                unavailable += n;
                continue;
            }
            let mut admitted = Vec::new();
            for candidate in &candidates {
                let Some(key) = head.keys.get(&candidate.candidate_id) else {
                    unavailable += 1;
                    continue;
                };
                if candidate
                    .database_file
                    .as_ref()
                    .is_some_and(|host_key| host_key != key)
                    || head.denied_model_ids.contains(&candidate.candidate_id)
                    || anchor_ids.binary_search(&candidate.candidate_id).is_ok()
                {
                    unavailable += 1;
                    continue;
                }
                keys.push(key.clone());
                admitted.push(candidate);
            }
            // One bounded indexed lookup batch per selected head, sharing the
            // session transaction. No per-pair database open or full scan.
            lookup_batches += 1;
            let Ok(rows) =
                self.reader
                    .inspect(&keys, &head.model_id, head.experimental_preview_opt_in)
            else {
                unavailable += admitted.len();
                continue;
            };
            if rows.len() != keys.len() {
                unavailable += admitted.len();
                continue;
            }
            let anchors: Vec<_> = rows[..anchor_count]
                .iter()
                .filter_map(|row| row.models.get(&head.model_id).and_then(|m| usable(head, m)))
                .collect();
            for (candidate, row) in admitted.into_iter().zip(&rows[anchor_count..]) {
                let Some((vector, labels)) =
                    row.models.get(&head.model_id).and_then(|m| usable(head, m))
                else {
                    unavailable += 1;
                    continue;
                };
                let pair_scores: Vec<f64> = anchors
                    .iter()
                    .filter_map(|(anchor, anchor_labels)| {
                        if *anchor_labels != labels {
                            return None;
                        }
                        geometric_similarity(anchor, vector, head.metric)
                            .ok()
                            .and_then(signed_centered_cosine)
                    })
                    .collect();
                if pair_scores.is_empty() {
                    unavailable += 1;
                    continue;
                }
                let count = pair_scores.len();
                let signal = (pair_scores.iter().sum::<f64>() / count as f64).clamp(-1.0, 1.0);
                if signal != 0.0 {
                    signals.push(GuidanceSignal {
                        candidate_id: candidate.candidate_id.clone(),
                        channel: channel.clone(),
                        scope: GuidanceScope::Global,
                        score: signal,
                        confidence: count as f64 / anchor_ids.len() as f64,
                        rationale: Some("Experimental centered-cosine profile association".into()),
                        observed_at: None,
                        observation: Some(json!({
                            "normalization":"signed_centered_cosine_v1",
                            "affine_similarity":(signal + 1.0)/2.0,
                            "experimental":true,
                            "anchor_aggregation":"mean_of_usable_anchors_v1",
                            "requested_anchors":anchor_ids.len(),
                            "usable_anchors":count
                        })),
                    });
                }
            }
        }
        let mut d = diagnostics("experimental_guidance", None, n, self.requests);
        d.details = Some(json!({
            "mode":"experimental_opt_in","provider_active_guidance":true,
            "normalization":"signed_centered_cosine_v1","candidate_count":n,
            "unavailable_pair_channels":unavailable,"emitted_signal_count":signals.len(),
            "lookup_batches":lookup_batches,"requested_anchors":anchor_ids.len(),
            "actual_general_quality_validated":false,"playlist_queue_or_sidecar_writes":false
        }));
        GuidanceResponse::Scores {
            provider_id: PROVIDER.into(),
            request_id,
            signals,
            diagnostics: d,
        }
    }
}

fn usable<'a>(head: &Prepared, m: &'a ModelLookup) -> Option<(&'a [f32], &'a [String])> {
    if !matches!(m.status, "validated" | "experimental")
        || (m.status == "experimental" && !head.experimental_preview_opt_in)
        || m.model_key.as_deref() != Some(head.expected_model_key.as_str())
    {
        return None;
    }
    Some((m.scores_f32.as_deref()?, m.labels.as_deref()?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_affine_inverse_and_invalid_inputs() {
        for (s, g) in [
            (0.0, -1.0),
            (0.25, -0.5),
            (0.5, 0.0),
            (0.75, 0.5),
            (1.0, 1.0),
        ] {
            assert_eq!(signed_centered_cosine(s), Some(g));
        }
        for s in [f64::NAN, f64::INFINITY, -0.01, 1.01] {
            assert_eq!(signed_centered_cosine(s), None);
        }
    }
}
