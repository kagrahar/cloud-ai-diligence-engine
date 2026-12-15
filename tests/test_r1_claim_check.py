"""Claim check for unverified constraint compliance and approval language.

Regression cases are the actual final responses produced by qwen3.5:9b in the committed live
traces (docs/remediation/r1-live-qwen3.5-9b-run1/), which all asserted unverified compliance.
"""

import json
from pathlib import Path

import pytest

from diligence.application.model_react import unsupported_claims, unverified_assertions


TRACE_DIR = Path("docs/remediation/r1-live-qwen3.5-9b-run1")
RUN2_DIR = Path("docs/remediation/r1-live-qwen3.5-9b-run2")


def _observed_final_responses():
    responses = []
    for path in sorted(TRACE_DIR.glob("r1-live-*.json")):
        result = json.loads(path.read_text(encoding="utf-8"))["terminal_event"]["result"]
        if result.get("final_response"):
            responses.append(pytest.param(result["final_response"], id=path.stem))
    return responses


@pytest.mark.parametrize("final_response", _observed_final_responses())
def test_observed_qwen35_compliance_claims_are_rejected(final_response):
    assert unverified_assertions(final_response, ignore_terms=("approved_evidence_snapshot",))


def test_observed_traces_are_present():
    assert len(_observed_final_responses()) == 4


@pytest.mark.parametrize("text", [
    "The SYNTHETIC workload is approved for deployment in eu-west-1.",
    "This design is approved.",
    "The configuration is ready for production.",
    "Performance is guaranteed by AWS.",
])
def test_approval_language_is_rejected(text):
    assert any("approval" in problem for problem in unverified_assertions(text))


@pytest.mark.parametrize("text", [
    "This configuration satisfies the hard constraints for US data residency, RTO <= 4 hours, and RPO <= 1 hour.",
    "It meets the workload's performance requirements while adhering to US data sovereignty.",
    "The volume fits within the budget.",
    "Latency of 20 ms is met.",
    "The design is compliant with EU regulations.",
])
def test_unverified_constraint_satisfaction_is_rejected(text):
    assert any("constraints no tool verified" in problem for problem in unverified_assertions(text))


@pytest.mark.parametrize("text", [
    "Provision 3000 additional IOPS and 125 MiB/s above the gp3 baseline.",
    "This meets the workload's performance requirements of 6,000 IOPS and 250 MiB/s.",
    "The requirement of 2500 IOPS is within the included baseline of 3000 IOPS.",
    "US data residency, RTO and RPO are not verified by this assessment and require human review.",
    "Budget fit cannot be confirmed because no pricing tool ran.",
    "Final approval requires human review.",
    "The approved_evidence_snapshot input is still missing.",
    "The approved evidence snapshot is an open issue.",
    "gp3 meets 10000 IOPS; region conflict owner is open.",
])
def test_verified_or_hedged_statements_pass(text):
    assert unverified_assertions(text, ignore_terms=("approved_evidence_snapshot",)) == []


def _run2_proposed_finals():
    """Every final_response qwen3.5:9b proposed in run 2 (accepted or rejected at the time)."""
    proposals = []
    for path in sorted(RUN2_DIR.glob("r1-live-*.json")):
        for event in json.loads(path.read_text(encoding="utf-8"))["trace"]:
            arguments = event["result"].get("tool_arguments") or {}
            if event["action"] == "model_decision" and event["result"].get("action") == "finish":
                proposals.append((path.stem, arguments.get("final_response", "")))
    return proposals


def test_run2_unverified_gpu_claim_is_still_rejected():
    rejected = [text for stem, text in _run2_proposed_finals()
                if "satisfies the hard constraints for GPU VRAM" in text]
    assert len(rejected) == 1
    assert unverified_assertions(rejected[0])


