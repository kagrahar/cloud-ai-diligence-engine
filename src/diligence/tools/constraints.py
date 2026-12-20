"""Hard-constraint evaluation for an architecture candidate.

Every check returns pass, fail or unknown. A check passes only when a deterministic calculation or
authoritative evidence shows it; anything that would need evidence the system does not hold (an
SLA, a restore time, a latency measurement) is "unknown", never "pass".
"""

from __future__ import annotations

from decimal import Decimal
import re

from diligence.domain.architecture import (
    CandidateTCO,
    CapacityLine,
    ConstraintResult,
    ResilienceTopology,
    StorageConfig,
)
from diligence.domain.schemas import WorkloadRequirements
from diligence.tools.architecture_sizing import effective_gpu_memory
from diligence.tools.volume_limits import LimitValue, VolumeLimits

# Region -> legal jurisdiction for data residency. Only AWS commercial region prefixes are mapped;
# anything else is unknown rather than guessed.
_JURISDICTION_PREFIXES = {"us-": "US", "eu-": "EU"}

_CAPACITY_CATEGORY = {
    "vcpu": "capacity", "memory": "capacity", "gpu_count": "capacity", "gpu_memory_per_gpu": "capacity",
    "storage": "capacity", "volume_iops": "performance", "volume_throughput": "performance",
    "instance_ebs_throughput": "performance",
}
_UNKNOWN_CAPACITY_REASON = {
    "volume_throughput": "volume throughput at the provisioned IOPS level is not evidenced",
    "instance_ebs_throughput": "instance EBS bandwidth is published only as a burst ('Up to') value; sustained bandwidth is not evidenced",
}


def jurisdiction(region: str) -> str | None:
    for prefix, name in _JURISDICTION_PREFIXES.items():
        if region.startswith(prefix):
            return name
    return None


def required_jurisdictions(requirements: WorkloadRequirements) -> frozenset[str] | None:
    """Jurisdictions every data region must belong to, from residency hard constraints and sovereignty."""
    required: set[str] | None = None
    for text in requirements.hard_constraints:
        if match := re.fullmatch(r"\s*([a-z]{2})\s+data residency\s*", text.lower()):
            name = match.group(1).upper()
            required = {name} if required is None else required & {name}
    if requirements.data_sovereignty:
        permitted = set(requirements.data_sovereignty)
        required = permitted if required is None else required & permitted
    return None if required is None else frozenset(required)


def requirement_open_issues(requirements: WorkloadRequirements) -> tuple[str, ...]:
    """Interpretation choices the workload did not state; each needs human confirmation."""
    issues = []
    if requirements.budget_usd is not None and (requirements.budget_period is None
                                                 or requirements.budget_cost_view is None):
        period, view = budget_basis(requirements)
        issues.append(f"budget basis not stated: compared as {period} {view} cost; "
                      "confirm budget_period and budget_cost_view")
    if requirements.gpu_count:
        if requirements.gpu_memory_scope is None:
            issues.append("gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); "
                          "confirm whether the model is split across GPUs")
        elif requirements.gpu_memory_scope == "aggregate" and requirements.gpu_model_sharding_supported is not True:
            issues.append("gpu_memory_scope=aggregate requires gpu_model_sharding_supported=true; "
                          "requirement applied per GPU until the serving stack's model sharding is confirmed")
    return tuple(issues)


def _capacity_checks(lines: tuple[CapacityLine, ...]) -> list[ConstraintResult]:
    results = []
    for line in lines:
        name = f"{line.dimension} >= {line.required} {line.unit}"
        category = _CAPACITY_CATEGORY.get(line.dimension, "capacity")
        if line.provisioned is None:
            results.append(ConstraintResult(constraint=name, category=category, status="unknown",
                                            detail=_UNKNOWN_CAPACITY_REASON.get(line.dimension, "provisioned value unknown")))
        else:
            status = "pass" if line.provisioned >= line.required else "fail"
            results.append(ConstraintResult(constraint=name, category=category, status=status,
                                            detail=f"provisioned {line.provisioned} {line.unit}"))
    return results


