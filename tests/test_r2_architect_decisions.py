"""R2 architect decisions: budget basis, upfront limit, commitment dependency, budget lower bound,
GPU memory scope and requirement open issues. All prices come from the SYNTHETIC test snapshot."""

from decimal import Decimal

import pytest

from diligence.domain.schemas import MeasuredValue, Units
from diligence.orchestration import tot
from diligence.orchestration.tot import (
    ConfigSpec,
    SearchContext,
    TreeOfThoughtSearch,
    budget_lower_bound,
    evaluate_spec,
)
from diligence.tools.architecture_sizing import instance_count_for
from diligence.tools.architecture_tco import CostAssumptions
from diligence.tools.constraints import evidence_requests, requirement_open_issues
from r2_helpers import evidence, synthetic_rate_card, workload

D = Decimal
CHANGE = CostAssumptions(daily_change_fraction=D("0.01"))
RESERVED = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", purchase_option="reserved_3yr_all_upfront",
                      snapshot_interval_hours=D("1"))
ON_DEMAND = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1"))


def _evaluate(spec, assumptions=CHANGE, **overrides):
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence(), assumptions)
    return evaluate_spec(spec, context, "c-1", None, 1)


def _budget(candidate):
    return next(c for c in candidate.constraints if c.category == "budget" and "budget (" in c.constraint)


def test_four_budget_bases_measure_different_amounts():
    base = _evaluate(RESERVED, budget_usd=D("5000"))
    tco = base.tco
    upfront = tco.upfront_commitment_usd
    assert upfront == D("9000.00")
    # Amortized run-rate spreads the upfront fee; first-month cash pays it at once.
    assert tco.month_one_cash_known_usd - tco.monthly_run_rate_known_usd == upfront - upfront / 36
    budget = (tco.monthly_run_rate_known_usd + tco.month_one_cash_known_usd) / 2
    amortized = _evaluate(RESERVED, budget_usd=budget)
    cash = _evaluate(RESERVED, budget_usd=budget, budget_cost_view="cash")
    assert _budget(amortized).constraint.startswith("monthly budget (amortized)")
    assert _budget(amortized).status != "fail"
    assert _budget(cash).constraint.startswith("monthly budget (cash)")
    assert _budget(cash).status == "fail"
    # A 60-month term buys two 36-month commitments; the unused 12 months are excluded when amortized.
    term60 = _evaluate(RESERVED, budget_usd=D("5000"), term_months=60).tco.term(60)
    assert term60.known_total_usd - term60.amortized_known_total_usd == D("3000.00")
    middle = (term60.known_total_usd + term60.amortized_known_total_usd) / 2
    term_amortized = _evaluate(RESERVED, budget_usd=middle, term_months=60, budget_period="term")
    term_cash = _evaluate(RESERVED, budget_usd=middle, term_months=60, budget_period="term",
                          budget_cost_view="cash")
    assert _budget(term_amortized).constraint.startswith("term budget (amortized)")
    assert _budget(term_amortized).status != "fail"
    assert _budget(term_cash).status == "fail"


def test_upfront_cash_limit_is_a_separate_hard_check():
    limited = _evaluate(RESERVED, budget_usd=D("5000"), upfront_cash_limit_usd=D("5000"))
    check = next(c for c in limited.constraints if c.constraint.startswith("upfront commitment payment"))
    assert check.status == "fail" and limited.status == "infeasible"
    on_demand = _evaluate(ON_DEMAND, budget_usd=D("5000"), upfront_cash_limit_usd=D("5000"))
    assert next(c for c in on_demand.constraints
                if c.constraint.startswith("upfront commitment payment")).status == "pass"
    assert not any(c.constraint.startswith("upfront commitment payment")
                   for c in _evaluate(RESERVED, budget_usd=D("5000")).constraints)


def test_commitment_dependency_is_labelled_only_when_on_demand_breaks_the_budget():
    on_demand_rate = _evaluate(ON_DEMAND, budget_usd=D("5000")).tco.monthly_run_rate_known_usd
    reserved_rate = _evaluate(RESERVED, budget_usd=D("5000")).tco.monthly_run_rate_known_usd
    assert reserved_rate < on_demand_rate
    budget = (reserved_rate + on_demand_rate) / 2
    dependent = _evaluate(RESERVED, budget_usd=budget)
    assert _budget(dependent).status != "fail"
    assert dependent.commitment_dependency is not None
    assert "reserved_3yr_all_upfront" in dependent.commitment_dependency
    assert "financial approval" in dependent.commitment_dependency
    assert _evaluate(RESERVED, budget_usd=D("5000")).commitment_dependency is None  # fits either way
    assert _evaluate(ON_DEMAND, budget_usd=budget).commitment_dependency is None  # nothing committed


def _unbounded(monkeypatch, **overrides):
    monkeypatch.setattr(tot.TreeOfThoughtSearch, "_budget_unreachable", lambda self, candidate, depth: None)
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence(), CHANGE)
    return context, TreeOfThoughtSearch(context).run()


