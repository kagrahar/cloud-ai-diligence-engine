"""R6 Task 4 (OI-03): objective-profile integrity for search and model-proposed candidates.

Offline: the proposer is a scripted test double and the rate card is SYNTHETIC (tests/r2_helpers.py).
"""

from dataclasses import dataclass
from decimal import Decimal
import json

from diligence.agents.architecture_specialist import select_alternatives
from diligence.orchestration.model_proposals import allowed_patterns, proposal_schema, run_model_proposals
from diligence.orchestration.tot import (
    SearchContext,
    TreeOfThoughtSearch,
    candidate_profile_violation,
    material_key,
    profile_violation,
)
from diligence.tools.architecture_tco import CostAssumptions
from r2_helpers import evidence, synthetic_rate_card, workload

D = Decimal


@dataclass
class Execution:
    response: str
    status: str = "success"
    provider: str = "scripted-test"
    model: str = "fake"
    mode: str = "offline"
    latency_ms: int = 1
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class Proposer:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts, self.schemas = [], []

    def complete(self, prompt, response_schema=None):
        self.prompts.append(prompt)
        self.schemas.append(response_schema)
        return Execution(json.dumps(self.responses.pop(0)))


def proposal(**overrides):
    base = {"target_profile": "balanced-resilience", "region": "us-east-1", "instance_type": "r6i.4xlarge",
            "purchase_option": "on_demand", "volume_type": "gp3", "performance_headroom": 1.0,
            "pattern": "single_az", "dr_region": None, "rationale": "cheaper"}
    base.update(overrides)
    return base


def _setup(**overrides):
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence(),
                            CostAssumptions(daily_change_fraction=D("0.01")))
    return context, TreeOfThoughtSearch(context).run()


def test_rules():
    assert profile_violation("balanced-resilience", "single_az")
    assert profile_violation("balanced-resilience", "multi_az") is None
    assert profile_violation("performance", "single_az", D("1.0"))
    assert profile_violation("performance", "single_az", D("1.25")) is None
    assert profile_violation("cost", "single_az", D("1.0")) is None


def test_search_never_produces_a_mislabelled_candidate():
    for budget in ("1500", "5000", "900"):
        _, result = _setup(budget_usd=D(budget))
        assert [c.candidate_id for c in result.candidates if candidate_profile_violation(c)] == []


def test_single_az_proposal_labelled_balanced_resilience_is_rejected():
    context, result = _setup(budget_usd=D("1500"))
    model = Proposer({"assessment": "a", "proposals": [proposal()]}, {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    entry = outcome.rounds[0]["proposals"][0]
    assert not entry["accepted"]
    assert entry["rejection"].startswith("mislabelled profile: balanced-resilience requires a multi-AZ")
    assert outcome.evaluated == []


def test_performance_proposal_without_headroom_is_rejected():
    context, result = _setup(budget_usd=D("5000"))
    model = Proposer({"assessment": "a", "proposals": [proposal(target_profile="performance")]},
                     {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    assert "performance requires performance_headroom >= 1.25" in outcome.rounds[0]["proposals"][0]["rejection"]


def test_repeated_rejected_proposal_is_not_revalidated():
    context, result = _setup(budget_usd=D("1500"))
    bad = proposal()
    model = Proposer({"assessment": "a", "proposals": [bad]}, {"assessment": "b", "proposals": [bad]})
    outcome = run_model_proposals(context, result, model)
    assert outcome.rounds[1]["proposals"][0]["rejection"].startswith("repeat of a proposal already rejected")
    assert "Do not resubmit a proposal listed in FEEDBACK as rejected" in model.prompts[0]


def test_cross_region_patterns_only_offered_with_two_regions():
    single, _ = _setup()
    assert allowed_patterns(single) == ("single_az", "multi_az")
    enum = proposal_schema(single)["properties"]["proposals"]["items"]["properties"]["pattern"]["enum"]
    assert enum == ["single_az", "multi_az"]
    double, _ = _setup(allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=())
    assert "cross_region_warm_standby" in allowed_patterns(double)


def test_accepted_model_candidate_is_labelled_and_ranked_with_search_candidates():
    context, result = _setup(budget_usd=D("5000"))
    model = Proposer({"assessment": "a", "proposals": [proposal(target_profile="cost", instance_type="c6i.8xlarge", volume_type="io2",
                                                                purchase_option="reserved_3yr_no_upfront")]},
                     {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    assert outcome.evaluated and outcome.evaluated[0].origin == "model_proposal"
    assert all(c.origin == "search" for c in result.candidates)
    selected, _ = select_alternatives([*result.candidates, *outcome.evaluated])
    assert {c.objective_profile for c in selected} == {"cost", "performance", "balanced-resilience"}


def test_infeasible_resilient_alternative_is_kept_as_trade_off():
    """Budget too small for multi-AZ: balanced-resilience still shows its best (infeasible) multi-AZ design,
    never a single-AZ design relabelled as resilient."""
    context, result = _setup(budget_usd=D("900"))
    model = Proposer({"assessment": "a", "proposals": [proposal(instance_type="m6i.4xlarge")]},
                     {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    selected, _ = select_alternatives([*result.candidates, *outcome.evaluated])
    resilient = [c for c in selected if c.objective_profile == "balanced-resilience"]
    assert resilient and resilient[0].resilience.pattern != "single_az"
    assert resilient[0].status == "infeasible"


def test_alternatives_that_differ_only_in_headroom_are_not_both_shown():
    _, result = _setup(budget_usd=D("5000"))
    by_id = {c.candidate_id: c for c in result.candidates}
    cost = sorted((c for c in result.candidates if c.objective_profile == "cost"), key=lambda c: c.candidate_id)[0]
    # A copy of the cost design relabelled as a performance node with only headroom changed.
    clone = cost.model_copy(update={"candidate_id": "clone", "objective_profile": "performance",
                                    "weighted_score": D("100")})
    selected, notes = select_alternatives([cost, clone])
    keys = [material_key(c) for c in selected]
    assert len(keys) == len(set(keys))
    assert any("not materially different" in note or "no materially different" in note for note in notes)
    assert by_id  # search ran