def _limit(name: str, limit: LimitValue | None, actual: Decimal, compare_max: bool = True) -> ConstraintResult:
    if limit is None:
        return ConstraintResult(constraint=name, category="limit", status="unknown",
                                detail="limit not stated by any authoritative evidence passage")
    ok = actual <= limit.value if compare_max else actual >= limit.value
    return ConstraintResult(constraint=name, category="limit", status="pass" if ok else "fail",
                            detail=f"value {actual} vs evidenced limit {limit.value} {limit.unit}",
                            evidence_ids=(limit.evidence_id,))


def _volume_limit_checks(storage: StorageConfig, limits: VolumeLimits) -> list[ConstraintResult]:
    size = Decimal(storage.size_gib_per_volume)
    iops = Decimal(storage.provisioned_iops_per_volume)
    checks = [
        _limit(f"{storage.volume_type} volume size >= minimum", limits.min_size_gib, size, compare_max=False),
        _limit(f"{storage.volume_type} volume size <= maximum", limits.max_size_gib, size),
        _limit(f"{storage.volume_type} IOPS per volume <= maximum", limits.max_iops, iops),
    ]
    ratio = limits.iops_per_gib
    checks.append(_limit(
        f"{storage.volume_type} IOPS <= IOPS-per-GiB ratio x size",
        None if ratio is None else LimitValue(ratio.value * size, "IOPS", ratio.evidence_id), iops))
    if storage.provisioned_throughput_mib_s_per_volume is not None:
        throughput = Decimal(storage.provisioned_throughput_mib_s_per_volume)
        checks.append(_limit(f"{storage.volume_type} throughput per volume <= maximum",
                             limits.max_throughput_mib_s, throughput))
        per_iops = limits.throughput_mib_s_per_iops
        checks.append(_limit(
            f"{storage.volume_type} throughput <= MiB/s-per-IOPS ratio x IOPS",
            None if per_iops is None else LimitValue(per_iops.value * iops, "MiB/s", per_iops.evidence_id),
            throughput))
    return checks


def _residency(regions: tuple[str, ...], required: str, name: str) -> ConstraintResult:
    jurisdictions = {region: jurisdiction(region) for region in regions}
    if any(value is None for value in jurisdictions.values()):
        return ConstraintResult(constraint=name, category="compliance", status="unknown",
                                detail=f"jurisdiction not mapped for {sorted(r for r, j in jurisdictions.items() if j is None)}")
    outside = sorted(region for region, value in jurisdictions.items() if value != required)
    if outside:
        return ConstraintResult(constraint=name, category="compliance", status="fail",
                                detail=f"data stored outside {required}: {outside}")
    return ConstraintResult(constraint=name, category="compliance", status="pass",
                            detail=f"all data regions {list(regions)} are in {required}")


def _recovery(kind: str, limit: Decimal, design: Decimal | None, name: str, design_note: str) -> ConstraintResult:
    if design is None:
        return ConstraintResult(constraint=name, category="recovery", status="unknown",
                                detail=f"no evidenced {kind} for this topology ({design_note})")
    status = "pass" if design <= limit else "fail"
    return ConstraintResult(constraint=name, category="recovery", status=status,
                            detail=f"design {kind} {design} h vs required {limit} h ({design_note})")


_NUMBER = r"([0-9]+(?:\.[0-9]+)?)"

# Hard-constraint sentences the system can interpret. Anything else is reported as not machine-checkable
# and escalated by the supervisor: it is never silently ignored or treated as a pass.
# "second region", "a different US region", "another EU region", "cross-region", ... (R6, OI-08).
# An optional two-letter geography qualifier is captured and must hold for the DR region.
_OTHER_REGION = (r"(?:cross[- ]region|multi[- ]region|out[- ]of[- ]region"
                 r"|(?:second|another|separate|different|other|secondary|alternate)\s+"
                 r"(?:[a-z]{2}\s+|aws\s+)?region)")
