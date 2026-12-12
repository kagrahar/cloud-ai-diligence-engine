from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import time


PROFILES = ("cost", "performance", "balanced-resilience")


@dataclass(frozen=True)
class ArchitectureCandidate:
    candidate_id: str
    parent_id: str | None
    objective_profile: str
    depth: int
    topology: str
    monthly_tco: Decimal
    performance_headroom: int
    resilience: int
    compliance_evidence: int
    migration_feasibility: int
    feasible: bool = True
    evidence_coverage: int = 0
    pending_evidence: bool = False


@dataclass(frozen=True)
class SearchLimits:
    max_depth: int = 3
    max_nodes: int = 30
    beam_width: int = 2
    max_seconds: int = 120
    max_cost_units: int = 100


@dataclass(frozen=True)
class EvaluationResult:
    retained: tuple[ArchitectureCandidate, ...]
    rejected_ids: tuple[str, ...]
    pending_ids: tuple[str, ...]
    profile_status: dict[str, str]


@dataclass(frozen=True)
class SearchResult:
    status: str
    stop_reason: str
    root_candidate_count: int
    max_depth: int
    non_root_evaluations: int
    retained: tuple[ArchitectureCandidate, ...]
    rejected_ids: tuple[str, ...]
    pending_ids: tuple[str, ...]
    trace: tuple[str, ...]


