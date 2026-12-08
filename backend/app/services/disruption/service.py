"""Disruption report ingestion and evidence/decision persistence.

Every submitted report is persisted before processing. Evidence assessments
and decision records are stored with full component breakdowns so the complete
decision and evidence history remains auditable.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.decision import DecisionRecord
from app.models.disruption import DisruptionReport, DisruptionType
from app.models.evidence import EvidenceAssessment, EvidenceSource, EvidenceProvenance
from app.models.trip import Trip
from app.schemas.disruption import EvidenceInput
from app.core.uuid_utils import parse_uuid
from app.services.evidence.assessment_engine import (
    assess_evidence,
    detect_claim_polarity,
    extract_provenance_root,
    parse_timestamp,
)

logger = logging.getLogger(__name__)


def persist_report(
    session: Session,
    trip: Trip,
    payload: EvidenceInput,
    *,
    workflow_id: Optional[str] = None,
) -> DisruptionReport:
    """Persist a submitted disruption report (before any processing)."""
    data = payload.model_dump()
    observed_at = parse_timestamp(data["observed_at"], "observed_at")
    valid_until = (
        parse_timestamp(data["valid_until"], "valid_until")
        if data.get("valid_until") else None
    )

    report = DisruptionReport(
        trip_id=trip.id,
        disruption_type=payload.disruption_type.value
        if hasattr(payload.disruption_type, "value") else str(payload.disruption_type),
        affected_day=payload.affected_day,
        affected_activity_index=payload.affected_activity_index,
        source=payload.source.strip(),
        source_id=payload.source_id,
        provenance_group=payload.provenance_group,
        observed_at=observed_at,
        valid_until=valid_until,
        reported_confidence=payload.confidence,
        source_reliability=payload.source_reliability,
        location_relevance=payload.location_relevance,
        claim=payload.claim,
        corroborating_sources=payload.corroborating_sources,
        conflicting_claims=payload.conflicting_claims,
        location_latitude=payload.location_latitude,
        location_longitude=payload.location_longitude,
        status="ingested",
        workflow_id=parse_uuid(workflow_id),
    )
    session.add(report)
    session.flush()

    # Persist the primary evidence record (normalized).
    primary = EvidenceSource(
        trip_id=trip.id,
        disruption_report_id=report.id,
        source_name=payload.source.strip(),
        source_id=payload.source_id,
        provenance_group=payload.provenance_group,
        provenance_root=extract_provenance_root(payload.source.strip()),
        provenance=EvidenceProvenance.SUBMITTED.value,
        is_independent=True,
        reliability=payload.source_reliability,
        observed_at=observed_at,
        claim=payload.claim,
        polarity=detect_claim_polarity(payload.claim),
        raw_payload={"corroborating_sources": payload.corroborating_sources,
                    "conflicting_claims": payload.conflicting_claims},
    )
    session.add(primary)
    session.flush()

    logger.info(
        "Persisted disruption report %s (type=%s) for trip %s.",
        report.id, report.disruption_type, trip.id,
    )
    return report


def persist_assessment(
    session: Session,
    trip_id: str,
    report_id: Optional[str],
    assessment: dict[str, Any],
    *,
    verification_run_id: Optional[str] = None,
) -> EvidenceAssessment:
    """Persist one evidence assessment with its component breakdown."""
    row = EvidenceAssessment(
        trip_id=parse_uuid(trip_id),
        disruption_report_id=parse_uuid(report_id),
        verification_run_id=parse_uuid(verification_run_id),
        evidence_score=assessment.get("components", {}).get("evidence_score", 0.0),
        status=assessment.get("status", "unknown"),
        decision=assessment.get("decision", "retain"),
        reason_codes=assessment.get("reason_codes", []),
        reason=assessment.get("reason"),
        components=assessment.get("components", {}),
        conflicts=assessment.get("conflicts"),
        provenance_log=assessment.get("provenance"),
        policy_version=assessment.get("policy_version", "unknown"),
    )
    session.add(row)
    session.flush()
    return row


def persist_decision(
    session: Session,
    trip_id: str,
    report_id: Optional[str],
    decision: dict[str, Any],
) -> DecisionRecord:
    """Persist one hybrid decision record with explanations."""
    row = DecisionRecord(
        trip_id=parse_uuid(trip_id),
        disruption_report_id=parse_uuid(report_id),
        final_action=decision["final_action"],
        rule_decision=decision.get("rule_decision", decision["final_action"]),
        ml_recommendation=decision.get("ml_recommendation"),
        ml_available=decision.get("ml_available", False),
        safety_override=decision.get("safety_override", False),
        reason_codes=decision.get("reason_codes", []),
        explanation=decision.get("explanation"),
        evidence_score=decision.get("components", {}).get("evidence_score"),
        components=decision.get("components"),
        evidence_references=decision.get("evidence_references"),
        policy_version=decision.get("policy_version", "unknown"),
        model_version=decision.get("model_version"),
    )
    session.add(row)
    session.flush()
    return row


def mark_report_status(session: Session, report: DisruptionReport, status: str) -> None:
    """Update the report's processing status."""
    report.status = status
    session.flush()


def list_reports(session: Session, trip_id: str) -> list[DisruptionReport]:
    """List disruption reports for a trip."""
    return list(session.scalars(
        select(DisruptionReport)
        .where(DisruptionReport.trip_id == trip_id)
        .order_by(DisruptionReport.created_at.desc())
    ))


def get_decision_history(session: Session, trip_id: str) -> list[DecisionRecord]:
    """Return decision records for a trip."""
    return list(session.scalars(
        select(DecisionRecord)
        .where(DecisionRecord.trip_id == trip_id)
        .order_by(DecisionRecord.decided_at.desc())
    ))


def utc_now() -> datetime:
    """Current UTC time."""
    return datetime.now(timezone.utc)
