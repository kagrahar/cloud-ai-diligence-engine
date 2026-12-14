"""M4 / R2 gate tests for the bounded Tree-of-Thought search over real configurations.

Plan gates: node cap, depth, beam diversity, pruning, ties, branch isolation, pending evidence,
budget expiry, Pareto correctness, no-feasible scenario, single-path baseline comparison.
All runs use the SYNTHETIC test price snapshot from r2_helpers.py.
"""

from decimal import Decimal
import itertools

import pytest

from diligence.orchestration.tot import (
    PROFILES,
    WEIGHTS,
    SearchContext,
    SearchLimits,
    TreeOfThoughtSearch,
    dominates,
    pareto_analysis,
    rank_key,
)
from diligence.tools.architecture_tco import CostAssumptions
from r2_helpers import evidence, synthetic_rate_card, workload

D = Decimal


def _search(limits=None, clock=None, assumptions=None, **overrides):
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence(),
                            assumptions or CostAssumptions(daily_change_fraction=D("0.01")))
    kwargs = {"clock": clock} if clock else {}
    return TreeOfThoughtSearch(context, limits, **kwargs).run()


def test_limits_are_validated():
    for bad in ({"max_depth": 4}, {"max_branching": 4}, {"max_nodes": 31}, {"max_cost_units": 2}):
        with pytest.raises(ValueError):
            SearchLimits(**bad)


def test_node_cap_depth_and_branching_are_enforced():
    result = _search(budget_usd=D("5000"))
    assert result.status == "completed"
    assert len(result.candidates) <= 30
    assert result.counters["evaluations"] <= 30
    assert max(c.depth for c in result.candidates) == 3
    children = {}
    for candidate in result.candidates:
        if candidate.parent_id:
            children.setdefault(candidate.parent_id, []).append(candidate)
    assert all(len(kids) <= 3 for kids in children.values())


def test_every_profile_is_represented_and_beam_is_stratified():
    result = _search(budget_usd=D("5000"))
    assert {c.objective_profile for c in result.candidates if c.depth == 1} == set(PROFILES)
    retained = [e for e in result.trace if e["event"] == "retain"]
    for depth in (1, 2, 3):
        per_profile = {}
        for event in retained:
            if event["depth"] == depth:
                profile = result.candidate(event["candidate_id"]).objective_profile
                per_profile[profile] = per_profile.get(profile, 0) + 1
        assert all(count <= 2 for count in per_profile.values())
    assert all(result.best_by_profile[p] is not None for p in PROFILES)


def test_candidates_are_real_configurations_with_costs_and_constraints():
    result = _search(budget_usd=D("5000"))
    for candidate in result.candidates:
        assert candidate.provider == "AWS" and candidate.region in ("us-east-1",)
        assert candidate.compute.spec.instance_type in {"m6i.4xlarge", "c6i.8xlarge", "r6i.4xlarge"}
        assert candidate.storage.total_size_gib >= 8192
        assert {line.dimension for line in candidate.capacity} >= {"vcpu", "memory", "storage", "volume_iops"}
        assert candidate.evidence_ids and candidate.rate_ids
        assert candidate.tco.term(36).known_total_usd > 0 and candidate.tco.term(60).known_total_usd > 0
        assert candidate.constraints
        assert candidate.resilience.pattern in {"single_az", "multi_az"}  # only one allowed region


def test_weighted_score_is_applied_consistently():
    result = _search(budget_usd=D("5000"))
    for candidate in result.candidates:
        expected = sum((WEIGHTS[k] * v for k, v in candidate.scores.items()), D("0")).quantize(D("0.01"))
        assert candidate.weighted_score == expected
        assert set(candidate.scores) == set(WEIGHTS)
    # beam selection follows the same ranking: a retained node never ranks below a cut sibling
    retained = {e["candidate_id"] for e in result.trace if e["event"] == "retain"}
    cut = {e["candidate_id"] for e in result.trace if e["event"] == "beam_cut"}
    for kept, dropped in itertools.product(retained, cut):
        a, b = result.candidate(kept), result.candidate(dropped)
        if a.depth == b.depth and a.objective_profile == b.objective_profile:
            assert rank_key(a) < rank_key(b)


def test_tco_reference_is_fixed_from_depth_one():
    result = _search(budget_usd=D("5000"))
    depth_one = [c for c in result.candidates if c.depth == 1 and c.status != "infeasible"]
    assert result.tco_reference_usd == min(c.objectives["known_tco_term_usd"] for c in depth_one)


