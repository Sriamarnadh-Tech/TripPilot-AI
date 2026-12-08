"""Evidence Assessment Engine.

Config-driven port of the reference policy (preserved and improved):
- Timestamp validation (future-dated, expired windows, inverted windows)
- Exponential freshness decay with per-disruption-type half-lives
- Source reliability + reported confidence
- Provenance-root filtering so syndicated copies are not counted as
  independent corroboration
- Claim polarity and direct-contradiction detection
- Weighted overall evidence score with exposed components
- Canonical action routing: RETAIN / VERIFY / WARN / REPAIR

All thresholds, weights, and decay parameters come from configuration.
Scores are heuristic decision-support values, never calibrated probabilities.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.config import get_settings

POLICY_VERSION = "3.0.0"

SYNDICATION_PATTERNS = [
    re.compile(r"\bvia\s+([a-zA-Z0-9_\-]+)", re.IGNORECASE),
    re.compile(r"\breposted\s+from\s+([a-zA-Z0-9_\-]+)", re.IGNORECASE),
    re.compile(r"\bwire\s*:\s*([a-zA-Z0-9_\-]+)", re.IGNORECASE),
    re.compile(r"\bfeed\s*:\s*([a-zA-Z0-9_\-]+)", re.IGNORECASE),
]

NEGATIVE_WORDS = frozenset(
    {"closed", "closure", "canceled", "cancelled", "blocked", "severe", "shut", "inaccessible", "delayed"}
)
POSITIVE_WORDS = frozenset(
    {"open", "reopened", "normal", "accessible", "clear", "operational", "resumed"}
)


def parse_timestamp(value: Any, field_name: str) -> datetime:
    """Parse an ISO-8601 timestamp and normalize to UTC.

    Raises ValueError with a precise message for missing/invalid input.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 timestamp.")
    try:
        normalized = value.strip()
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def bounded_score(value: Any, field_name: str, default: Optional[float] = None) -> float:
    """Validate a numeric score within [0, 1]."""
    if value is None and default is not None:
        return default
    try:
        score = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be numeric.") from exc
    if not 0.0 <= score <= 1.0:
        raise ValueError(f"{field_name} must be between 0 and 1.")
    return score


def calculate_freshness(
    observed_at: datetime,
    now: datetime,
    event_type: str = "default",
) -> tuple[float, float, float]:
    """Exponential freshness decay F(t) = exp(-lambda * hours).

    Returns (freshness, elapsed_hours, half_life_hours).
    """
    half_lives = get_settings().event_half_lives
    half_life = half_lives.get(event_type.casefold(), half_lives["default"])
    decay_rate = math.log(2) / max(0.1, half_life)
    elapsed_hours = max(0.0, (now - observed_at).total_seconds() / 3600.0)
    freshness = math.exp(-decay_rate * elapsed_hours)
    return min(1.0, max(0.0, freshness)), elapsed_hours, half_life


def extract_provenance_root(source_name: str) -> str:
    """Identify the underlying provenance root of a source name."""
    clean = str(source_name).strip().casefold()
    for pattern in SYNDICATION_PATTERNS:
        match = pattern.search(clean)
        if match:
            return match.group(1).casefold()

    if "/" in clean:
        clean = clean.split("/")[0]

    tokens = [
        t for t in re.split(r"[^a-z0-9]", clean)
        if t and t not in {
            "the", "a", "an", "daily", "news", "official", "feed", "channel",
            "source", "sources", "synthetic", "test", "primary", "secondary",
        }
    ]
    return tokens[0] if tokens else clean