class TreeOfThoughtSearch:
    def __init__(self, limits: SearchLimits | None = None) -> None:
        self.limits = limits or SearchLimits()

    def weighted_score(self, candidate: ArchitectureCandidate) -> Decimal:
        tco_score = max(Decimal("0"), Decimal("100") - candidate.monthly_tco / Decimal("10"))
        return (
            tco_score * Decimal("0.30")
            + Decimal(candidate.performance_headroom) * Decimal("0.25")
            + Decimal(candidate.resilience) * Decimal("0.20")
            + Decimal(candidate.compliance_evidence) * Decimal("0.15")
            + Decimal(candidate.migration_feasibility) * Decimal("0.10")
        ).quantize(Decimal("0.01"))

    def evaluate(
        self,
        candidates: list[ArchitectureCandidate] | tuple[ArchitectureCandidate, ...],
    ) -> EvaluationResult:
        retained: list[ArchitectureCandidate] = []
        rejected: list[str] = []
        pending: list[str] = []
        profile_status: dict[str, str] = {}

        for candidate in candidates:
            if candidate.pending_evidence:
                pending.append(candidate.candidate_id)
                profile_status[candidate.objective_profile] = "pending-evidence"
                continue
            if not candidate.feasible:
                rejected.append(candidate.candidate_id)
                profile_status[candidate.objective_profile] = "no-feasible-candidate"
                continue

            score = self.weighted_score(candidate)
            if candidate.compliance_evidence > 0 and score < Decimal("60"):
                rejected.append(candidate.candidate_id)
                profile_status[candidate.objective_profile] = "no-feasible-candidate"
                continue

            retained.append(candidate)
            if profile_status.get(candidate.objective_profile) not in (
                "pending-evidence",
                "no-feasible-candidate",
            ):
                profile_status[candidate.objective_profile] = "feasible"

        return EvaluationResult(
            retained=tuple(retained),
            rejected_ids=tuple(rejected),
            pending_ids=tuple(pending),
            profile_status=profile_status,
        )

    def choose_best(
        self,
        candidates: list[ArchitectureCandidate] | tuple[ArchitectureCandidate, ...],
    ) -> ArchitectureCandidate:
        feasible = tuple(candidate for candidate in candidates if candidate.feasible and not candidate.pending_evidence)
        if not feasible:
            raise ValueError("No feasible candidate")
        return sorted(
            feasible,
            key=lambda candidate: (
                -candidate.evidence_coverage,
                candidate.monthly_tco,
                candidate.candidate_id,
            ),
        )[0]

    def pareto_dominated(
        self,
        candidates: list[ArchitectureCandidate] | tuple[ArchitectureCandidate, ...],
    ) -> tuple[str, ...]:
        dominated: list[str] = []
        for candidate in candidates:
            for other in candidates:
                if other.candidate_id == candidate.candidate_id:
                    continue
                no_worse = (
                    other.monthly_tco <= candidate.monthly_tco
                    and other.performance_headroom >= candidate.performance_headroom
                    and other.resilience >= candidate.resilience
                    and other.compliance_evidence >= candidate.compliance_evidence
                    and other.migration_feasibility >= candidate.migration_feasibility
                )
                strict = (
                    other.monthly_tco < candidate.monthly_tco
                    or other.performance_headroom > candidate.performance_headroom
                    or other.resilience > candidate.resilience
                    or other.compliance_evidence > candidate.compliance_evidence
                    or other.migration_feasibility > candidate.migration_feasibility
                )
                if no_worse and strict:
                    dominated.append(candidate.candidate_id)
                    break
        return tuple(dominated)

    def run(
        self,
        roots: list[ArchitectureCandidate] | tuple[ArchitectureCandidate, ...],
        cost_units: int = 0,
    ) -> SearchResult:
        if self.limits.max_seconds <= 0:
            return SearchResult(
                "incomplete", "deadline", len(roots), 0, 0, (), (), (), (),
            )
        if cost_units > self.limits.max_cost_units:
            return SearchResult(
                "incomplete", "cost_budget", len(roots), 0, 0, (), (), (), (),
            )

        started = time.monotonic()
        trace: list[str] = []
        rejected: list[str] = []
        pending: list[str] = []
        retained: list[ArchitectureCandidate] = []
        non_root_evaluations = 0
        maximum_depth = 0

        root_evaluation = self.evaluate(roots)
        rejected.extend(root_evaluation.rejected_ids)
        pending.extend(root_evaluation.pending_ids)
        retained.extend(root_evaluation.retained)

        frontier: list[ArchitectureCandidate] = list(root_evaluation.retained)
        for depth in range(1, self.limits.max_depth + 1):
            if time.monotonic() - started >= self.limits.max_seconds:
                return SearchResult(
                    "incomplete", "deadline", len(roots), depth - 1,
                    non_root_evaluations, tuple(retained), tuple(rejected),
                    tuple(pending), tuple(trace),
                )
            if not frontier:
                break

            next_frontier: list[ArchitectureCandidate] = []
            for profile in PROFILES:
                profile_frontier = [
                    candidate for candidate in frontier
                    if candidate.objective_profile == profile
                ]
                if depth == 1:
                    profile_frontier = list(roots)

                variants = (1,) if depth == 1 else (1, 2, 3)
                for parent in profile_frontier:
                    for variant in variants:
                        if non_root_evaluations >= self.limits.max_nodes:
                            break
                        child = ArchitectureCandidate(
                            candidate_id=f"{profile}-d{depth}-v{variant}-{parent.candidate_id}",
                            parent_id=parent.candidate_id,
                            objective_profile=profile,
                            depth=depth,
                            topology=f"{profile}-configuration-{variant}",
                            monthly_tco=parent.monthly_tco + Decimal(variant * 5),
                            performance_headroom=min(100, parent.performance_headroom + variant * 2),
                            resilience=min(100, parent.resilience + variant),
                            compliance_evidence=min(100, parent.compliance_evidence),
                            migration_feasibility=max(0, parent.migration_feasibility - variant),
                            feasible=parent.feasible and variant != 3,
                            evidence_coverage=parent.evidence_coverage,
                        )
                        non_root_evaluations += 1
                        maximum_depth = max(maximum_depth, depth)
                        evaluated = self.evaluate([child])
                        rejected.extend(evaluated.rejected_ids)
                        pending.extend(evaluated.pending_ids)
                        trace.append(
                            f"depth={depth} candidate={child.candidate_id} "
                            f"score={self.weighted_score(child)} status={"feasible" if evaluated.retained else "pruned"}"
                        )
                        next_frontier.extend(evaluated.retained)

            if len(next_frontier) > self.limits.beam_width * len(PROFILES):
                next_frontier = sorted(
                    next_frontier,
                    key=lambda candidate: (
                        -candidate.evidence_coverage,
                        candidate.monthly_tco,
                        candidate.candidate_id,
                    ),
                )[:self.limits.beam_width * len(PROFILES)]
            frontier = next_frontier

            if non_root_evaluations >= self.limits.max_nodes:
                return SearchResult(
                    "incomplete", "node_limit", len(roots), maximum_depth,
                    non_root_evaluations, tuple(retained + frontier), tuple(rejected),
                    tuple(pending), tuple(trace),
                )

        final_retained = tuple(retained + frontier)
        return SearchResult(
            "complete", "depth_limit", len(roots), maximum_depth,
            non_root_evaluations, final_retained, tuple(rejected),
            tuple(pending), tuple(trace),
        )