_OTHER_REGION_GEO = re.compile(r"(?:second|another|separate|different|other|secondary|alternate)\s+"
                               r"(?!aws\b)([a-z]{2})\s+region")

_CONSTRAINT_FORMS = (
    ("residency", re.compile(r"\s*([a-z]{2})\s+data residency\s*")),
    ("rpo", re.compile(r"rpo\s*<=?\s*" + _NUMBER + r"\s*hours?")),
    ("rto", re.compile(r"rto\s*<=?\s*" + _NUMBER + r"\s*hours?")),
    ("gpu_memory", re.compile(r"gpu vram\s*>=\s*" + _NUMBER + r"\s*gib")),
    ("latency", re.compile(r"latency\s*<=?\s*" + _NUMBER + r"\s*ms")),
    ("cross_region_dr", re.compile(
        _OTHER_REGION + r".*(?:disaster recovery|\bdr\b|backup|replica|copy|copies|standby)"
        r"|(?:disaster recovery|\bdr\b|backup|replica|copy|copies|standby)"
        r".*" + _OTHER_REGION)),
)


def classify_constraint(text: str) -> tuple[str, re.Match] | None:
    """(kind, match) for an interpretable hard-constraint sentence, else None."""
    lowered = text.lower()
    for kind, pattern in _CONSTRAINT_FORMS:
        match = pattern.fullmatch(lowered) if kind == "residency" else pattern.search(lowered)
        if match:
            return kind, match
    return None


def uninterpretable_constraints(requirements: WorkloadRequirements) -> tuple[str, ...]:
    return tuple(text for text in requirements.hard_constraints if classify_constraint(text) is None)


def _cross_region_dr(requirements: WorkloadRequirements, region: str, resilience: ResilienceTopology,
                     name: str, geography: str | None = None) -> ConstraintResult:
    if geography is not None and geography not in set(_JURISDICTION_PREFIXES.values()):
        return ConstraintResult(constraint=name, category="recovery", status="unknown",
                                detail=f"geography '{geography}' in the requirement is not a mapped jurisdiction")
    if resilience.dr_region and resilience.dr_region != region:
        if geography is not None and jurisdiction(resilience.dr_region) != geography:
            return ConstraintResult(constraint=name, category="recovery", status="fail",
                                    detail=f"recovery copy in {resilience.dr_region} "
                                           f"({jurisdiction(resilience.dr_region)}), requirement asks for a {geography} region")
        return ConstraintResult(constraint=name, category="recovery", status="pass",
                                detail=f"{resilience.pattern}: recovery copy in {resilience.dr_region}, "
                                       f"primary in {region}")
    others = [r for r in requirements.allowed_regions if r != region
              and (geography is None or jurisdiction(r) == geography)]
    reason = ("no second allowed region: allowed regions are " + str(list(requirements.allowed_regions))
              if not others else f"topology {resilience.pattern} keeps all copies in {region}")
    return ConstraintResult(constraint=name, category="recovery", status="fail", detail=reason)


