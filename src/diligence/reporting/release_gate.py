from dataclasses import dataclass

from diligence.reporting.memo import DiligenceMemo


@dataclass(frozen=True)
class ReleaseDecision:
    status: str
    reason: str


def validate_release(
    memo: DiligenceMemo,
    *,
    verified_material_claim_ids: tuple[str, ...],
) -> ReleaseDecision:
    material_claim_ids = tuple(
        claim_id
        for finding in memo.findings
        if (claim_id := finding.split("[")[-1].rstrip("]"))
    )
    missing = tuple(
        claim_id for claim_id in material_claim_ids
        if claim_id not in verified_material_claim_ids
    )
    if missing:
        return ReleaseDecision(
            status="blocked",
            reason=f"Unverified material evidence IDs: {', '.join(missing)}",
        )
    return ReleaseDecision(status="allowed", reason="Material findings have evidence coverage")


def validate_human_approval(
    *,
    case_id: str,
    case_version: str,
    approved_case_id: str,
    approved_case_version: str,
) -> bool:
    if case_id != approved_case_id:
        raise PermissionError("Approval case ID mismatch")
    if case_version != approved_case_version:
        raise PermissionError("Approval invalidated by a material case-version change")
    return True
