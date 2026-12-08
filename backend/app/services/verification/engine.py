"""Nine-stage verification workflow engine.

Stages (preserved from the reference implementation):
 1. Identify unresolved claims.
 2. Select appropriate configured source adapters.
 3. Query relevant sources.
 4. Normalize returned evidence.
 5. Match evidence to the destination, place, and time.
 6. Identify corroboration and conflicting claims.
 7. Recalculate the evidence assessment.
 8. Re-run the decision policy.
 9. Record and return the verification outcome.

Every attempted, successful, and unavailable provider is recorded.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.models.verification import AdapterStatus, VerificationRun, VerificationSource
from app.services.evidence.assessment_engine import assess_evidence
from app.services.verification.adapters import build_adapter_registry

logger = logging.getLogger(__name__)


async def verify_disruption(
    session: Session,
    *,
    trip_id: str,
    evidence: dict[str, Any],
    destination: str,
    target_activity: dict[str, Any],
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Execute the full nine-stage verification workflow for a claim.

    Returns:
        The verification outcome including per-adapter records, the augmented
        evidence, the updated assessment, and the audit log.
    """
    settings = get_settings()
    if now is None:
        now = datetime.now(timezone.utc)

    from app.core.uuid_utils import parse_uuid

    run = VerificationRun(
        trip_id=parse_uuid(trip_id),
        status="running",
        started_at=now,
    )
    session.add(run)
    session.flush()

    audit_log: list[str] = []
    audit_log.append("Step 1: Identified unresolved disruption claim.")

    disruption_type = str(evidence.get("disruption_type", "default")).strip().casefold()

    adapters = [a for a in build_adapter_registry() if a.applies_to(disruption_type)]
    audit_log.append(
        f"Step 2: Selected {len(adapters)} adapter(s) for disruption type '{disruption_type}'."
    )

    attempted: list[str] = []
    successful: list[str] = []
    unavailable: list[str] = []
    retrieved_evidence: list[dict[str, Any]] = []

    for adapter in adapters:
        attempted.append(adapter.name)
        source_row = VerificationSource(
            verification_run_id=run.id,
            adapter_name=adapter.name,
            adapter_type=adapter.adapter_type,
            is_simulated=adapter.is_simulated,
            reliability=adapter.reliability,
            status=AdapterStatus.SKIPPED.value,
            query={
                "destination": destination,
                "disruption_type": disruption_type,
                "target": str(target_activity.get("title")),
            },
        )
        session.add(source_row)
        try:
            result = await adapter.query(destination, target_activity, disruption_type, evidence)
            if result:
                retrieved_evidence.append(result)
                successful.append(adapter.name)
                source_row.status = AdapterStatus.SUCCESS.value
                source_row.retrieved_evidence = result
                audit_log.append(
                    f"Step 3-4: Retrieved normalized evidence from {adapter.name}."
                )
            else:
                source_row.status = AdapterStatus.SUCCESS.value
                source_row.retrieved_evidence = {"note": "No relevant evidence returned."}
                audit_log.append(f"Step 3-4: {adapter.name} returned no relevant evidence.")
        except ProviderUnavailableError as exc:
            unavailable.append(adapter.name)
            source_row.status = AdapterStatus.UNAVAILABLE.value
            source_row.error = str(exc)[:500]
            audit_log.append(f"Step 3: {adapter.name} unavailable: {exc}")
        except Exception as exc:  # noqa: BLE001 - adapter errors recorded per source
            unavailable.append(adapter.name)
            source_row.status = AdapterStatus.ERROR.value
            source_row.error = f"{type(exc).__name__}: {exc}"[:500]
            audit_log.append(f"Step 3: {adapter.name} errored: {exc}")
        session.flush()

    # Step 5: match evidence to destination/place/time (all adapters receive
    # the destination and the exact target activity, so returned evidence is
    # already scoped). Corroboration merge follows.
    if not retrieved_evidence:
        audit_log.append("Steps 5-9: No verification sources returned usable evidence.")
        updated_assessment = assess_evidence(evidence, now=now)
        run.status = "sources_unavailable"
        run.resolved = False
        run.final_decision = updated_assessment["decision"]
        run.attempted_providers = attempted
        run.successful_providers = successful
        run.unavailable_providers = unavailable
        run.evidence_references = []
        run.audit_log = audit_log
        run.updated_assessment = updated_assessment
        run.finished_at = datetime.now(timezone.utc)
        session.flush()
        return {
            "verification_run_id": str(run.id),
            "verification_status": "sources_unavailable",
            "queries_attempted": attempted,
            "sources_found": [],
            "unavailable_sources": unavailable,
            "audit_log": audit_log,
            "updated_assessment": updated_assessment,
            "resolved": False,
        }

    # Step 6: merge corroboration (with provenance re-filtering downstream).
    augmented = dict(evidence)
    existing = list(evidence.get("corroborating_sources") or [])
    new_sources = [item["source"] for item in retrieved_evidence]
    augmented["corroborating_sources"] = list(dict.fromkeys(existing + new_sources))
    if any(item.get("is_simulated") for item in retrieved_evidence):
        augmented["simulated_corroboration_used"] = True

    # Authoritative official confirmation lifts confidence — but simulated
    # adapters are excluded from that privilege.
    has_authoritative = any(
        not item.get("is_simulated") and float(item.get("reliability", 0)) >= 0.9
        for item in retrieved_evidence
    )
    if has_authoritative:
        current_conf = float(evidence.get("confidence", 0.5))
        augmented["confidence"] = min(1.0, max(current_conf, 0.92))
        augmented["source_reliability"] = max(
            float(evidence.get("source_reliability", 0.5)), 0.90
        )

    # Step 7: recalculate the evidence assessment.
    audit_log.append(
        f"Step 7: Recalculating evidence assessment with {len(new_sources)} new source(s)."
    )
    updated_assessment = assess_evidence(augmented, now=now)

    # Step 8-9: re-run decision policy happens in the caller (decision engine);
    # here we record the outcome and finish the run.
    audit_log.append(
        f"Step 8-9: Verification completed; updated decision candidate: "
        f"'{updated_assessment['decision']}'."
    )

    resolved = updated_assessment["decision"] in ("repair", "retain", "warn")
    run.status = "success"
    run.resolved = resolved
    run.final_decision = updated_assessment["decision"]
    run.attempted_providers = attempted
    run.successful_providers = successful
    run.unavailable_providers = unavailable
    run.evidence_references = [item["source"] for item in retrieved_evidence]
    run.audit_log = audit_log
    run.updated_assessment = updated_assessment
    run.finished_at = datetime.now(timezone.utc)
    session.flush()

    logger.info(
        "Verification run for trip %s: status=%s, successful=%s, unavailable=%s.",
        trip_id, run.status, len(successful), len(unavailable),
    )

    return {
        "verification_run_id": str(run.id),
        "verification_status": "success",
        "queries_attempted": attempted,
        "sources_found": new_sources,
        "unavailable_sources": unavailable,
        "simulated_sources_used": [i["source"] for i in retrieved_evidence if i.get("is_simulated")],
        "audit_log": audit_log,
        "original_evidence": evidence,
        "augmented_evidence": augmented,
        "updated_assessment": updated_assessment,
        "resolved": resolved,
    }
