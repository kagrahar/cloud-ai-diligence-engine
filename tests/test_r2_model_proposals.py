"""R2 model-proposal step: validation, tool evaluation and feedback, with a SCRIPTED fake model.

The fake model below returns fixed JSON so the loop can be tested offline. It is not a model and its
responses are not evidence of model behaviour; live behaviour is verified on Colab.
"""

from dataclasses import dataclass
from decimal import Decimal
import json

from diligence.orchestration.model_proposals import (
    PROPOSAL_SCHEMA,
    ProposalLimits,
    build_proposal_prompt,
    run_model_proposals,
)
from diligence.orchestration.tot import SearchContext, TreeOfThoughtSearch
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


class ScriptedProposer:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.schemas: list[dict] = []

    def complete(self, prompt, response_schema=None):
        self.prompts.append(prompt)
        self.schemas.append(response_schema)
        item = self.responses.pop(0)
        return item if isinstance(item, Execution) else Execution(json.dumps(item))


def proposal(**overrides):
    base = {"target_profile": "cost", "region": "us-east-1", "instance_type": "r6i.4xlarge",
            "purchase_option": "on_demand", "volume_type": "gp3", "performance_headroom": 1.0,
            "pattern": "single_az", "dr_region": None, "rationale": "more memory headroom"}
    base.update(overrides)
    return base


def _setup(**overrides):
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence(),
                            CostAssumptions(daily_change_fraction=D("0.01")))
    return context, TreeOfThoughtSearch(context).run()


def test_prompt_contains_catalogue_results_and_no_answer():
    context, result = _setup(budget_usd=D("5000"))
    prompt = build_proposal_prompt(context, result, [], 3)
    assert "CATALOGUE" in prompt and "m6i.4xlarge" in prompt and "c6i.8xlarge" in prompt
    assert "g6e.12xlarge" not in prompt  # not eligible for a non-GPU workload
    assert "SEARCH_RESULT" in prompt and "ALREADY_EVALUATED" in prompt
    assert "do not state prices" in prompt
    properties = PROPOSAL_SCHEMA["properties"]["proposals"]["items"]["properties"]
    assert not any(word in key for key in properties for word in ("cost", "price", "score", "usd"))


