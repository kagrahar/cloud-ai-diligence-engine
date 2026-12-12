from decimal import Decimal

import pytest

from diligence.orchestration.tot import (
    ArchitectureCandidate,
    SearchLimits,
    TreeOfThoughtSearch,
)


def candidate(candidate_id: str, profile: str, depth: int = 0,
             monthly_tco: str = "100.00", performance: int = 80,
             resilience: int = 80, evidence: int = 80,
             migration: int = 80, feasible: bool = True,
             pending_evidence: bool = False, parent_id: str | None = None):
    return ArchitectureCandidate(
        candidate_id=candidate_id,
        parent_id=parent_id,
        objective_profile=profile,
        depth=depth,
        topology=candidate_id,
        monthly_tco=Decimal(monthly_tco),
        performance_headroom=performance,
        resilience=resilience,
        compliance_evidence=evidence,
        migration_feasibility=migration,
        feasible=feasible,
        evidence_coverage=evidence,
        pending_evidence=pending_evidence,
    )


def test_profile_and_depth_limits_are_enforced():
    search = TreeOfThoughtSearch(SearchLimits(max_depth=3, max_nodes=30, beam_width=2))
    result = search.run([candidate("root", "balanced-resilience")])

    assert result.root_candidate_count == 1
    assert result.max_depth == 3
    assert result.non_root_evaluations <= 30


def test_hard_constraint_pruning_is_not_scored_as_feasible():
    search = TreeOfThoughtSearch(SearchLimits())
    infeasible = candidate("bad", "cost", feasible=False)
    result = search.evaluate([infeasible])

    assert result.rejected_ids == ("bad",)
    assert result.retained == ()


def test_tie_break_prefers_evidence_then_lower_tco_then_stable_id():
    search = TreeOfThoughtSearch(SearchLimits())
    candidates = (
        candidate("c-b", "cost", monthly_tco="100.00", evidence=90),
        candidate("c-a", "cost", monthly_tco="100.00", evidence=90),
        candidate("c-c", "cost", monthly_tco="110.00", evidence=95),
    )
    assert search.choose_best(candidates).candidate_id == "c-c"

    tied = (
        candidate("c-b", "cost", monthly_tco="100.00", evidence=90),
        candidate("c-a", "cost", monthly_tco="100.00", evidence=90),
    )
    assert search.choose_best(tied).candidate_id == "c-a"


def test_pending_evidence_is_escalated_and_not_scored_as_pass():
    search = TreeOfThoughtSearch(SearchLimits())
    pending = candidate("pending", "performance", pending_evidence=True)
    result = search.evaluate([pending])

    assert result.pending_ids == ("pending",)
    assert result.retained == ()


def test_budget_expiry_returns_incomplete_status():
    search = TreeOfThoughtSearch(SearchLimits(max_cost_units=1))
    result = search.run(
        [candidate("root", "cost")],
        cost_units=2,
    )

    assert result.status == "incomplete"
    assert result.stop_reason == "cost_budget"


def test_timeout_returns_incomplete_status():
    search = TreeOfThoughtSearch(SearchLimits(max_seconds=0))
    result = search.run([candidate("root", "performance")])

    assert result.status == "incomplete"
    assert result.stop_reason == "deadline"


def test_pareto_dominance_identifies_dominated_candidate():
    search = TreeOfThoughtSearch(SearchLimits())
    candidates = (
        candidate("dominant", "cost", monthly_tco="80.00", performance=90, resilience=90),
        candidate("dominated", "cost", monthly_tco="100.00", performance=80, resilience=80),
    )

    dominated = search.pareto_dominated(candidates)
    assert dominated == ("dominated",)


def test_no_feasible_profile_is_reported():
    search = TreeOfThoughtSearch(SearchLimits())
    result = search.evaluate([candidate("bad", "performance", feasible=False)])

    assert result.profile_status == {"performance": "no-feasible-candidate"}