def test_structural_failures_are_pruned_but_budget_failures_stay_expandable():
    # Budget 1500 is below every on-demand run-rate; commitments at depth 2-3 can fix that for the
    # cost profile, so its root is expanded. Budget-only failures are pruned only by the lower bound.
    result = _search()
    reasons = {e["candidate_id"]: e["reason"] for e in result.trace if e["event"] == "prune"}
    budget_only = [c for c in result.candidates if c.depth == 1 and c.status == "infeasible"
                   and {x.category for x in c.constraints if x.status == "fail"} == {"budget"}]
    assert budget_only
    assert "cost-1" not in reasons
    assert any(c.parent_id == "cost-1" for c in result.candidates)
    assert all(reasons[c.candidate_id].startswith("budget unreachable")
               for c in budget_only if c.candidate_id in reasons)
    # A residency failure is structural: no allowed region satisfies EU residency -> nodes are pruned.
    residency = _search(hard_constraints=("EU data residency",), data_sovereignty=(), budget_usd=D("5000"))
    assert residency.status == "no_feasible"
    assert all(c.depth == 1 for c in residency.candidates)
    assert {e["event"] for e in residency.trace} >= {"prune"}


def test_infeasible_candidates_are_never_results():
    result = _search()
    for best in result.best_by_profile.values():
        assert best is None or best.status != "infeasible"
    assert all(result.candidate(cid).status != "infeasible" for cid in result.pareto_front)


def test_pending_evidence_makes_candidates_conditional_not_feasible():
    result = _search(budget_usd=D("5000"))
    for candidate in result.candidates:
        unknown = [c for c in candidate.constraints if c.status == "unknown"]
        assert unknown  # availability and RTO have no evidence
        assert candidate.status in {"conditional", "infeasible"}
        assert candidate.scores["compliance"] < 100


def test_tie_break_prefers_evidence_then_lower_tco_then_id():
    result = _search(budget_usd=D("5000"))
    base = result.candidates[0]

    def variant(cid, coverage, tco):
        objectives = dict(base.objectives, evidence_coverage=D(coverage), known_tco_term_usd=D(tco))
        return base.model_copy(update={"candidate_id": cid, "objectives": objectives, "weighted_score": D("70")})

    ordered = sorted([variant("c-b", "0.8", "100"), variant("c-a", "0.8", "100"),
                      variant("c-c", "0.9", "120"), variant("c-d", "0.8", "90")], key=rank_key)
    assert [c.candidate_id for c in ordered] == ["c-c", "c-d", "c-a", "c-b"]


def test_branch_isolation_children_change_one_aspect_of_their_parent():
    result = _search(budget_usd=D("5000"))
    by_id = {c.candidate_id: c for c in result.candidates}
    for child in result.candidates:
        if not child.parent_id:
            continue
        parent = by_id[child.parent_id]
        assert child.objective_profile == parent.objective_profile
        assert child.candidate_id.startswith(parent.candidate_id + ".")
        differences = [
            child.compute.spec.instance_type != parent.compute.spec.instance_type,
            child.compute.purchase_option != parent.compute.purchase_option,
            child.storage.volume_type != parent.storage.volume_type,
            child.storage.provisioned_iops_per_volume != parent.storage.provisioned_iops_per_volume,
            child.resilience.pattern != parent.resilience.pattern,
            child.resilience.snapshot_interval_hours != parent.resilience.snapshot_interval_hours,
            child.region != parent.region,
        ]
        assert any(differences), child.candidate_id


def test_node_budget_expiry():
    result = _search(SearchLimits(max_nodes=5), budget_usd=D("5000"))
    assert result.status == "budget_exhausted" and result.stop_reason == "node_budget"
    assert result.counters["evaluations"] == 5 and len(result.candidates) == 5


def test_cost_budget_expiry_is_cumulative():
    result = _search(SearchLimits(max_cost_units=10), budget_usd=D("5000"))
    assert result.status == "budget_exhausted" and result.stop_reason == "cost_budget"
    assert result.counters["cost_units"] == 9 and result.counters["evaluations"] == 3


def test_time_budget_expiry():
    ticks = itertools.count(0, 10)
    result = _search(SearchLimits(max_seconds=25), clock=lambda: next(ticks), budget_usd=D("5000"))
    assert result.status == "budget_exhausted" and result.stop_reason == "time_budget"
    assert result.counters["evaluations"] < 30


def test_pareto_dominance_on_raw_objectives():
    result = _search(budget_usd=D("5000"))
    viable = tuple(c for c in result.candidates if c.status != "infeasible")
    front, dominated_by = pareto_analysis(viable)
    assert front
    for cid, dominators in dominated_by.items():
        for dominator in dominators:
            assert dominates(result.candidate(dominator), result.candidate(cid))
    for a in front:
        assert not any(dominates(other, result.candidate(a)) for other in viable)
    assert set(front) == set(result.pareto_front)


def test_no_feasible_scenario_reports_every_profile():
    result = _search(budget_usd=D("100"))
    assert result.status == "no_feasible"
    assert set(result.profiles_without_feasible) == set(PROFILES)
    assert result.ranking == () and result.pareto_front == ()


def test_single_path_baseline_is_reported_for_comparison():
    result = _search(budget_usd=D("5000"))
    baseline = result.baseline
    assert baseline is not None and len(baseline["path"]) == 3
    assert set(baseline) == {"path", "final_profile", "final_status", "final_weighted_score",
                             "final_known_tco_term_usd"}
    # The baseline is not counted against the search budget.
    assert result.counters["evaluations"] == len(result.candidates)