def evaluate_constraints(*, requirements: WorkloadRequirements, region: str, resilience: ResilienceTopology,
                         storage: StorageConfig, limits: VolumeLimits, capacity: tuple[CapacityLine, ...],
                         tco: CandidateTCO) -> tuple[ConstraintResult, ...]:
    results = _capacity_checks(capacity)
    results.extend(_volume_limit_checks(storage, limits))

    data_regions = (region,) + ((resilience.dr_region,) if resilience.dr_region else ())
    for data_region in data_regions:
        allowed = data_region in requirements.allowed_regions
        results.append(ConstraintResult(
            constraint=f"region {data_region} in allowed regions", category="region",
            status="pass" if allowed else "fail",
            detail=f"allowed regions: {list(requirements.allowed_regions)}"))

    if requirements.data_sovereignty:
        permitted = set(requirements.data_sovereignty)
        unmapped = [r for r in data_regions if jurisdiction(r) is None]
        outside = sorted(r for r in data_regions if jurisdiction(r) not in permitted)
        status = "unknown" if unmapped else ("fail" if outside else "pass")
        detail = (f"jurisdiction not mapped for {unmapped}" if unmapped
                  else f"data regions outside {sorted(permitted)}: {outside}" if outside
                  else f"all data regions within {sorted(permitted)}")
        results.append(ConstraintResult(constraint=f"data sovereignty in {sorted(permitted)}",
                                        category="compliance", status=status, detail=detail))

    design_note = "; ".join(resilience.notes) or resilience.pattern
    covered: set[str] = set()
    for text in requirements.hard_constraints:
        classified = classify_constraint(text)
        kind, match = classified if classified else (None, None)
        if kind == "residency":
            results.append(_residency(data_regions, match.group(1).upper(), text))
        elif kind == "rpo":
            covered.add("rpo")
            results.append(_recovery("RPO", Decimal(match.group(1)), resilience.design_rpo_hours, text, design_note))
        elif kind == "rto":
            covered.add("rto")
            results.append(_recovery("RTO", Decimal(match.group(1)), resilience.design_rto_hours, text, design_note))
        elif kind == "cross_region_dr":
            geo_match = _OTHER_REGION_GEO.search(text.lower())
            geo = geo_match.group(1) if geo_match else None
            results.append(_cross_region_dr(requirements, region, resilience, text, geo.upper() if geo else None))
        elif kind == "gpu_memory":
            per_gpu = next((line.provisioned for line in capacity if line.dimension == "gpu_memory_per_gpu"), None)
            scope = (effective_gpu_memory(requirements) or ("per_gpu", None))[0]
            if per_gpu is None:
                status, detail = "unknown", "per-GPU memory not published"
            elif scope == "aggregate":
                total = per_gpu * (requirements.gpu_count or 0)
                status = "pass" if total >= Decimal(match.group(1)) else "fail"
                detail = (f"aggregate across {requirements.gpu_count} GPUs: {total} GiB "
                          "(model split across GPUs, confirmed by the workload)")
            else:
                status = "pass" if per_gpu >= Decimal(match.group(1)) else "fail"
                detail = f"per-GPU memory {per_gpu} GiB (requirement applied per GPU)"
            results.append(ConstraintResult(constraint=text, category="capacity", status=status, detail=detail))
        elif kind == "latency":
            covered.add("latency")
            results.append(ConstraintResult(constraint=text, category="latency", status="unknown",
                                            detail="no latency measurement or benchmark evidence for this configuration"))
        else:
            results.append(ConstraintResult(constraint=text, category="compliance", status="unknown",
                                            detail="constraint is not machine-checkable; requires human interpretation"))

    if "rpo" not in covered:
        results.append(_recovery("RPO", requirements.rpo_hours.value, resilience.design_rpo_hours,
                                 f"RPO <= {requirements.rpo_hours.value} hours", design_note))
    if "rto" not in covered:
        results.append(_recovery("RTO", requirements.rto_hours.value, resilience.design_rto_hours,
                                 f"RTO <= {requirements.rto_hours.value} hours", design_note))
    results.append(ConstraintResult(
        constraint=f"availability >= {requirements.availability_percent.value}%", category="availability",
        status="unknown", detail="no SLA or availability evidence in the evidence corpus"))
    if requirements.latency_ms is not None and "latency" not in covered:
        results.append(ConstraintResult(
            constraint=f"latency <= {requirements.latency_ms.value} ms", category="latency", status="unknown",
            detail="no latency measurement or benchmark evidence for this configuration"))

    if requirements.budget_usd is not None:
        results.append(evaluate_budget(requirements, tco))
    if requirements.upfront_cash_limit_usd is not None:
        limit = requirements.upfront_cash_limit_usd
        upfront = tco.upfront_commitment_usd
        results.append(ConstraintResult(
            constraint=f"upfront commitment payment <= {limit} USD", category="budget",
            status="pass" if upfront <= limit else "fail",
            detail=f"reserved-instance upfront fees paid at purchase: {upfront} USD"))
    return tuple(results)