@pytest.mark.parametrize("overrides", [
    {},
    {"budget_usd": D("1000")},
    {"budget_usd": D("2500"), "iops": MeasuredValue(value=D("20000"), unit=Units.IOPS)},
    {"budget_usd": D("1200"), "storage_type": "io2"},
])
def test_budget_lower_bound_never_exceeds_any_reachable_run_rate(monkeypatch, overrides):
    context, result = _unbounded(monkeypatch, **overrides)
    checked = 0
    for candidate in result.candidates:
        bound, _calls = budget_lower_bound(result.specs[candidate.candidate_id], context)
        reachable = [c for c in result.candidates
                     if c.candidate_id == candidate.candidate_id or c.candidate_id.startswith(candidate.candidate_id + ".")]
        for other in reachable:
            assert bound <= other.tco.monthly_run_rate_known_usd, (candidate.candidate_id, other.candidate_id)
            checked += 1
    assert checked > len(result.candidates)


def test_bound_prunes_with_a_reason_and_counts_its_tool_calls():
    context = SearchContext(workload(budget_usd=D("500")), synthetic_rate_card(), evidence(), CHANGE)
    result = TreeOfThoughtSearch(context).run()
    reasons = [e["reason"] for e in result.trace if e["event"] == "prune"]
    assert reasons and all(r.startswith("budget unreachable") for r in reasons)
    assert all(c.depth == 1 for c in result.candidates)
    assert result.counters["budget_bound_tco_calls"] > 0
    # Term budgets are not bounded: the search keeps exploring them.
    term = SearchContext(workload(budget_usd=D("18000"), budget_period="term"), synthetic_rate_card(),
                         evidence(), CHANGE)
    term_result = TreeOfThoughtSearch(term).run()
    assert not any(e["event"] == "prune" and e["reason"].startswith("budget unreachable") for e in term_result.trace)


def _gpu(**overrides):
    fields = dict(gpu_count=2, gpu_vram_gib=MeasuredValue(value=D("48"), unit=Units.GIB),
                  cpu_vcpu=MeasuredValue(value=D("32"), unit=Units.VCPU),
                  ram_gib=MeasuredValue(value=D("128"), unit=Units.GIB),
                  hard_constraints=("GPU VRAM >= 48 GiB",))
    fields.update(overrides)
    return workload(**fields)


def test_gpu_memory_scope_aggregate_needs_sharding_confirmation():
    specs = {spec.instance_type: spec for spec in synthetic_rate_card().instance_specs("us-east-1")}
    g5 = specs["g5.12xlarge"]  # 4 x 24 GiB
    assert instance_count_for(g5, _gpu()) is None  # unstated -> per GPU
    assert instance_count_for(g5, _gpu(gpu_memory_scope="per_gpu")) is None
    assert instance_count_for(g5, _gpu(gpu_memory_scope="aggregate")) is None  # sharding unconfirmed
    aggregate = _gpu(gpu_memory_scope="aggregate", gpu_model_sharding_supported=True)
    assert instance_count_for(g5, aggregate) == 1
    candidate = evaluate_spec(ConfigSpec("cost", "us-east-1", "g5.12xlarge", snapshot_interval_hours=D("1")),
                              SearchContext(aggregate, synthetic_rate_card(), evidence(), CHANGE), "g-1", None, 1)
    line = next(l for l in candidate.capacity if l.dimension == "gpu_memory_per_gpu")
    assert line.required == D("24") and line.provisioned == D("24")
    vram = next(c for c in candidate.constraints if c.constraint == "GPU VRAM >= 48 GiB")
    assert vram.status == "pass" and "aggregate across 2 GPUs" in vram.detail


def test_open_issues_name_unstated_interpretations():
    issues = requirement_open_issues(_gpu())
    assert any(i.startswith("budget basis not stated") for i in issues)
    assert any(i.startswith("gpu_memory_scope not stated") for i in issues)
    issues = requirement_open_issues(_gpu(gpu_memory_scope="aggregate", budget_period="monthly",
                                          budget_cost_view="amortized"))
    assert issues == ("gpu_memory_scope=aggregate requires gpu_model_sharding_supported=true; "
                      "requirement applied per GPU until the serving stack's model sharding is confirmed",)
    stated = workload(budget_period="monthly", budget_cost_view="amortized")
    assert requirement_open_issues(stated) == ()
    context = SearchContext(_gpu(budget_usd=D("50000")), synthetic_rate_card(), evidence(), CHANGE)
    assert TreeOfThoughtSearch(context).run().open_issues == requirement_open_issues(context.requirements)


def test_conditional_candidates_carry_a_classified_evidence_work_list():
    candidate = _evaluate(ON_DEMAND, budget_usd=D("5000"), latency_ms=MeasuredValue(value=D("20"), unit=Units.MS),
                          hard_constraints=("US data residency", "RPO <= 1 hour", "US continuity control"))
    assert candidate.status == "conditional"
    requests = {r["constraint"]: r["resolution"] for r in evidence_requests(candidate.constraints)}
    unknown = {c.constraint for c in candidate.constraints if c.hard and c.status == "unknown"}
    assert set(requests) == unknown
    assert requests["US continuity control"] == "human_decision"
    assert any(k.startswith("availability") and v == "public_documentation" for k, v in requests.items())
    assert any(k.startswith("latency") and v == "benchmark_or_measurement" for k, v in requests.items())
    assert any(k.startswith("RTO") and v == "benchmark_or_measurement" for k, v in requests.items())
