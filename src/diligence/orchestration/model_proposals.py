"""R2 follow-up: model-proposed architecture alternatives, checked by the deterministic tools.

After the bounded search runs, a model reads the workload, the eligible catalogue (real price-list
instance types with their published specs and on-demand prices) and the search results (best per
profile, failed and unknown constraints), and proposes up to three configurations the search has not
evaluated. Each proposal is validated against the catalogue and allowed options, then sized, priced
and constraint-checked by the same tools as the search, and scored with the search's fixed TCO
reference. Rejections and evaluation results are fed back to the model for a bounded number of
rounds.

The model never prices, scores or approves anything: its output schema has no cost or score fields,
and its rationale text is recorded as unverified model text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import time
from typing import Any, Protocol

from diligence.domain.architecture import ArchitectureCandidate
from diligence.orchestration.tot import (
    PROFILES,
    ConfigSpec,
    SearchContext,
    SearchResult,
    evaluate_spec,
    pareto_analysis,
    profile_violation,
    rank_key,
    score_candidate,
)
from diligence.tools.constraints import jurisdiction

PURCHASE_OPTIONS = ("on_demand", "reserved_1yr_no_upfront", "reserved_3yr_no_upfront",
                    "reserved_1yr_all_upfront", "reserved_3yr_all_upfront")
VOLUME_TYPES = ("gp3", "io2")
PATTERNS = ("single_az", "multi_az", "multi_az_cross_region_backup", "cross_region_warm_standby")
CROSS_REGION = frozenset({"multi_az_cross_region_backup", "cross_region_warm_standby"})
CATALOGUE_PER_REGION = 12

PROPOSAL_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "proposals": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "target_profile": {"type": "string", "enum": list(PROFILES)},
                    "region": {"type": "string"},
                    "instance_type": {"type": "string"},
                    "purchase_option": {"type": "string", "enum": list(PURCHASE_OPTIONS)},
                    "volume_type": {"type": "string", "enum": list(VOLUME_TYPES)},
                    "performance_headroom": {"type": "number"},
                    "pattern": {"type": "string", "enum": list(PATTERNS)},
                    "dr_region": {"type": ["string", "null"]},
                    "rationale": {"type": "string", "maxLength": 300},
                },
                "required": ["target_profile", "region", "instance_type", "purchase_option", "volume_type",
                             "performance_headroom", "pattern", "dr_region", "rationale"],
            },
        },
        "assessment": {"type": "string", "maxLength": 400},
    },
    "required": ["proposals", "assessment"],
}


def allowed_patterns(context: SearchContext) -> tuple[str, ...]:
    """Cross-region patterns are offered only when two allowed, priced regions exist (R6, OI-09)."""
    priced = [r for r in context.requirements.allowed_regions if r in context.rate_card.regions()]
    return PATTERNS if len(priced) >= 2 else tuple(p for p in PATTERNS if p not in CROSS_REGION)


def proposal_schema(context: SearchContext) -> dict:
    schema = json.loads(json.dumps(PROPOSAL_SCHEMA))
    schema["properties"]["proposals"]["items"]["properties"]["pattern"]["enum"] = list(allowed_patterns(context))
    return schema


def _signature(raw: Any) -> str:
    if not isinstance(raw, dict):
        return repr(raw)
    keys = ("target_profile", "region", "instance_type", "purchase_option", "volume_type",
            "performance_headroom", "pattern", "dr_region")
    return json.dumps({key: str(raw.get(key)) for key in keys}, sort_keys=True)


class ModelPort(Protocol):
    def complete(self, prompt: str, response_schema: dict | None = None) -> Any: ...


@dataclass(frozen=True)
class ProposalLimits:
    max_rounds: int = 2
    max_proposals_per_round: int = 3
    max_evaluations: int = 6
    max_seconds: float = 900

    def __post_init__(self) -> None:
        if not 1 <= self.max_rounds <= 4 or not 1 <= self.max_proposals_per_round <= 3:
            raise ValueError("max_rounds must be 1-4 and max_proposals_per_round 1-3")
        if self.max_evaluations < 1 or self.max_seconds <= 0:
            raise ValueError("max_evaluations and max_seconds must be positive")


@dataclass
class ProposalOutcome:
    status: str  # completed | model_blocked | budget_exhausted
    rounds: list[dict] = field(default_factory=list)
    evaluated: list[ArchitectureCandidate] = field(default_factory=list)
    comparison: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))


def _candidate_line(candidate: ArchitectureCandidate) -> dict:
    return {
        "candidate_id": candidate.candidate_id,
        "profile": candidate.objective_profile,
        "status": candidate.status,
        "weighted_score": str(candidate.weighted_score),
        "region": candidate.region,
        "instance_type": candidate.compute.spec.instance_type,
        "purchase_option": candidate.compute.purchase_option,
        "volume_type": candidate.storage.volume_type,
        "pattern": candidate.resilience.pattern,
        "dr_region": candidate.resilience.dr_region,
        "monthly_run_rate_known_usd": _money(candidate.tco.monthly_run_rate_known_usd),
        "failed_constraints": [c.constraint for c in candidate.constraints if c.status == "fail"],
        "unknown_constraints": [c.constraint for c in candidate.constraints if c.status == "unknown"],
    }


def _catalogue(context: SearchContext) -> dict:
    regions = [region for region in context.requirements.allowed_regions if region in context.rate_card.regions()]
    catalogue = {}
    for region in regions:
        rows = []
        for choice in context.eligible(region)[:CATALOGUE_PER_REGION]:
            spec = choice.spec
            rows.append({
                "instance_type": spec.instance_type, "count": choice.count, "vcpu": spec.vcpu,
                "memory_gib": str(spec.memory_gib), "gpus": spec.gpu_count,
                "gpu_memory_gib_per_gpu": None if spec.gpu_memory_gib_per_gpu is None else str(spec.gpu_memory_gib_per_gpu),
                "ebs_bandwidth_mbps": None if spec.ebs_bandwidth_mbps is None else str(spec.ebs_bandwidth_mbps),
                "ebs_bandwidth_burst_only": spec.ebs_bandwidth_burst_only,
                "on_demand_usd_per_month": _money(choice.on_demand_monthly_usd),
            })
        catalogue[region] = {"jurisdiction": jurisdiction(region), "eligible_instances": rows}
    return catalogue


def build_proposal_prompt(context: SearchContext, result: SearchResult, feedback: list[dict],
                          max_proposals: int) -> str:
    requirements = context.requirements.model_dump(mode="json")
    best = {profile: (None if c is None else _candidate_line(c)) for profile, c in result.best_by_profile.items()}
    evaluated = [
        {"profile": c.objective_profile, "region": c.region, "instance_type": c.compute.spec.instance_type,
         "purchase_option": c.compute.purchase_option, "volume_type": c.storage.volume_type,
         "pattern": c.resilience.pattern, "status": c.status}
        for c in result.candidates
    ]
    sections = [
        "You are the Architecture Specialist in a cloud due-diligence engine. Propose alternative AWS "
        "configurations for the workload below. You do not price, score or approve anything: deterministic "
        "tools will size, price (public AWS list prices) and check every proposal, and a human reviews the result.",
        "Rules: use only regions and instance types listed in CATALOGUE; do not repeat a configuration in "
        "ALREADY_EVALUATED; prefer proposals that could fix a failed constraint or improve a profile that has no "
        "non-infeasible candidate; set dr_region only for multi_az_cross_region_backup or "
        "cross_region_warm_standby (it must be a different allowed region); performance_headroom is a multiplier "
        "between 1.0 and 2.0 on required IOPS/throughput. Profile rules: balanced-resilience needs pattern multi_az "
        "or stronger; performance needs performance_headroom >= 1.25; proposals that break them are rejected. "
        "Do not resubmit a proposal listed in FEEDBACK as rejected. "
        f"Return at most {max_proposals} proposals as JSON; "
        "return an empty list if you have no useful proposal. Write the proposals first. Keep each rationale to "
        "one sentence and the assessment to at most two sentences; do not state prices or totals.",
        "WORKLOAD: " + json.dumps(requirements),
        "CATALOGUE (eligible instance types per allowed region, from the AWS Price List): "
        + json.dumps(_catalogue(context)),
        "OPTIONS: " + json.dumps({"purchase_option": PURCHASE_OPTIONS, "volume_type": VOLUME_TYPES,
                                  "pattern": allowed_patterns(context)}),
        "SEARCH_RESULT: " + json.dumps({
            "status": result.status,
            "best_by_profile": best,
            "profiles_without_non_infeasible_candidate": list(result.profiles_without_feasible),
        }),
        "ALREADY_EVALUATED: " + json.dumps(evaluated),
    ]
    if feedback:
        sections.append("FEEDBACK_FROM_PREVIOUS_ROUNDS (tool results for your earlier proposals): " + json.dumps(feedback))
    return "\n\n".join(sections)


def _validate(raw: Any, context: SearchContext, seen: dict[tuple, str]) -> tuple[ConfigSpec | None, str | None, list[str]]:
    notes: list[str] = []
    if not isinstance(raw, dict):
        return None, "proposal is not an object", notes
    profile = raw.get("target_profile")
    if profile not in PROFILES:
        return None, f"target_profile must be one of {list(PROFILES)}", notes
    priced = [r for r in context.requirements.allowed_regions if r in context.rate_card.regions()]
    region = raw.get("region")
    if region not in priced:
        return None, f"region {region!r} is not an allowed, priced region {priced}", notes
    instance_type = raw.get("instance_type")
    if context.choice(region, str(instance_type)) is None:
        return None, f"instance_type {instance_type!r} is not an eligible catalogue entry in {region}", notes
    option = raw.get("purchase_option")
    if option not in PURCHASE_OPTIONS:
        return None, f"purchase_option must be one of {list(PURCHASE_OPTIONS)}", notes
    volume = raw.get("volume_type")
    if volume not in VOLUME_TYPES:
        return None, f"volume_type must be one of {list(VOLUME_TYPES)}", notes
    pattern = raw.get("pattern")
    if pattern not in allowed_patterns(context):
        return None, f"pattern must be one of {list(allowed_patterns(context))}", notes
    try:
        headroom = Decimal(str(raw.get("performance_headroom"))).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None, "performance_headroom must be a number", notes
    if not Decimal("1") <= headroom <= Decimal("2"):
        return None, "performance_headroom must be between 1.0 and 2.0", notes
    violation = profile_violation(profile, pattern, headroom)
    if violation:
        return None, f"mislabelled profile: {violation}", notes
    dr_region = raw.get("dr_region") or None
    if pattern in CROSS_REGION:
        if dr_region not in priced or dr_region == region:
            return None, f"{pattern} needs dr_region set to a different allowed, priced region {priced}", notes
    elif dr_region is not None:
        notes.append(f"dr_region {dr_region!r} ignored for pattern {pattern}")
        dr_region = None
    interval = context.requirements.rpo_hours.value if context.requirements.rpo_hours.value > 0 else None
    spec = ConfigSpec(
        profile=profile, region=region, instance_type=instance_type, purchase_option=option, volume_type=volume,
        performance_headroom=headroom, pattern=pattern, dr_region=dr_region,
        standby_fraction=Decimal("0.5") if pattern == "cross_region_warm_standby" else Decimal("0"),
        snapshot_interval_hours=interval,
        change_summary="model proposal (unverified rationale): " + str(raw.get("rationale", ""))[:300],
    )
    if spec.key() in seen:
        return None, f"configuration already evaluated as {seen[spec.key()]}", notes
    return spec, None, notes


def run_model_proposals(context: SearchContext, result: SearchResult, model: ModelPort,
                        limits: ProposalLimits | None = None) -> ProposalOutcome:
    limits = limits or ProposalLimits()
    outcome = ProposalOutcome(status="completed")
    started = time.monotonic()
    seen: dict[tuple, str] = {}
    for candidate_id, spec in result.specs.items():
        seen.setdefault(spec.key(), candidate_id)
    feedback: list[dict] = []
    evaluations = 0
    rejected_before: dict[str, str] = {}

    for round_number in range(1, limits.max_rounds + 1):
        if time.monotonic() - started > limits.max_seconds:
            outcome.status = "budget_exhausted"
            break
        prompt = build_proposal_prompt(context, result, feedback, limits.max_proposals_per_round)
        execution = model.complete(prompt, response_schema=proposal_schema(context))
        record = {
            "round": round_number,
            "prompt": prompt,
            "model": {
                "provider": getattr(execution, "provider", None), "model": getattr(execution, "model", None),
                "mode": getattr(execution, "mode", None), "status": getattr(execution, "status", None),
                "latency_ms": getattr(execution, "latency_ms", None),
                "prompt_tokens": getattr(execution, "prompt_tokens", None),
                "completion_tokens": getattr(execution, "completion_tokens", None),
            },
            "raw_response": getattr(execution, "response", None),
            "proposals": [],
        }
        outcome.rounds.append(record)
        if getattr(execution, "status", None) != "success":
            outcome.status = "model_blocked"
            break
        try:
            parsed = json.loads(execution.response)
            proposals = parsed.get("proposals", []) if isinstance(parsed, dict) else None
            if not isinstance(proposals, list):
                raise ValueError("proposals is not a list")
        except (ValueError, TypeError) as error:
            record["parse_error"] = str(error)
            feedback.append({"round": round_number, "error": f"response was not valid JSON for the schema: {error}"})
            continue
        record["assessment"] = parsed.get("assessment")
        if not proposals:
            record["note"] = "model returned no proposals"
            break

        round_feedback = []
        for index, raw in enumerate(proposals[: limits.max_proposals_per_round], 1):
            signature = _signature(raw)
            if signature in rejected_before:
                spec, rejection, notes = None, f"repeat of a proposal already rejected ({rejected_before[signature]})", []
            else:
                spec, rejection, notes = _validate(raw, context, seen)
                if rejection:
                    rejected_before[signature] = rejection
            entry: dict = {"index": index, "proposal": raw, "notes": notes}
            if rejection:
                entry["accepted"] = False
                entry["rejection"] = rejection
                round_feedback.append({"proposal": raw, "rejected": rejection})
            elif evaluations >= limits.max_evaluations:
                entry["accepted"] = False
                entry["rejection"] = "evaluation budget exhausted"
                outcome.status = "budget_exhausted"
            else:
                evaluations += 1
                candidate_id = f"model-r{round_number}-{index}"
                candidate = evaluate_spec(spec, context, candidate_id, None, 1)
                candidate = score_candidate(candidate, result.tco_reference_usd).model_copy(
                    update={"origin": "model_proposal"})
                seen[spec.key()] = candidate_id
                outcome.evaluated.append(candidate)
                entry["accepted"] = True
                entry["candidate"] = _candidate_line(candidate)
                round_feedback.append({"proposal": raw, "tool_result": _candidate_line(candidate)})
            record["proposals"].append(entry)
        feedback.append({"round": round_number, "results": round_feedback})
        if outcome.status == "budget_exhausted":
            break

    outcome.comparison = compare_with_search(result, outcome.evaluated)
    proposals = [p for r in outcome.rounds for p in r["proposals"]]
    outcome.summary = {
        "status": outcome.status,
        "rounds": len(outcome.rounds),
        "proposals": len(proposals),
        "accepted": sum(1 for p in proposals if p.get("accepted")),
        "rejected": sum(1 for p in proposals if not p.get("accepted")),
        "evaluated_non_infeasible": sum(1 for c in outcome.evaluated if c.status != "infeasible"),
        "improved_profiles": sorted({row["profile"] for row in outcome.comparison if row["improves_search_best"]}),
        "on_combined_pareto_front": [row["candidate_id"] for row in outcome.comparison if row["on_combined_pareto_front"]],
        "model_latency_ms_total": sum(int(r["model"].get("latency_ms") or 0) for r in outcome.rounds),
        "model_tokens_total": sum(int(r["model"].get("prompt_tokens") or 0) + int(r["model"].get("completion_tokens") or 0)
                                  for r in outcome.rounds),
    }
    return outcome


def compare_with_search(result: SearchResult, evaluated: list[ArchitectureCandidate]) -> list[dict]:
    viable = tuple(c for c in (*result.candidates, *evaluated) if c.status != "infeasible")
    front, _ = pareto_analysis(viable)
    rows = []
    for candidate in evaluated:
        best = result.best_by_profile.get(candidate.objective_profile)
        improves = candidate.status != "infeasible" and (best is None or rank_key(candidate) < rank_key(best))
        rows.append({
            "candidate_id": candidate.candidate_id,
            "profile": candidate.objective_profile,
            "status": candidate.status,
            "weighted_score": str(candidate.weighted_score),
            "search_best_id": None if best is None else best.candidate_id,
            "search_best_status": None if best is None else best.status,
            "search_best_weighted_score": None if best is None else str(best.weighted_score),
            "improves_search_best": improves,
            "on_combined_pareto_front": candidate.candidate_id in front,
        })
    return rows


def proposal_report(outcome: ProposalOutcome) -> dict:
    return {
        "summary": outcome.summary,
        "comparison": outcome.comparison,
        "rounds": outcome.rounds,
        "evaluated": [c.model_dump(mode="json") for c in outcome.evaluated],
    }