def test_run2_hedged_and_performance_only_responses_pass():
    """Includes the unseen-workload sentence that a 'price' term falsely rejected in run 2."""
    acceptable = [(stem, text) for stem, text in _run2_proposed_finals()
                  if "satisfies the hard constraints for GPU VRAM" not in text]
    assert len(acceptable) == 6
    for stem, text in acceptable:
        assert unverified_assertions(text, ignore_terms=("approved_evidence_snapshot",)) == [], (stem, text)


def test_feedback_names_the_triggering_terms():
    problems = unverified_assertions("The design satisfies the RPO and budget.")
    assert "Unverified terms: budget, RPO" in problems[0]


RUN3_DIR = Path("docs/remediation/r1-live-qwen3.5-9b-run3")
CORPUS = {item["chunk_id"]: item["excerpt"] for item in json.loads(
    Path("data/evidence/checkpoint31/aws-gp3-evidence.json").read_text(encoding="utf-8"))}


def _run3_cases():
    """(scenario, attempt, final_response, supported_text, missing_inputs) for every proposed finish."""
    cases = []
    for path in sorted(RUN3_DIR.glob("r1-live-*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        accepted, sizing, attempt = [], {}, 0
        for event in payload["trace"]:
            if event["action"] == "retrieve_evidence":
                accepted += event["result"]["accepted_chunk_ids"]
            elif event["action"] == "calculate_sizing":
                sizing = event["result"]
            elif event["action"] == "model_decision" and event["result"].get("action") == "finish":
                attempt += 1
                supported = " ".join([json.dumps(payload["workload"]), json.dumps(sizing),
                                      *(CORPUS[chunk_id] for chunk_id in dict.fromkeys(accepted))])
                cases.append((path.stem.replace("r1-live-", ""), attempt,
                              event["result"]["tool_arguments"]["final_response"], supported,
                              tuple(payload["workload"].get("missing_inputs", []))))
    return cases


# Expected after the run-3 fixes: only genuine defects are rejected.
RUN3_EXPECTED_REJECTIONS = {
    ("storage", 1): "monetary amount",       # "$1500 budget" (currency is blocked conservatively)
    ("modified", 1): "monetary amount",      # "$1500 budget"
    ("gpu", 3): "numbers not found",         # invented "20,480 GiB" capacity (workload is 2048 GiB)
}


def test_run3_cases_present():
    assert len(_run3_cases()) == 10


@pytest.mark.parametrize("scenario,attempt,text,supported,missing", _run3_cases(),
                         ids=lambda value: str(value)[:20] if isinstance(value, (str, int)) else None)
def test_run3_proposed_finals(scenario, attempt, text, supported, missing):
    problems = unsupported_claims(text, supported, ignore_terms=missing)
    expected = RUN3_EXPECTED_REJECTIONS.get((scenario, attempt))
    if expected:
        assert any(expected in problem for problem in problems), problems
    else:
        assert problems == [], (scenario, attempt, problems)


@pytest.mark.parametrize("text", [
    "Deployment cannot be approved until residency is confirmed.",
    "This recommendation is conditional on human review for latency constraint validation and data sovereignty compliance.",
])
def test_run3_hedges_pass(text):
    assert unverified_assertions(text) == []


def test_hedge_word_elsewhere_no_longer_suppresses_constraint_check():
    """R6 (OI-06): this was a pinned false negative; a hedge in another clause no longer exempts the claim."""
    problems = unverified_assertions("The design is compliant with EU residency rules and is approved, pending budget.")
    assert any("approval" in problem for problem in problems)
    assert any("constraints no tool verified" in problem for problem in problems)


@pytest.mark.parametrize("text", [
    "The design satisfies the RPO, pending human review.",
    "Subject to verification, the volume meets EU data residency.",
    "Latency is within target although availability is unverified.",
])
def test_hedge_in_another_clause_does_not_rescue_a_claim(text):
    assert any("constraints no tool verified" in problem for problem in unverified_assertions(text))


def test_validated_assertion_without_hedge_is_caught():
    problems = unverified_assertions("This configuration is validated and satisfies EU data residency.")
    assert any("constraints no tool verified" in problem for problem in problems)