def test_valid_proposal_is_evaluated_by_tools_not_by_model():
    context, result = _setup(budget_usd=D("5000"))
    model = ScriptedProposer({"assessment": "try memory-optimized and a commitment",
                              "proposals": [proposal(purchase_option="reserved_3yr_no_upfront",
                                                     instance_type="c6i.8xlarge", volume_type="io2",
                                                     rationale="it costs $1 per month")]},
                             {"assessment": "done", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    assert outcome.summary["accepted"] == 1
    candidate = outcome.evaluated[0]
    assert candidate.candidate_id == "model-r1-1"
    assert candidate.compute.spec.instance_type == "c6i.8xlarge"
    # cost comes from the synthetic rate card: c6i.8xlarge 3-yr no-upfront 1.00 USD/h x 730
    compute = next(line for line in candidate.tco.lines if line.category == "compute")
    assert compute.monthly_usd == D("730.00")
    assert candidate.weighted_score == sum((v * w for v, w in zip(
        candidate.scores.values(), (D("0.30"), D("0.25"), D("0.20"), D("0.15"), D("0.10")))), D("0")).quantize(D("0.01"))
    assert "unverified rationale" in candidate.change_summary  # model text kept, never trusted
    assert outcome.comparison[0]["candidate_id"] == "model-r1-1"


def test_invalid_proposals_are_rejected_with_reasons_and_fed_back():
    context, result = _setup(budget_usd=D("5000"))
    model = ScriptedProposer(
        {"assessment": "a", "proposals": [
            proposal(instance_type="x9.huge"),
            proposal(region="ap-south-1"),
            proposal(pattern="cross_region_warm_standby", dr_region="us-east-1"),
        ]},
        {"assessment": "b", "proposals": [proposal(performance_headroom=5)]},
    )
    outcome = run_model_proposals(context, result, model)
    rejections = [p["rejection"] for r in outcome.rounds for p in r["proposals"]]
    assert "not an eligible catalogue entry" in rejections[0]
    assert "not an allowed, priced region" in rejections[1]
    # R6 (OI-09): with one allowed region, cross-region patterns are not offered at all.
    assert "pattern must be one of ['single_az', 'multi_az']" in rejections[2]
    assert "between 1.0 and 2.0" in rejections[3]
    assert outcome.summary["accepted"] == 0 and outcome.evaluated == []
    assert "FEEDBACK_FROM_PREVIOUS_ROUNDS" in model.prompts[1] and "x9.huge" in model.prompts[1]


def test_already_evaluated_configuration_is_rejected():
    context, result = _setup(budget_usd=D("5000"))
    first = result.candidates[0]
    duplicate = proposal(target_profile=first.objective_profile, instance_type=first.compute.spec.instance_type,
                         purchase_option=first.compute.purchase_option, volume_type=first.storage.volume_type,
                         pattern=first.resilience.pattern)
    if first.objective_profile == "performance":
        duplicate["performance_headroom"] = 1.25
    model = ScriptedProposer({"assessment": "a", "proposals": [duplicate]}, {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    assert outcome.rounds[0]["proposals"][0]["rejection"].startswith("configuration already evaluated")


def test_dr_region_on_single_region_pattern_is_ignored_with_note():
    context, result = _setup(budget_usd=D("5000"), allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=(),
                             hard_constraints=("RPO <= 1 hour",))
    model = ScriptedProposer({"assessment": "a", "proposals": [proposal(dr_region="eu-west-1",
                                                                        instance_type="r6i.4xlarge",
                                                                        purchase_option="reserved_1yr_no_upfront")]},
                             {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    entry = outcome.rounds[0]["proposals"][0]
    assert entry["accepted"] and entry["notes"] == ["dr_region 'eu-west-1' ignored for pattern single_az"]
    assert outcome.evaluated[0].resilience.dr_region is None


def test_cross_region_proposal_is_priced_with_dr_rates():
    context, result = _setup(budget_usd=D("9000"), allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=(),
                             hard_constraints=("RPO <= 1 hour",))
    model = ScriptedProposer({"assessment": "a", "proposals": [
        proposal(target_profile="balanced-resilience", instance_type="r6i.4xlarge",
                 pattern="cross_region_warm_standby", dr_region="eu-west-1")]},
        {"assessment": "b", "proposals": []})
    outcome = run_model_proposals(context, result, model)
    candidate = outcome.evaluated[0]
    assert candidate.resilience.dr_region == "eu-west-1"
    assert any("eu-west-1" in line.description for line in candidate.tco.lines if line.category == "dr")


def test_model_blocked_and_parse_errors_are_recorded():
    context, result = _setup(budget_usd=D("5000"))
    blocked = run_model_proposals(context, result, ScriptedProposer(Execution("", status="blocked:model_not_found")))
    assert blocked.status == "model_blocked" and blocked.evaluated == []
    garbled = run_model_proposals(context, result, ScriptedProposer(Execution("not json"),
                                                                    {"assessment": "b", "proposals": []}))
    assert "parse_error" in garbled.rounds[0]
    assert len(garbled.rounds) == 2


def test_evaluation_budget_is_enforced():
    context, result = _setup(budget_usd=D("5000"))
    many = {"assessment": "a", "proposals": [
        proposal(instance_type="r6i.4xlarge", purchase_option="on_demand", volume_type="io2"),
        proposal(instance_type="r6i.4xlarge", purchase_option="reserved_1yr_no_upfront", volume_type="io2"),
        proposal(instance_type="c6i.8xlarge", purchase_option="reserved_1yr_all_upfront")]}
    outcome = run_model_proposals(context, result, ScriptedProposer(many), ProposalLimits(max_evaluations=2))
    assert outcome.status == "budget_exhausted"
    assert len(outcome.evaluated) == 2
    assert outcome.rounds[0]["proposals"][2]["rejection"] == "evaluation budget exhausted"