def filter_independent_corroboration(
    primary_source: str,
    sources: list[Any],
) -> tuple[list[str], list[dict[str, str]]]:
    """Filter corroborating sources by distinct provenance roots.

    Returns (independent_sources, provenance_log). Different source names are
    NOT treated as independent corroboration without evidence of independence.
    """
    if not isinstance(sources, list):
        raise ValueError("corroborating_sources must be a list.")

    primary_root = extract_provenance_root(primary_source)
    seen_roots: set[str] = {primary_root}
    independent: list[str] = []
    provenance_log: list[dict[str, str]] = []

    for src in sources:
        if not isinstance(src, str) or not src.strip():
            continue
        cleaned = src.strip()
        root = extract_provenance_root(cleaned)
        is_shared = any(
            root == s_root or (len(root) >= 4 and (root in s_root or s_root in root))
            for s_root in seen_roots
        )
        if is_shared:
            provenance_log.append({
                "source": cleaned,
                "status": "filtered_shared_provenance",
                "matched_root": root,
            })
        else:
            seen_roots.add(root)
            independent.append(cleaned)
            provenance_log.append({
                "source": cleaned,
                "status": "accepted_independent",
                "matched_root": root,
            })

    return sorted(independent), provenance_log


def detect_claim_polarity(claim: str) -> str:
    """Infer claim polarity: negative (disruption), positive (recovery), neutral."""
    text = str(claim).casefold()
    has_neg = any(w in text for w in NEGATIVE_WORDS)
    has_pos = any(w in text for w in POSITIVE_WORDS)
    if has_neg and not has_pos:
        return "negative"
    if has_pos and not has_neg:
        return "positive"
    return "neutral"


def assess_conflicts(claim: str, conflicting_claims: list[Any]) -> tuple[bool, list[dict[str, Any]]]:
    """Detect polarity contradictions between the claim and conflicting claims."""
    if not isinstance(conflicting_claims, list):
        raise ValueError("conflicting_claims must be a list.")
    if not conflicting_claims:
        return False, []

    claim_polarity = detect_claim_polarity(claim)
    details: list[dict[str, Any]] = []

    for idx, conf in enumerate(conflicting_claims):
        conf_text = str(conf).strip()
        conf_polarity = detect_claim_polarity(conf_text)
        is_direct_contradiction = (
            (claim_polarity == "negative" and conf_polarity == "positive")
            or (claim_polarity == "positive" and conf_polarity == "negative")
            or ("normal" in conf_text.casefold() and "closed" in str(claim).casefold())
        )
        details.append({
            "index": idx,
            "claim": conf_text,
            "inferred_polarity": conf_polarity,
            "direct_contradiction": is_direct_contradiction,
        })

    return len(details) > 0, details


