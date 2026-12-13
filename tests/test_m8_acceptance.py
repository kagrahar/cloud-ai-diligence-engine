import json
from pathlib import Path


CASES_PATH = Path("data/evals/m8_labeled_cases.json")


def test_m8_dataset_has_at_least_15_cases_and_required_splits():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    assert len(cases) >= 15
    assert {case["split"] for case in cases} == {"tuning", "holdout"}


def test_m8_case_ids_are_unique():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    ids = [case["case_id"] for case in cases]
    assert len(ids) == len(set(ids))


def test_m8_dataset_covers_required_negative_scenarios():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    scenarios = {case["scenario"] for case in cases}
    required = {
        "hidden_egress", "gpu_memory_insufficiency", "bandwidth_bottleneck",
        "stale_rate", "sku_mismatch", "different_benchmark_conditions",
        "intentional_conflict", "missing_evidence", "invalid_units",
        "budget_breach", "sovereignty_dr_violation", "prompt_injection",
        "tool_outage", "review_bypass",
    }
    assert required <= scenarios
