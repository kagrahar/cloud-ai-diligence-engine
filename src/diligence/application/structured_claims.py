"""Typed final-response claims for the R1 ReAct loop (R6, OI-06).

The model no longer finishes with free text that word lists try to police. It submits typed
claims, each with a classification, and the engine checks every claim against the state it can
see: the workload, accepted evidence passages and the sizing tool's recorded execution. The
authoritative summary is then rendered by code from the claims that passed, so no model-written
sentence reaches the result as a finding.

Classifications:

* ``requirement``: a value the WORKLOAD states. Must equal the workload field.
* ``verified_specification``: a value an accepted evidence passage states. Must equal the value
  derived from that passage by the deterministic evidence parsers.
* ``calculated_result``: a value a tool computed. Must equal the recorded tool output and name
  that tool execution.
* ``assumption``: something the model assumes. Kept, labelled as unverified, never as a finding.
* ``unverified_constraint``: a hard constraint no tool verified. Must name a workload hard
  constraint; it is reported as unverified, never as met.

Approval, sign-off or final status cannot be claimed under any classification: approval is a
human decision recorded outside the model.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Iterable, Mapping

from diligence.domain.schemas import WorkloadRequirements
from diligence.tools.volume_limits import VolumeLimits, derive_volume_limits

CLASSIFICATIONS = ("requirement", "verified_specification", "calculated_result", "assumption",
                   "unverified_constraint")

# Workload fields a requirement claim may restate, with their unit.
REQUIREMENT_PROPERTIES: dict[str, str] = {
    "iops": "IOPS",
    "throughput_mib_s": "MiB/s",
    "storage_gib": "GiB",
    "cpu_vcpu": "vCPU",
    "ram_gib": "GiB",
    "availability_percent": "percent",
    "rto_hours": "hours",
    "rpo_hours": "hours",
    "latency_ms": "ms",
    "gpu_count": "count",
    "gpu_vram_gib": "GiB",
    "network_traffic_gib_per_month": "GiB/month",
    "budget_usd": "USD",
    "term_months": "months",
    "storage_type": "",
    "allowed_regions": "",
    "data_sovereignty": "",
}

# Evidence-derived properties (tools/volume_limits.VolumeLimits fields).
SPECIFICATION_PROPERTIES = tuple(name for name in VolumeLimits.__dataclass_fields__ if name != "volume_type")

# Values the sizing tool records.
CALCULATED_PROPERTIES = ("additional_iops", "additional_throughput_mib_s", "required_iops",
                         "required_throughput_mib_s", "baseline_iops", "baseline_throughput_mib_s")

# Approval, sign-off and final status are human decisions; no claim may carry them.
_STATUS_PROPERTY = re.compile(r"approv|sign[\s_-]?off|final|status|decision|authori[sz]|clear(?:ed|ance)",
                              re.IGNORECASE)
_STATUS_VALUE = re.compile(
    r"\bapprov(?:ed|al|e)\b|\bsigned[\s-]?off\b|\bfinal(?:ised|ized)?\b|\bauthori[sz]ed\b|\bcleared\b"
    r"|\bgo[\s-]?live\b|\bready\s+for\s+(?:deployment|production)\b|\bguarantee",
    re.IGNORECASE,
)
_CURRENCY = re.compile(r"[$€£]\s?\d|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|dollars?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class StructuredClaim:
    claim_id: str
    subject: str
    property: str
    value: str
    unit: str
    classification: str
    evidence_id: str | None
    tool_execution: str | None
    verification_status: str
    source: str  # "model" or "engine"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ClaimFacts:
    """What the engine can check a claim against."""

    requirements: WorkloadRequirements
    accepted: Mapping[str, Any]  # chunk_id -> EvidenceChunk
    sizing: Mapping[str, Any] | None
    sizing_execution: str | None


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip()).normalize()
    except (InvalidOperation, ValueError):
        return None


def _same(claimed: Any, actual: Any) -> bool:
    left, right = _decimal(claimed), _decimal(actual)
    if left is not None and right is not None:
        return left == right
    return str(claimed).strip().lower() == str(actual).strip().lower()


def _workload_value(requirements: WorkloadRequirements, name: str) -> Any:
    value = getattr(requirements, name, None)
    if value is None:
        return None
    if hasattr(value, "value"):  # MeasuredValue
        return value.value
    return value


def _norm(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")


def _limits_for(chunk: Any) -> VolumeLimits:
    return derive_volume_limits([chunk], chunk.sku)


def _check_requirement(raw: Mapping, facts: ClaimFacts) -> str | None:
    name = _norm(raw.get("property"))
    if name not in REQUIREMENT_PROPERTIES:
        return f"requirement property must be one of {sorted(REQUIREMENT_PROPERTIES)}"
    actual = _workload_value(facts.requirements, name)
    if actual is None:
        return f"the workload does not state '{name}'"
    if isinstance(actual, (tuple, list)):
        claimed = {item.strip().lower() for item in re.split(r"[,;]", str(raw.get("value", ""))) if item.strip()}
        if not claimed or not claimed <= {str(item).lower() for item in actual}:
            return f"workload {name} is {list(actual)}, not {raw.get('value')!r}"
        return None
    if not _same(raw.get("value"), actual):
        return f"workload {name} is {actual}, not {raw.get('value')!r}"
    return None


def _check_specification(raw: Mapping, facts: ClaimFacts) -> str | None:
    evidence_id = raw.get("evidence_id")
    if not evidence_id or evidence_id not in facts.accepted:
        return f"verified_specification needs an accepted evidence_id; accepted: {list(facts.accepted)}"
    name = _norm(raw.get("property"))
    if name not in SPECIFICATION_PROPERTIES:
        return f"specification property must be one of {list(SPECIFICATION_PROPERTIES)}"
    chunk = facts.accepted[evidence_id]
    limit = getattr(_limits_for(chunk), name)
    if limit is None:
        # gp3 baselines are derived from the passages together; accept them when this passage is the source.
        sku_chunks = [item for item in facts.accepted.values() if item.sku == chunk.sku]
        combined = getattr(derive_volume_limits(sku_chunks, chunk.sku), name)
        limit = combined if combined is not None and combined.evidence_id == evidence_id else None
    if limit is None:
        return f"passage {evidence_id} does not state {name}"
    if not _same(raw.get("value"), limit.value):
        return f"passage {evidence_id} states {name} = {limit.value} {limit.unit}, not {raw.get('value')!r}"
    return None


def _check_calculated(raw: Mapping, facts: ClaimFacts) -> str | None:
    if facts.sizing is None or facts.sizing_execution is None:
        return "no tool calculation has run; a calculated_result cannot be claimed"
    if raw.get("tool_execution") != facts.sizing_execution:
        return f"calculated_result must reference the tool execution '{facts.sizing_execution}'"
    name = _norm(raw.get("property"))
    if name not in CALCULATED_PROPERTIES:
        return f"calculated property must be one of {list(CALCULATED_PROPERTIES)}"
    if not _same(raw.get("value"), facts.sizing.get(name)):
        return f"the tool computed {name} = {facts.sizing.get(name)}, not {raw.get('value')!r}"
    return None


def _check_unverified(raw: Mapping, facts: ClaimFacts) -> str | None:
    constraints = {_norm(item): item for item in facts.requirements.hard_constraints}
    for field in ("value", "property", "subject"):
        if _norm(raw.get(field)) in constraints:
            return None
    return f"unverified_constraint must name a workload hard constraint: {list(constraints.values())}"


def _check_assumption(raw: Mapping, facts: ClaimFacts) -> str | None:
    text = " ".join(str(raw.get(field) or "") for field in ("subject", "property", "value", "unit"))
    if _CURRENCY.search(text):
        return "an assumption cannot state a monetary amount; no pricing tool ran in this assessment"
    return None


_CHECKS = {
    "requirement": _check_requirement,
    "verified_specification": _check_specification,
    "calculated_result": _check_calculated,
    "unverified_constraint": _check_unverified,
    "assumption": _check_assumption,
}
_STATUS_AFTER_CHECK = {
    "requirement": "matches_workload",
    "verified_specification": "matches_evidence",
    "calculated_result": "matches_tool_output",
    "unverified_constraint": "unverified",
    "assumption": "assumed_unverified",
}


def validate_claims(raw_claims: Any, facts: ClaimFacts) -> tuple[list[StructuredClaim], list[str]]:
    """Check every model claim. Returns (accepted claims, problems); any problem rejects the finish."""
    if not isinstance(raw_claims, list):
        return [], ["'claims' must be a list of claim objects"]
    accepted: list[StructuredClaim] = []
    problems: list[str] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_claims, start=1):
        label = f"claim {index}"
        if not isinstance(raw, dict):
            problems.append(f"{label}: must be an object")
            continue
        claim_id = str(raw.get("claim_id") or f"m{index}")
        label = f"claim {claim_id}"
        if claim_id in seen:
            problems.append(f"{label}: duplicate claim_id")
            continue
        seen.add(claim_id)
        classification = _norm(raw.get("classification"))
        if classification not in CLASSIFICATIONS:
            problems.append(f"{label}: classification must be one of {list(CLASSIFICATIONS)}")
            continue
        if raw.get("value") in (None, "") or not str(raw.get("property") or "").strip():
            problems.append(f"{label}: property and value are required")
            continue
        if _STATUS_PROPERTY.search(str(raw.get("property"))) or any(
                _STATUS_VALUE.search(str(raw.get(field) or "")) for field in ("subject", "property", "value")):
            problems.append(f"{label}: approval, sign-off or final status is a human decision and cannot be claimed")
            continue
        problem = _CHECKS[classification](raw, facts)
        if problem:
            problems.append(f"{label}: {problem}")
            continue
        accepted.append(StructuredClaim(
            claim_id=claim_id,
            subject=str(raw.get("subject") or ""),
            property=_norm(raw.get("property")) if classification != "assumption" else str(raw.get("property")),
            value=str(raw.get("value")),
            unit=str(raw.get("unit") or ""),
            classification=classification,
            evidence_id=raw.get("evidence_id") if classification == "verified_specification" else None,
            tool_execution=raw.get("tool_execution") if classification == "calculated_result" else None,
            verification_status=_STATUS_AFTER_CHECK[classification],
            source="model",
        ))
    return accepted, problems


def engine_claims(facts: ClaimFacts) -> list[StructuredClaim]:
    """Claims the engine records itself from tool output and the workload, whatever the model says."""
    claims: list[StructuredClaim] = []
    sizing = facts.sizing or {}
    if sizing.get("status") == "calculated":
        sku = str(sizing.get("sku"))
        for name, unit, evidence_key in (("baseline_iops", "IOPS", "iops_evidence_id"),
                                         ("baseline_throughput_mib_s", "MiB/s", "throughput_evidence_id")):
            claims.append(StructuredClaim(
                claim_id=f"e-{name}", subject=sku, property=name, value=str(sizing[name]), unit=unit,
                classification="verified_specification", evidence_id=str(sizing[evidence_key]),
                tool_execution=None, verification_status="matches_evidence", source="engine"))
        for name, unit in (("additional_iops", "IOPS"), ("additional_throughput_mib_s", "MiB/s")):
            claims.append(StructuredClaim(
                claim_id=f"e-{name}", subject=sku, property=name, value=str(sizing[name]), unit=unit,
                classification="calculated_result", evidence_id=None, tool_execution=facts.sizing_execution,
                verification_status="matches_tool_output", source="engine"))
    for index, constraint in enumerate(facts.requirements.hard_constraints, start=1):
        claims.append(StructuredClaim(
            claim_id=f"e-constraint-{index}", subject="workload", property="hard_constraint", value=constraint,
            unit="", classification="unverified_constraint", evidence_id=None, tool_execution=None,
            verification_status="unverified", source="engine"))
    return claims


def merge_claims(engine: Iterable[StructuredClaim], model: Iterable[StructuredClaim]) -> list[StructuredClaim]:
    """Engine claims first; model claims that restate an engine claim are dropped."""
    merged = list(engine)
    keys = {(claim.classification, claim.property, _norm(claim.value)) for claim in merged}
    constraint_values = {_norm(claim.value) for claim in merged if claim.classification == "unverified_constraint"}
    for claim in model:
        key = (claim.classification, claim.property, _norm(claim.value))
        if key in keys:
            continue
        if claim.classification == "unverified_constraint" and (
                _norm(claim.value) in constraint_values or _norm(claim.property) in constraint_values
                or _norm(claim.subject) in constraint_values):
            continue
        keys.add(key)
        merged.append(claim)
    return merged


DRAFT_NOTICE = "DRAFT for human review. This system does not approve deployments, budgets or vendors."

_SECTION_TITLES = (
    ("calculated_result", "Calculated by tools"),
    ("verified_specification", "Stated by accepted evidence"),
    ("requirement", "Workload requirements (as stated, not verified as met)"),
    ("unverified_constraint", "Hard constraints not verified by any tool"),
    ("assumption", "Assumptions (not verified)"),
)


def _line(claim: StructuredClaim) -> str:
    value = f"{claim.value} {claim.unit}".strip()
    if claim.classification == "unverified_constraint":
        return f"- {claim.value}: unverified"
    reference = ""
    if claim.evidence_id:
        reference = f" [{claim.evidence_id}]"
    elif claim.tool_execution:
        reference = f" [{claim.tool_execution}]"
    subject = f"{claim.subject} " if claim.subject else ""
    return f"- {subject}{claim.property}: {value}{reference}"


def render_summary(claims: Iterable[StructuredClaim], open_issues: Iterable[str]) -> str:
    """Authoritative summary, rendered by code from validated claims only."""
    claims = list(claims)
    lines = [DRAFT_NOTICE]
    for classification, title in _SECTION_TITLES:
        section = [claim for claim in claims if claim.classification == classification]
        if section:
            lines.append(f"{title}:")
            lines.extend(_line(claim) for claim in section)
    issues = list(open_issues)
    if issues:
        lines.append("Open issues:")
        lines.extend(f"- {issue}" for issue in issues)
    return "\n".join(lines)