def budget_basis(requirements: WorkloadRequirements) -> tuple[str, str]:
    """(period, cost view) applied; unstated parts default to monthly and amortized."""
    return requirements.budget_period or "monthly", requirements.budget_cost_view or "amortized"


def budget_measure(requirements: WorkloadRequirements, tco: CandidateTCO) -> tuple[str, Decimal, tuple[str, ...]]:
    """(label, known amount, unknown items) compared with budget_usd for the workload's budget basis."""
    period, view = budget_basis(requirements)
    if period == "monthly":
        if view == "amortized":
            return ("monthly run-rate, upfront fees amortized over their commitment",
                    tco.monthly_run_rate_known_usd, tco.run_rate_unknown_items)
        return ("first-month cash outlay, upfront fees counted when paid",
                tco.month_one_cash_known_usd, tco.run_rate_unknown_items)
    term = tco.term(requirements.term_months)
    unknown = tuple(item for item in term.unknown_items
                    if item in tco.run_rate_unknown_items)  # operations/migration stay out of budget scope
    if view == "amortized":
        return (f"{requirements.term_months}-month total, upfront fees amortized (prepaid value beyond the term excluded)",
                term.amortized_known_total_usd, unknown)
    return (f"{requirements.term_months}-month cash total, upfront fees counted when paid",
            term.known_total_usd, unknown)


def evaluate_budget(requirements: WorkloadRequirements, tco: CandidateTCO) -> ConstraintResult:
    budget = requirements.budget_usd
    label, known, unknown = budget_measure(requirements, tco)
    period, view = budget_basis(requirements)
    name = f"{period} budget ({view}) <= {budget} USD"
    if known > budget:
        status, detail = "fail", f"known {label} {known} USD already exceeds the budget"
    elif unknown:
        status, detail = "unknown", f"known {label} {known} USD is within the budget, but unknown: {list(unknown)}"
    else:
        status, detail = "pass", f"{label} {known} USD is within the budget"
    return ConstraintResult(constraint=name, category="budget", status=status, detail=detail)


# How an unknown hard constraint can be resolved (R3 work list). Documentation gaps can be closed by
# retrieving authoritative public sources; measurement gaps need a benchmark or a restore test; human
# decisions need an accountable owner; cost inputs need a stated assumption or price.
RESOLUTION_BY_CATEGORY = {
    "availability": ("public_documentation",
                     "authoritative availability evidence for this topology (AWS service SLAs for EC2/EBS)"),
    "capacity": ("public_documentation", "published instance or volume specification for this dimension"),
    "performance": ("public_documentation", "published sustained performance figure (e.g. EBS-optimized bandwidth)"),
    "limit": ("public_documentation", "authoritative volume-limit passage for this volume type"),
    "recovery": ("benchmark_or_measurement",
                 "restore-time evidence: documented snapshot restore behaviour confirmed by a restore test"),
    "latency": ("benchmark_or_measurement", "latency measurement or benchmark for this configuration"),
    "compliance": ("human_decision", "not machine-checkable: an accountable owner must confirm or decide"),
    "region": ("human_decision", "an accountable owner must confirm the regional requirement"),
    "budget": ("cost_input", "price or assumption for the unknown run-rate items"),
}


def evidence_requests(constraints: tuple[ConstraintResult, ...]) -> tuple[dict[str, str], ...]:
    """The work list that would move a conditional candidate to feasible or infeasible."""
    requests = []
    for result in constraints:
        if not result.hard or result.status != "unknown":
            continue
        resolution, request = RESOLUTION_BY_CATEGORY[result.category]
        requests.append({"constraint": result.constraint, "category": result.category,
                         "resolution": resolution, "request": request, "current_detail": result.detail})
    return tuple(requests)


def candidate_status(constraints: tuple[ConstraintResult, ...]) -> str:
    hard = [result for result in constraints if result.hard]
    if any(result.status == "fail" for result in hard):
        return "infeasible"
    if any(result.status == "unknown" for result in hard):
        return "conditional"
    return "feasible"
