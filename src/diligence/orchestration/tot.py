"""R2 bounded Tree-of-Thought architecture search over real resource configurations.

Tree (CAPSTONE_IMPLEMENTATION_PLAN.md, M4): root = workload requirements; depth 1 = one baseline
configuration per objective profile; depth 2 = up to three configuration alternatives per retained
node; depth 3 = up to three refinements per retained node. A stratified beam keeps up to
`beam_width` nodes per profile per depth, so every profile stays represented.

Alternatives are enumerated from the price list's instance catalogue and the evidence-derived EBS
limits (instance families, regions, storage type, performance headroom, resilience topology,
purchase commitment); there are no arbitrary cost or performance increments. Every node is built
and measured by the deterministic tools (sizing, TCO, constraints). Feasibility comes only from
constraint results, never from position in the tree.

Scoring (fixed before the search starts; the same weights for every profile, ranking and beam):
- tco 30%: 100 x min(1, reference / known TCO over the workload term), reference = lowest known TCO
  among non-infeasible depth-1 nodes, fixed before depth 2;
- performance 25%: 100 x clamp(min provisioned/required ratio - 1, 0, 0.5) / 0.5 across the
  performance dimensions (volume IOPS, volume throughput, instance EBS bandwidth); an unknown
  dimension counts as ratio 1 (no credited headroom); any capacity or performance failure = 0;
- resilience 20%: single-AZ 25, multi-AZ 60, multi-AZ + cross-region backup 80, cross-region warm
  standby 100;
- compliance evidence 15%: 100 x hard constraints passed / hard constraints evaluated (unknown is
  not passed);
- migration feasibility 10%: 100 minus 20 for each of: storage type change, volume striping,
  multiple instances, second region.
Ranking: status (feasible > conditional > infeasible), weighted score, evidence coverage (share of
constraints that are not unknown), lower known TCO, candidate ID.
Pruning: nodes that fail a structural hard constraint (capacity, volume limit, region, compliance,
recovery) and fully evidenced nodes (no unknown constraint) scoring below 60 are not expanded. Nodes
whose only failures are budget or performance stay expandable, because the next depth's moves
(purchase commitments, storage type, headroom, instance) change exactly those properties; they are
still infeasible and are never reported as results.
Budget bound (monthly budgets only): a node that fails the budget is still pruned when a lower bound on
the monthly run-rate of every configuration reachable from it already exceeds the budget. The bound is
(cheapest non-compute run-rate of the node's storage/recovery design over every allowed region and over
the volume types reachable from it) + (cheapest compute: pattern copies x the lowest count x amortized
instance rate over every allowed region, eligible instance and purchase option; zero when any of those
is unpriced, because an unknown price adds nothing to the known run-rate), less 5 cents for cent
rounding. It relies on the moves
only ever raising headroom, resilience pattern and snapshot frequency; a property test checks the bound
against every evaluated descendant. A monthly cash budget is bounded too, because first-month cash is
never below the amortized run-rate.
Commitment dependency: a reserved-capacity candidate that fits the budget is re-priced on demand; when
the on-demand figure exceeds the budget, the candidate is labelled as depending on that commitment, which
needs financial approval.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import ROUND_FLOOR, Decimal
import time
from typing import Callable

from diligence.domain.architecture import (
    ArchitectureCandidate,
    ComputeConfig,
    NetworkAssumptions,
    ResilienceTopology,
)
from diligence.domain.schemas import WorkloadRequirements
from diligence.retrieval.checkpoint31 import EvidenceChunk
from diligence.tools.architecture_sizing import (
    InstanceChoice,
    capacity_lines,
    eligible_instances,
    layout_storage,
)
from diligence.tools.architecture_tco import CostAssumptions, calculate_candidate_tco
from diligence.tools.constraints import (
    budget_basis,
    budget_measure,
    candidate_status,
    evaluate_constraints,
    jurisdiction,
    requirement_open_issues,
    required_jurisdictions,
)
from diligence.tools.pricing import RateCard
from diligence.tools.volume_limits import VolumeLimits, derive_volume_limits

PROFILES = ("cost", "performance", "balanced-resilience")
WEIGHTS = {
    "tco": Decimal("0.30"),
    "performance": Decimal("0.25"),
    "resilience": Decimal("0.20"),
    "compliance": Decimal("0.15"),
    "migration": Decimal("0.10"),
}
RESILIENCE_SCORE = {
    "single_az": Decimal("25"),
    "multi_az": Decimal("60"),
    "multi_az_cross_region_backup": Decimal("80"),
    "cross_region_warm_standby": Decimal("100"),
}
RESILIENCE_RANK = {"single_az": 1, "multi_az": 2, "multi_az_cross_region_backup": 3, "cross_region_warm_standby": 4}

# What a configuration must have to belong to an objective profile (R6, OI-03). The search's own
# seeds and moves always satisfy these; model proposals that do not are rejected.
PROFILE_MIN_RESILIENCE_RANK = {"balanced-resilience": RESILIENCE_RANK["multi_az"]}
PROFILE_MIN_HEADROOM = {"performance": Decimal("1.25")}


def profile_violation(profile: str, pattern: str, performance_headroom: Decimal | None = None) -> str | None:
    """Why a configuration does not fit the profile it is labelled with, or None."""
    minimum = PROFILE_MIN_RESILIENCE_RANK.get(profile)
    if minimum is not None and RESILIENCE_RANK.get(pattern, 0) < minimum:
        return (f"{profile} requires a multi-AZ or stronger pattern (multi_az, multi_az_cross_region_backup, "
                f"cross_region_warm_standby); {pattern} is not")
    headroom = PROFILE_MIN_HEADROOM.get(profile)
    if headroom is not None and performance_headroom is not None and performance_headroom < headroom:
        return f"{profile} requires performance_headroom >= {headroom}; got {performance_headroom}"
    return None


def candidate_profile_violation(candidate) -> str | None:
    return profile_violation(candidate.objective_profile, candidate.resilience.pattern)


def material_key(candidate) -> tuple:
    """Configuration elements that make two displayed alternatives meaningfully different.

    Provisioned IOPS/throughput headroom and snapshot interval alone are not: two candidates that
    differ only there are shown once (R6, OI-03).
    """
    return (candidate.region, candidate.compute.spec.instance_type, candidate.compute.instance_count,
            candidate.compute.purchase_option, candidate.storage.volume_type, candidate.resilience.pattern,
            candidate.resilience.dr_region)
PRUNE_BELOW = Decimal("60")
STATUS_RANK = {"feasible": 0, "conditional": 1, "infeasible": 2}
PERFORMANCE_DIMENSIONS = frozenset({"volume_iops", "volume_throughput", "instance_ebs_throughput"})
TOOL_CALLS_PER_EVALUATION = 3  # sizing, TCO, constraint evaluation


@dataclass(frozen=True)
class ConfigSpec:
    profile: str
    region: str
    instance_type: str
    purchase_option: str = "on_demand"
    volume_type: str = "gp3"
    performance_headroom: Decimal = Decimal("1")
    pattern: str = "single_az"
    dr_region: str | None = None
    standby_fraction: Decimal = Decimal("0")
    snapshot_interval_hours: Decimal | None = None
    change_summary: str = ""

    def key(self) -> tuple:
        return (self.region, self.instance_type, self.purchase_option, self.volume_type, self.performance_headroom,
                self.pattern, self.dr_region, self.standby_fraction, self.snapshot_interval_hours)


@dataclass
class SearchContext:
    requirements: WorkloadRequirements
    rate_card: RateCard
    evidence: tuple[EvidenceChunk, ...]
    assumptions: CostAssumptions = field(default_factory=CostAssumptions)
    max_instances: int = 1
    _limits: dict[str, VolumeLimits] = field(default_factory=dict)
    _eligible: dict[str, tuple[InstanceChoice, ...]] = field(default_factory=dict)

    def limits(self, volume_type: str) -> VolumeLimits:
        if volume_type not in self._limits:
            self._limits[volume_type] = derive_volume_limits(self.evidence, volume_type)
        return self._limits[volume_type]

    def eligible(self, region: str) -> tuple[InstanceChoice, ...]:
        if region not in self._eligible:
            self._eligible[region] = eligible_instances(self.rate_card, region, self.requirements, self.max_instances)
        return self._eligible[region]

    def regions(self) -> tuple[str, ...]:
        """Allowed, priced regions that can satisfy the residency constraints, in preference order.

        Regions are pre-filtered by the residency hard constraints (a deterministic check). If no
        allowed region satisfies them, all allowed regions are returned so the conflict is
        evaluated and reported as a constraint failure rather than silently hidden.
        """
        priced = tuple(region for region in self.requirements.allowed_regions if region in self.rate_card.regions())
        required = required_jurisdictions(self.requirements)
        if required is None:
            return priced
        compliant = tuple(region for region in priced if jurisdiction(region) in required)
        return compliant or priced

    def choice(self, region: str, instance_type: str) -> InstanceChoice | None:
        return next((c for c in self.eligible(region) if c.spec.instance_type == instance_type), None)


# ---------------------------------------------------------------------------------------------
# Evaluation and scoring


def _topology(spec: ConfigSpec) -> ResilienceTopology:
    interval = spec.snapshot_interval_hours
    notes = []
    if interval is not None:
        notes.append(f"EBS snapshots every {interval} h; snapshot completion time is not evidenced")
    if spec.pattern in {"multi_az", "multi_az_cross_region_backup"}:
        notes.append("standby instance and replica volume in a second Availability Zone")
    if spec.pattern == "multi_az_cross_region_backup":
        notes.append(f"snapshot copies to {spec.dr_region}; copy duration is not evidenced")
    if spec.pattern == "cross_region_warm_standby":
        notes.append(f"warm standby in {spec.dr_region} with asynchronous replication; replication lag is not evidenced")
    return ResilienceTopology(
        pattern=spec.pattern, primary_region=spec.region, dr_region=spec.dr_region,
        standby_compute_fraction=spec.standby_fraction, snapshot_interval_hours=interval,
        design_rpo_hours=interval, design_rto_hours=None, notes=tuple(notes),
    )


def _migration_score(spec: ConfigSpec, requirements: WorkloadRequirements, volume_count: int,
                     instance_count: int) -> Decimal:
    score = Decimal("100")
    if requirements.storage_type and requirements.storage_type != spec.volume_type:
        score -= 20
    if volume_count > 1:
        score -= 20
    if instance_count > 1:
        score -= 20
    if spec.dr_region:
        score -= 20
    return max(score, Decimal("0"))


def evaluate_spec(spec: ConfigSpec, context: SearchContext, candidate_id: str, parent_id: str | None,
                  depth: int) -> ArchitectureCandidate | None:
    """Build and measure one configuration with the deterministic tools (scores filled in later)."""
    requirements = context.requirements
    choice = context.choice(spec.region, spec.instance_type)
    if choice is None:
        return None
    limits = context.limits(spec.volume_type)
    layout = layout_storage(spec.volume_type, requirements, limits, spec.performance_headroom)
    compute = ComputeConfig(spec=choice.spec, instance_count=choice.count, purchase_option=spec.purchase_option)
    resilience = _topology(spec)
    change = context.assumptions.daily_change_fraction
    network = NetworkAssumptions(
        internet_egress_gib_month=(requirements.network_traffic_gib_per_month.value
                                   if requirements.network_traffic_gib_per_month else None),
        replication_change_gib_month=(None if change is None or spec.pattern == "single_az"
                                      else requirements.storage_gib.value * change * 30),
        notes=("network_traffic_gib_per_month treated as internet egress",),
    )
    capacity = capacity_lines(requirements, choice.spec, choice.count, layout)
    tco = calculate_candidate_tco(requirements=requirements, compute=compute, storage=layout.config,
                                  resilience=resilience, network=network, rate_card=context.rate_card,
                                  limits=limits, assumptions=context.assumptions)
    constraints = evaluate_constraints(requirements=requirements, region=spec.region, resilience=resilience,
                                       storage=layout.config, limits=limits, capacity=capacity, tco=tco)
    hard = [c for c in constraints if c.hard]
    ratios = []
    for line in capacity:
        if line.dimension not in PERFORMANCE_DIMENSIONS or line.required <= 0:
            continue
        ratios.append(line.ratio if line.ratio is not None else Decimal("1"))
    term = tco.term(requirements.term_months)
    objectives = {
        "known_tco_term_usd": term.known_total_usd,
        "monthly_run_rate_known_usd": tco.monthly_run_rate_known_usd,
        "min_performance_ratio": min(ratios) if ratios else Decimal("1"),
        "resilience_rank": Decimal(RESILIENCE_RANK[spec.pattern]),
        "hard_constraints_passed": Decimal(sum(c.status == "pass" for c in hard)),
        "hard_constraints_total": Decimal(len(hard)),
        "migration_feasibility": _migration_score(spec, requirements, layout.config.volume_count, choice.count),
        "unknown_cost_items": Decimal(len(term.unknown_items)),
        "evidence_coverage": (Decimal(sum(c.status != "unknown" for c in constraints)) / len(constraints)
                              ).quantize(Decimal("0.0001")),
    }
    evidence_ids = sorted(set(limits.evidence_ids()) | {e for c in constraints for e in c.evidence_ids})
    pricing_assumptions = (
        f"pricing basis: {', '.join(tco.pricing_bases) or 'none'} ({context.rate_card.label})",
        *tco.assumptions,
        *layout.notes,
    )
    if choice.spec.gpu_count:
        pricing_assumptions += ("GPU memory reported as 'GB' in the AWS Price List is treated as GiB; "
                                "verify against the instance-type documentation",)
    dependency = _commitment_dependency(spec, context, compute, layout.config, resilience, network, limits,
                                        tco, constraints)
    return ArchitectureCandidate(
        candidate_id=candidate_id, parent_id=parent_id, objective_profile=spec.profile, depth=depth,
        change_summary=spec.change_summary or "baseline configuration", region=spec.region,
        compute=compute, storage=layout.config, network=network, resilience=resilience, capacity=capacity,
        evidence_ids=tuple(evidence_ids),
        rate_ids=tuple(sorted({rate for line in tco.lines for rate in line.rate_ids})),
        pricing_assumptions=pricing_assumptions, tco=tco, constraints=constraints, objectives=objectives,
        scores={}, weighted_score=Decimal("0"), status=candidate_status(constraints),
        commitment_dependency=dependency,
    )


def _commitment_dependency(spec, context, compute, storage, resilience, network, limits, tco,
                           constraints) -> str | None:
    """Label a reserved candidate whose budget fit disappears when priced on demand."""
    requirements = context.requirements
    if spec.purchase_option == "on_demand" or requirements.budget_usd is None:
        return None
    budget = next((c for c in constraints if c.category == "budget" and "budget (" in c.constraint), None)
    if budget is None or budget.status == "fail":
        return None
    on_demand = calculate_candidate_tco(
        requirements=requirements, compute=compute.model_copy(update={"purchase_option": "on_demand"}),
        storage=storage, resilience=resilience, network=network, rate_card=context.rate_card, limits=limits,
        assumptions=context.assumptions)
    label, amount, _unknown = budget_measure(requirements, on_demand)
    if amount <= requirements.budget_usd:
        return None
    months = next((line.commitment_months for line in tco.lines if line.compute and line.commitment_months), None)
    return (f"fits the budget only with {spec.purchase_option} ({months}-month commitment, "
            f"{tco.upfront_commitment_usd} USD upfront); priced on demand it would be {amount} USD ({label}), "
            f"above the {requirements.budget_usd} USD budget: financial approval of the commitment is required")


def compute_run_rate(tco) -> Decimal:
    """Monthly run-rate of the compute lines (primary, second-AZ and standby), upfront fees amortized."""
    total = Decimal("0")
    for line in tco.lines:
        if not line.compute or line.status != "calculated" or not line.in_run_rate:
            continue
        if line.monthly_usd is not None:
            total += line.monthly_usd
        if line.one_time_usd is not None and line.commitment_months:
            total += line.one_time_usd / line.commitment_months
    return total


BOUND_ROUNDING_MARGIN = Decimal("0.05")  # absorbs per-line cent rounding in the TCO tool
PURCHASE_OPTIONS = ("on_demand", "reserved_1yr_no_upfront", "reserved_3yr_no_upfront", "reserved_3yr_all_upfront")
MIN_COMPUTE_COPIES = {"single_az": 1, "multi_az": 2, "multi_az_cross_region_backup": 2,
                      "cross_region_warm_standby": 1}


def budget_lower_bound(spec: ConfigSpec, context: SearchContext,
                       cache: dict[tuple, Decimal] | None = None) -> tuple[Decimal, int]:
    """(lower bound on the monthly run-rate of every configuration reachable from spec, TCO calls used)."""
    cache = {} if cache is None else cache
    calls = 0
    regions = context.regions()
    noncompute = []
    for region in regions:
        if region == spec.dr_region:
            continue
        eligible = context.eligible(region)
        if not eligible:
            continue
        for volume in dict.fromkeys((spec.volume_type, "io2")):
            key = ("noncompute", region, volume, spec.performance_headroom, spec.pattern, spec.dr_region,
                   spec.standby_fraction, spec.snapshot_interval_hours)
            if key not in cache:
                probe = replace(spec, region=region, volume_type=volume, instance_type=eligible[0].spec.instance_type,
                                purchase_option="on_demand")
                try:
                    candidate = evaluate_spec(probe, context, "bound-probe", None, 1)
                except ValueError:
                    candidate = None
                calls += 1
                cache[key] = (None if candidate is None
                              else candidate.tco.monthly_run_rate_known_usd - compute_run_rate(candidate.tco))
            if cache[key] is not None:
                noncompute.append(cache[key])
    if ("compute",) not in cache:
        cheapest = None
        for region in regions:
            for choice in context.eligible(region):
                for option in PURCHASE_OPTIONS:
                    rate = context.rate_card.compute_rate(region, choice.spec.instance_type, option)
                    if rate is None:
                        # An unpriced option adds nothing to the known run-rate, so the bound must too.
                        cheapest = Decimal("0")
                        continue
                    monthly = rate.hourly.price_usd * Decimal("730")
                    if rate.upfront is not None and rate.commitment_months:
                        monthly += rate.upfront.price_usd / rate.commitment_months
                    monthly *= choice.count
                    cheapest = monthly if cheapest is None else min(cheapest, monthly)
        cache[("compute",)] = cheapest or Decimal("0")
    compute = cache[("compute",)] * MIN_COMPUTE_COPIES[spec.pattern]
    raw = (min(noncompute) if noncompute else Decimal("0")) + compute - BOUND_ROUNDING_MARGIN
    return max(Decimal("0"), raw.quantize(Decimal("0.01"), rounding=ROUND_FLOOR)), calls


def score_candidate(candidate: ArchitectureCandidate, tco_reference: Decimal | None) -> ArchitectureCandidate:
    objectives = candidate.objectives
    known = objectives["known_tco_term_usd"]
    if tco_reference is None or known <= 0:
        tco_score = Decimal("0")
    else:
        tco_score = Decimal("100") * min(Decimal("1"), tco_reference / known)
    capacity_failed = any(c.status == "fail" and c.category in {"capacity", "performance"} for c in candidate.constraints)
    headroom = min(max(objectives["min_performance_ratio"] - 1, Decimal("0")), Decimal("0.5"))
    performance = Decimal("0") if capacity_failed else Decimal("100") * headroom / Decimal("0.5")
    total = objectives["hard_constraints_total"]
    compliance = Decimal("100") * objectives["hard_constraints_passed"] / total if total else Decimal("0")
    scores = {
        "tco": tco_score,
        "performance": performance,
        "resilience": RESILIENCE_SCORE[candidate.resilience.pattern],
        "compliance": compliance,
        "migration": objectives["migration_feasibility"],
    }
    scores = {key: value.quantize(Decimal("0.01")) for key, value in scores.items()}
    weighted = sum((WEIGHTS[key] * value for key, value in scores.items()), Decimal("0")).quantize(Decimal("0.01"))
    return candidate.model_copy(update={"scores": scores, "weighted_score": weighted})


def rank_key(candidate: ArchitectureCandidate) -> tuple:
    return (
        STATUS_RANK[candidate.status],
        -candidate.weighted_score,
        -candidate.objectives["evidence_coverage"],
        candidate.objectives["known_tco_term_usd"],
        candidate.candidate_id,
    )


# Failures a later move can repair: budget (purchase options, other families), performance (io2,
# headroom, sustained bandwidth) and recovery (cross-region patterns, tighter snapshots; R6, OI-08).
# Region and residency failures are structural.
REPAIRABLE_CATEGORIES = frozenset({"budget", "performance", "recovery"})


def should_prune(candidate: ArchitectureCandidate) -> str | None:
    if candidate.status == "infeasible":
        failed = [c for c in candidate.constraints if c.status == "fail"]
        structural = [c.constraint for c in failed if c.category not in REPAIRABLE_CATEGORIES]
        if structural:
            return f"infeasible: {structural}"
    fully_evidenced = all(c.status != "unknown" for c in candidate.constraints)
    if fully_evidenced and candidate.weighted_score < PRUNE_BELOW:
        return f"fully evidenced and weighted score {candidate.weighted_score} < {PRUNE_BELOW}"
    return None


# ---------------------------------------------------------------------------------------------
# Pareto analysis (raw objectives, not weighted scores)

PARETO_OBJECTIVES: tuple[tuple[str, int], ...] = (
    ("known_tco_term_usd", -1),
    ("min_performance_ratio", 1),
    ("resilience_rank", 1),
    ("hard_constraints_passed", 1),
    ("migration_feasibility", 1),
)


def dominates(a: ArchitectureCandidate, b: ArchitectureCandidate) -> bool:
    better_or_equal = all(direction * a.objectives[name] >= direction * b.objectives[name]
                          for name, direction in PARETO_OBJECTIVES)
    strictly = any(direction * a.objectives[name] > direction * b.objectives[name]
                   for name, direction in PARETO_OBJECTIVES)
    return better_or_equal and strictly


def pareto_analysis(candidates: tuple[ArchitectureCandidate, ...]) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    dominated_by = {}
    for candidate in candidates:
        dominators = tuple(other.candidate_id for other in candidates
                           if other is not candidate and dominates(other, candidate))
        if dominators:
            dominated_by[candidate.candidate_id] = dominators
    front = tuple(c.candidate_id for c in candidates if c.candidate_id not in dominated_by)
    return front, dominated_by


# ---------------------------------------------------------------------------------------------
# Configuration enumeration (meaningful moves over real catalogue entries)


def base_spec(profile: str, context: SearchContext) -> ConfigSpec | None:
    requirements = context.requirements
    regions = context.regions()
    if not regions:
        return None
    volume = requirements.storage_type if requirements.storage_type in ("gp3", "io2") else "gp3"
    interval = requirements.rpo_hours.value if requirements.rpo_hours.value > 0 else None
    if profile == "cost":
        options = [(choice, region) for region in regions for choice in context.eligible(region)[:1]]
        if not options:
            return None
        choice, region = min(options, key=lambda item: (item[0].on_demand_monthly_usd, item[1]))
        return ConfigSpec(profile, region, choice.spec.instance_type, volume_type=volume,
                          snapshot_interval_hours=interval,
                          change_summary=f"cheapest eligible instance across allowed regions ({choice.spec.instance_type} in {region})")
    region = regions[0]
    eligible = context.eligible(region)
    if not eligible:
        return None
    if profile == "performance":
        sustained = [c for c in eligible if c.sustained_ebs_mib_s is not None
                     and c.sustained_ebs_mib_s >= requirements.throughput_mib_s.value * Decimal("1.25")]
        choice = sustained[0] if sustained else eligible[0]
        return ConfigSpec(profile, region, choice.spec.instance_type, volume_type=volume,
                          performance_headroom=Decimal("1.25"), snapshot_interval_hours=interval,
                          change_summary=(f"cheapest instance with published sustained EBS bandwidth >= 1.25x required "
                                          f"throughput ({choice.spec.instance_type}); 25% IOPS/throughput headroom"))
    return ConfigSpec(profile, region, eligible[0].spec.instance_type, volume_type=volume, pattern="multi_az",
                      snapshot_interval_hours=interval,
                      change_summary=f"multi-AZ deployment of the cheapest eligible instance ({eligible[0].spec.instance_type})")


def _other_family(spec: ConfigSpec, context: SearchContext, nth: int, sustained_only: bool = False) -> ConfigSpec | None:
    current = spec.instance_type.split(".")[0]
    seen, picks = {current}, []
    for choice in context.eligible(spec.region):
        if choice.family in seen:
            continue
        if sustained_only and choice.sustained_ebs_mib_s is None:
            continue
        seen.add(choice.family)
        picks.append(choice)
    if len(picks) <= nth:
        return None
    pick = picks[nth]
    return replace(spec, instance_type=pick.spec.instance_type,
                   change_summary=f"instance family alternative: {pick.spec.instance_type}")


def _other_region(spec: ConfigSpec, context: SearchContext) -> ConfigSpec | None:
    for region in context.regions():
        if region == spec.region or region == spec.dr_region:
            continue
        same = context.choice(region, spec.instance_type)
        pick = same or (context.eligible(region)[0] if context.eligible(region) else None)
        if pick is None:
            continue
        return replace(spec, region=region, instance_type=pick.spec.instance_type,
                       change_summary=f"alternate allowed region {region} ({pick.spec.instance_type})")
    return None


def _larger_sustained(spec: ConfigSpec, context: SearchContext) -> ConfigSpec | None:
    current = context.choice(spec.region, spec.instance_type)
    if current is None:
        return None
    floor = current.sustained_ebs_mib_s or Decimal("0")
    for choice in context.eligible(spec.region):
        if choice.sustained_ebs_mib_s is not None and choice.sustained_ebs_mib_s > floor:
            return replace(spec, instance_type=choice.spec.instance_type,
                           change_summary=f"higher sustained EBS bandwidth instance: {choice.spec.instance_type}")
    return None


def _cross_region(spec: ConfigSpec, context: SearchContext, pattern: str) -> ConfigSpec | None:
    others = [region for region in context.regions() if region != spec.region]
    if not others:
        return None
    dr = others[0]
    fraction = Decimal("0.5") if pattern == "cross_region_warm_standby" else Decimal("0")
    label = "cross-region snapshot copies" if pattern == "multi_az_cross_region_backup" else "cross-region warm standby"
    return replace(spec, pattern=pattern, dr_region=dr, standby_fraction=fraction,
                   change_summary=f"{label} to {dr}")


def _purchase(option: str) -> Callable[[ConfigSpec, SearchContext], ConfigSpec | None]:
    def move(spec: ConfigSpec, _context: SearchContext) -> ConfigSpec | None:
        if spec.purchase_option == option:
            return None
        return replace(spec, purchase_option=option, change_summary=f"purchase commitment: {option}")
    return move


def _storage(volume: str) -> Callable[[ConfigSpec, SearchContext], ConfigSpec | None]:
    def move(spec: ConfigSpec, _context: SearchContext) -> ConfigSpec | None:
        if spec.volume_type == volume:
            return None
        return replace(spec, volume_type=volume, change_summary=f"storage alternative: {volume}")
    return move


def _headroom(factor: str) -> Callable[[ConfigSpec, SearchContext], ConfigSpec | None]:
    def move(spec: ConfigSpec, _context: SearchContext) -> ConfigSpec | None:
        if spec.performance_headroom >= Decimal(factor):
            return None
        return replace(spec, performance_headroom=Decimal(factor),
                       change_summary=f"provision {factor}x required IOPS/throughput")
    return move


def _tighter_snapshots(spec: ConfigSpec, _context: SearchContext) -> ConfigSpec | None:
    if spec.snapshot_interval_hours is None:
        return None
    return replace(spec, snapshot_interval_hours=spec.snapshot_interval_hours / 2,
                   change_summary=f"snapshot interval halved to {spec.snapshot_interval_hours / 2} h")


MOVES: dict[tuple[str, int], tuple[Callable[[ConfigSpec, SearchContext], ConfigSpec | None], ...]] = {
    ("cost", 2): (_purchase("reserved_3yr_no_upfront"), lambda s, c: _other_family(s, c, 0), _other_region),
    ("cost", 3): (_purchase("reserved_3yr_all_upfront"), _purchase("reserved_1yr_no_upfront"),
                  lambda s, c: _other_family(s, c, 1)),
    ("performance", 2): (_storage("io2"), _headroom("1.5"), _larger_sustained),
    ("performance", 3): (_purchase("reserved_1yr_no_upfront"), _purchase("reserved_3yr_no_upfront"),
                         lambda s, c: _other_family(s, c, 0, sustained_only=True)),
    ("balanced-resilience", 2): (lambda s, c: _cross_region(s, c, "multi_az_cross_region_backup"),
                                 lambda s, c: _cross_region(s, c, "cross_region_warm_standby"),
                                 _headroom("1.25"), lambda s, c: _other_family(s, c, 0)),
    ("balanced-resilience", 3): (_purchase("reserved_3yr_no_upfront"), _tighter_snapshots,
                                 _purchase("reserved_1yr_no_upfront")),
}


# ---------------------------------------------------------------------------------------------
# Search


@dataclass(frozen=True)
class SearchLimits:
    max_depth: int = 3
    max_branching: int = 3
    max_nodes: int = 30
    beam_width: int = 2
    max_seconds: float = 120
    max_cost_units: int = 90

    def __post_init__(self) -> None:
        if not 1 <= self.max_depth <= 3:
            raise ValueError("max_depth must be between 1 and 3")
        if not 1 <= self.max_branching <= 3:
            raise ValueError("max_branching must be between 1 and 3")
        if not 1 <= self.max_nodes <= 30:
            raise ValueError("max_nodes must be between 1 and 30")
        if self.beam_width < 1 or self.max_seconds <= 0 or self.max_cost_units < TOOL_CALLS_PER_EVALUATION:
            raise ValueError("beam_width, max_seconds and max_cost_units must allow at least one evaluation")


@dataclass(frozen=True)
class SearchResult:
    status: str  # completed | budget_exhausted | no_feasible
    stop_reason: str | None
    candidates: tuple[ArchitectureCandidate, ...]
    best_by_profile: dict[str, ArchitectureCandidate | None]
    profiles_without_feasible: tuple[str, ...]
    ranking: tuple[ArchitectureCandidate, ...]
    pareto_front: tuple[str, ...]
    dominated_by: dict[str, tuple[str, ...]]
    tco_reference_usd: Decimal | None
    counters: dict[str, float]
    trace: tuple[dict, ...]
    baseline: dict | None
    specs: dict[str, ConfigSpec] = field(default_factory=dict)
    open_issues: tuple[str, ...] = ()

    def candidate(self, candidate_id: str) -> ArchitectureCandidate:
        return next(c for c in self.candidates if c.candidate_id == candidate_id)


class _BudgetExhausted(Exception):
    pass


class TreeOfThoughtSearch:
    def __init__(self, context: SearchContext, limits: SearchLimits | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.context = context
        self.limits = limits or SearchLimits()
        self.clock = clock

    # budget-accounted evaluation
    def _evaluate(self, spec: ConfigSpec, candidate_id: str, parent_id: str | None, depth: int):
        if self._evaluations >= self.limits.max_nodes:
            raise _BudgetExhausted("node_budget")
        if self._cost_units + TOOL_CALLS_PER_EVALUATION > self.limits.max_cost_units:
            raise _BudgetExhausted("cost_budget")
        if self.clock() - self._started > self.limits.max_seconds:
            raise _BudgetExhausted("time_budget")
        self._evaluations += 1
        self._cost_units += TOOL_CALLS_PER_EVALUATION
        candidate = evaluate_spec(spec, self.context, candidate_id, parent_id, depth)
        if candidate is not None:
            self._specs[candidate.candidate_id] = spec
        return candidate

    def run(self) -> SearchResult:
        self._started = self.clock()
        self._evaluations = 0
        self._cost_units = 0
        self._specs: dict[str, ConfigSpec] = {}
        self._bound_cache: dict[tuple, Decimal] = {}
        self._bound_calls = 0
        trace: list[dict] = []
        evaluated: list[ArchitectureCandidate] = []
        seen: set[tuple] = set()
        stop_reason = None
        reference = None
        frontier: dict[str, list[ArchitectureCandidate]] = {profile: [] for profile in PROFILES}

        def record(candidate: ArchitectureCandidate) -> None:
            trace.append({"event": "evaluate", "candidate_id": candidate.candidate_id,
                          "parent_id": candidate.parent_id, "profile": candidate.objective_profile,
                          "depth": candidate.depth, "change": candidate.change_summary,
                          "status": candidate.status, "weighted_score": str(candidate.weighted_score),
                          "known_tco_term_usd": str(candidate.objectives["known_tco_term_usd"])})

        try:
            depth_one = []
            for profile in PROFILES:
                spec = base_spec(profile, self.context)
                if spec is None:
                    trace.append({"event": "no_configuration", "profile": profile,
                                  "reason": "no eligible instance type in any allowed region"})
                    continue
                seen.add(spec.key())
                candidate = self._evaluate(spec, f"{profile}-1", None, 1)
                if candidate is not None:
                    depth_one.append(candidate)
            usable = [c for c in depth_one if c.status != "infeasible"] or depth_one
            known = [c.objectives["known_tco_term_usd"] for c in usable if c.objectives["known_tco_term_usd"] > 0]
            reference = min(known) if known else None
            trace.append({"event": "tco_reference", "value": str(reference),
                          "term_months": self.context.requirements.term_months})
            for candidate in depth_one:
                scored = score_candidate(candidate, reference)
                evaluated.append(scored)
                record(scored)
            frontier = self._select(evaluated, trace, depth=1)

            for depth in range(2, self.limits.max_depth + 1):
                children: list[ArchitectureCandidate] = []
                for profile in PROFILES:
                    for parent in frontier[profile]:
                        parent_spec = self._specs[parent.candidate_id]
                        made = 0
                        for move in MOVES[(profile, depth)]:
                            if made >= self.limits.max_branching:
                                break
                            spec = move(parent_spec, self.context)
                            if spec is None:
                                continue
                            spec = replace(spec, profile=profile)
                            if spec.key() in seen:
                                continue
                            seen.add(spec.key())
                            made += 1
                            child = self._evaluate(spec, f"{parent.candidate_id}.{made}", parent.candidate_id, depth)
                            if child is None:
                                continue
                            child = score_candidate(child, reference)
                            evaluated.append(child)
                            children.append(child)
                            record(child)
                frontier = self._select(children, trace, depth)
        except _BudgetExhausted as exhausted:
            stop_reason = str(exhausted)
            trace.append({"event": "stop", "reason": stop_reason, "evaluations": self._evaluations,
                          "cost_units": self._cost_units})

        best_by_profile: dict[str, ArchitectureCandidate | None] = {}
        for profile in PROFILES:
            options = sorted((c for c in evaluated if c.objective_profile == profile and c.status != "infeasible"),
                             key=rank_key)
            best_by_profile[profile] = options[0] if options else None
        without = tuple(profile for profile, best in best_by_profile.items() if best is None)
        viable = tuple(c for c in evaluated if c.status != "infeasible")
        front, dominated_by = pareto_analysis(viable)
        ranking = tuple(sorted((c for c in best_by_profile.values() if c is not None), key=rank_key))
        status = "budget_exhausted" if stop_reason else ("no_feasible" if not viable else "completed")
        counters = {"evaluations": self._evaluations, "cost_units": self._cost_units,
                    "elapsed_seconds": round(self.clock() - self._started, 3),
                    "max_depth_reached": max((c.depth for c in evaluated), default=0),
                    "budget_bound_tco_calls": self._bound_calls}
        baseline = self._single_path_baseline(evaluated, reference)
        return SearchResult(status=status, stop_reason=stop_reason, candidates=tuple(evaluated),
                            best_by_profile=best_by_profile, profiles_without_feasible=without, ranking=ranking,
                            pareto_front=front, dominated_by=dominated_by, tco_reference_usd=reference,
                            counters=counters, trace=tuple(trace), baseline=baseline, specs=dict(self._specs),
                            open_issues=requirement_open_issues(self.context.requirements))

    def _select(self, candidates: list[ArchitectureCandidate], trace: list[dict], depth: int):
        frontier: dict[str, list[ArchitectureCandidate]] = {profile: [] for profile in PROFILES}
        for profile in PROFILES:
            ranked = sorted((c for c in candidates if c.objective_profile == profile), key=rank_key)
            for candidate in ranked:
                reason = should_prune(candidate) or self._budget_unreachable(candidate, depth)
                if reason:
                    trace.append({"event": "prune", "candidate_id": candidate.candidate_id, "reason": reason})
                    continue
                if len(frontier[profile]) < self.limits.beam_width:
                    frontier[profile].append(candidate)
                    trace.append({"event": "retain", "candidate_id": candidate.candidate_id, "depth": depth})
                else:
                    trace.append({"event": "beam_cut", "candidate_id": candidate.candidate_id, "depth": depth})
        return frontier

    def _budget_unreachable(self, candidate: ArchitectureCandidate, depth: int) -> str | None:
        requirements = self.context.requirements
        if (depth >= self.limits.max_depth or requirements.budget_usd is None
                or budget_basis(requirements)[0] != "monthly"):
            return None
        if not any(c.category == "budget" and c.status == "fail" for c in candidate.constraints):
            return None
        bound, calls = budget_lower_bound(self._specs[candidate.candidate_id], self.context, self._bound_cache)
        self._bound_calls += calls
        if bound > requirements.budget_usd:
            return (f"budget unreachable: lower bound {bound} USD/month for every "
                    f"reachable configuration > budget {requirements.budget_usd} USD")
        return None

    def _single_path_baseline(self, evaluated: list[ArchitectureCandidate], reference: Decimal | None) -> dict | None:
        """Greedy single path (beam 1, one profile) for comparison; uncounted against the search budget."""
        depth_one = sorted((c for c in evaluated if c.depth == 1 and should_prune(c) is None), key=rank_key)
        if not depth_one:
            return None
        current = depth_one[0]
        spec = self._specs[current.candidate_id]
        path = [current]
        for depth in range(2, self.limits.max_depth + 1):
            options = []
            for index, move in enumerate(MOVES[(current.objective_profile, depth)][: self.limits.max_branching], 1):
                child_spec = move(spec, self.context)
                if child_spec is None:
                    continue
                child = evaluate_spec(replace(child_spec, profile=current.objective_profile), self.context,
                                      f"baseline-{depth}.{index}", current.candidate_id, depth)
                if child is not None:
                    options.append((score_candidate(child, reference), child_spec))
            if not options:
                break
            options.sort(key=lambda item: rank_key(item[0]))
            current, spec = options[0]
            path.append(current)
        return {
            "path": [c.change_summary for c in path],
            "final_profile": current.objective_profile,
            "final_status": current.status,
            "final_weighted_score": str(current.weighted_score),
            "final_known_tco_term_usd": str(current.objectives["known_tco_term_usd"]),
        }
