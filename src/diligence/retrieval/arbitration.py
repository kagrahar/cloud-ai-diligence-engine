from dataclasses import dataclass


@dataclass(frozen=True)
class ArbitrationResult:
    status: str
    reason: str
    conflict_ids: tuple[str, ...] = ()


def arbitrate_conflicts(claims: list[tuple[str, object, str]]) -> ArbitrationResult:
    grouped: dict[str, set[object]] = {}
    for _evidence_id, value, parameter in claims:
        grouped.setdefault(parameter.lower(), set()).add(value)

    conflicts: list[str] = []
    for evidence_id, _value, parameter in claims:
        if len(grouped[parameter.lower()]) > 1 and evidence_id not in conflicts:
            conflicts.append(evidence_id)

    if conflicts:
        ordered = tuple(conflicts)
        return ArbitrationResult(
            status="escalate",
            reason="Conflicting material claims require corroboration and human review",
            conflict_ids=ordered,
        )
    return ArbitrationResult(status="resolved", reason="No conflicting material claims detected")


def arbitrate_missing(evidence: list[object], material_claim: str) -> ArbitrationResult:
    if evidence:
        return ArbitrationResult(status="resolved", reason="Applicable evidence is available")
    return ArbitrationResult(
        status="escalate",
        reason=f"Missing evidence for material claim: {material_claim}",
    )