def assess_evidence(
    evidence: dict[str, Any],
    now: Optional[datetime] = None,
    weights: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Assess disruption evidence and route to a canonical action.

    Decision gates (in order):
        A. Future observation timestamp      -> VERIFY (invalid_timestamp)
        B. Validity window ends before start -> VERIFY (invalid_validity_window)
        C. Expired validity window           -> VERIFY (expired)
        D. Contradictory claims              -> WARN  (conflicting)
        E. Score >= repair threshold         -> REPAIR (strong_evidence)
        F. Score >= verify threshold         -> VERIFY (uncertain)
        G. Otherwise                         -> RETAIN (weak_evidence)
    """
    settings = get_settings()
    if not isinstance(evidence, dict):
        raise ValueError("Evidence must be provided as a dictionary.")

    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)

    source = evidence.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Evidence source must be a non-empty string.")
    source = source.strip()

    confidence = bounded_score(evidence.get("confidence"), "confidence")
    source_reliability = bounded_score(evidence.get("source_reliability", 0.5), "source_reliability")
    location_relevance = bounded_score(evidence.get("location_relevance", 1.0), "location_relevance")

    observed_at = parse_timestamp(evidence.get("observed_at"), "observed_at")
    valid_until_val = evidence.get("valid_until")
    valid_until = parse_timestamp(valid_until_val, "valid_until") if valid_until_val else None

    disruption_type = str(evidence.get("disruption_type", "default")).strip().casefold()
    freshness, elapsed_hours, half_life = calculate_freshness(observed_at, now, event_type=disruption_type)

    corroborating_raw = evidence.get("corroborating_sources") or []
    independent_sources, provenance_log = filter_independent_corroboration(source, corroborating_raw)
    saturation = max(1, settings.evidence_corroboration_saturation)
    corroboration_score = min(1.0, len(independent_sources) / float(saturation))

    claim = str(evidence.get("claim", "")).strip()
    conflicting_raw = evidence.get("conflicting_claims") or []
    has_conflicts, conflict_details = assess_conflicts(claim, conflicting_raw)

    w = weights or settings.feature_weights
    evidence_score = round(
        w["confidence"] * confidence
        + w["source_reliability"] * source_reliability
        + w["freshness"] * freshness
        + w["corroboration"] * corroboration_score
        + w["location_relevance"] * location_relevance,
        4,
    )

    components = {
        "reported_confidence": round(confidence, 4),
        "source_reliability": round(source_reliability, 4),
        "recency_score": round(freshness, 4),
        "freshness_score": round(freshness, 4),
        "corroboration_score": round(corroboration_score, 4),
        "location_relevance": round(location_relevance, 4),
        "evidence_score": evidence_score,
        "age_hours": round(elapsed_hours, 2),
        "half_life_hours": half_life,
        "corroborating_source_count": len(independent_sources),
        "raw_corroborating_count": len(corroborating_raw),
        "conflict_count": len(conflict_details),
    }

    def _result(status: str, decision: str, codes: list[str], reason: str) -> dict[str, Any]:
        """Build a uniform assessment result."""
        return {
            "status": status,
            "decision": decision,
            "selected_action": decision.upper(),
            "reason_codes": codes,
            "reason": reason,
            "components": components,
            "policy_version": POLICY_VERSION,
            "provenance": provenance_log,
            "conflicts": conflict_details,
        }

    # Gate A: future timestamps are logically invalid.
    if observed_at > now:
        return _result(
            "invalid_timestamp", "verify", ["FUTURE_OBSERVATION_TIME"],
            "The report timestamp is in the future. Requires timestamp verification.",
        )

    # Gate B: validity window starts after it expires.
    if valid_until is not None and valid_until < observed_at:
        return _result(
            "invalid_validity_window", "verify", ["EXPIRED_BEFORE_OBSERVATION"],
            "The report expires before its observation timestamp. Logically invalid window.",
        )

    # Gate C: expired validity window.
    if valid_until is not None and valid_until < now:
        return _result(
            "expired", "verify", ["VALIDITY_WINDOW_EXPIRED"],
            "The evidence validity window has expired. Retrieve current information before repairing.",
        )

    # Gate D: contradictory claims force a warning.
    if has_conflicts:
        return _result(
            "conflicting", "warn", ["CONTRADICTORY_CLAIMS_DETECTED"],
            "Conflicting claims exist between reports. Do not automatically repair until verified.",
        )

    # Gate E: strong evidence can repair.
    if evidence_score >= settings.evidence_repair_threshold:
        return _result(
            "strong_evidence", "repair", ["EVIDENCE_SCORE_EXCEEDS_THRESHOLD"],
            f"Evidence score {evidence_score:.2f} meets the repair threshold "
            f"({settings.evidence_repair_threshold}).",
        )

    # Gate F: uncertain evidence requires verification.
    if evidence_score >= settings.evidence_verify_threshold:
        return _result(
            "uncertain", "verify", ["EVIDENCE_SCORE_UNCERTAIN"],
            f"Evidence score {evidence_score:.2f} is uncertain "
            f"[{settings.evidence_verify_threshold}, {settings.evidence_repair_threshold}). "
            "Additional verification recommended.",
        )

    # Gate G: weak evidence retains the current plan.
    return _result(
        "weak_evidence", "retain", ["INSUFFICIENT_EVIDENCE"],
        f"Evidence score {evidence_score:.2f} is weak (< {settings.evidence_verify_threshold}). "
        "Retain current plan.",
    )
