import json

from diligence.evaluation.release import evaluate_release


def test_m8_release_is_blocked_when_required_metrics_are_unmeasured():
    with open("evals/m8_actual_results.json", "r", encoding="utf-8") as file:
        report = json.load(file)

    gate = evaluate_release(report)

    assert gate.status == "blocked_unmeasured_required_gates"
    assert "claim_groundedness_not_measured" in gate.failures
