import json

from diligence.evaluation.runner import EvaluationRunner


def test_m8_runner_reports_all_three_modes():
    report = EvaluationRunner("data/evals/m8_labeled_cases.json").run()

    assert report["tuning_cases"] == 5
    assert report["holdout_cases"] == 13
    assert {item["mode"] for item in report["modes"]} == {
        "prompt_only", "single_agent_react_rag", "full_multi_agent_tot",
    }


def test_m8_runner_does_not_claim_unmeasured_targets():
    report = EvaluationRunner("data/evals/m8_labeled_cases.json").run()

    assert report["unmeasured_targets"]["claim_groundedness_95"] == "not_measured_live_model_or_ragas"
    assert report["unmeasured_targets"]["production_readiness"] == "not_claimed"
