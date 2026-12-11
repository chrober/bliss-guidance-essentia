//! Explicit experimental provider scoring, no distribution fitting.
use super::{diagnostics, neutral, prepare, score, Prepared, MAX_CANDIDATES, PROVIDER};
use bliss_playlist_guidance_spi::{
    Anchor, ArtifactDescriptor, Candidate, GuidanceResponse, GuidanceScope, ResourceDescriptor,
    ScoreContext, V3ChannelSelection,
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

#[derive(Default)]
pub(super) struct Active {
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
            )
        }) {
            return Err("UNSUPPORTED_PREPARE_OPTION");
        }
        let preview = match options.get("experimental_preview_opt_in") {
            Some(value) => value.as_bool().ok_or("INVALID_EXPERIMENTAL_OPT_IN")?,
            None => false,
        };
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
            let mut head = prepare(
                job_id.to_owned(),
                json!({
                    "model_id":model, "metric":"affine_centered_cosine_v1",
                    "expected_model_key":fingerprint,"experimental_preview_opt_in":preview
                }),
                artifacts.to_vec(),
                resources.to_vec(),
                anchors.to_vec(),
            )?;
            head.experimental_channel = Some((*channel).into());
            heads.insert((*channel).into(), head);
        }
        Ok(Self { heads, requests: 0 })
    }

    pub(super) fn score(
        &mut self,
        request_id: String,
        context: ScoreContext,
        candidates: Vec<Candidate>,
    ) -> GuidanceResponse {
        self.requests += 1;
        let n = candidates.len();
        if !(1..=MAX_CANDIDATES).contains(&n) {
            return neutral(
                request_id,
                "BOUNDED_CANDIDATE_BATCH_REQUIRED",
                n,
                self.requests,
            );
        }
        if context.scope != GuidanceScope::Global
            || context.context_track_ids.len() != 1
            || context.left_anchor_id.is_some()
            || context.right_anchor_id.is_some()
        {
            return neutral(
                request_id,
                "ONE_VERIFIED_GLOBAL_ANCHOR_REQUIRED",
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
        // Reuse the exact existing validation per pair. Missing data in one pair
        // or channel cannot suppress another valid pair. This bounded prototype
        // prioritizes semantics; future batching can preserve the same results.
        for head in self.heads.values_mut() {
            for candidate in &candidates {
                if candidate.candidate_id == context.context_track_ids[0] {
                    unavailable += 1;
                    continue;
                }
                if let GuidanceResponse::Scores {
                    signals: pair,
                    diagnostics,
                    ..
                } = score(
                    head,
                    request_id.clone(),
                    context.clone(),
                    vec![candidate.clone()],
                ) {
                    if diagnostics.state.as_deref() == Some("neutral_fallback") {
                        unavailable += 1;
                    }
                    signals.extend(pair);
                }
            }
        }
        let mut d = diagnostics("experimental_guidance", None, n, self.requests);
        d.details = Some(json!({
            "mode":"experimental_opt_in","provider_active_guidance":true,
            "normalization":"signed_centered_cosine_v1","candidate_count":n,
            "unavailable_pair_channels":unavailable,"emitted_signal_count":signals.len(),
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
