"""Claim check for unverified constraint compliance and approval language.

Regression cases are the actual final responses produced by qwen3.5:9b in the committed live
traces (docs/remediation/r1-live-qwen3.5-9b-run1/), which all asserted unverified compliance.
"""

import json
from pathlib import Path

import pytest

from diligence.application.model_react import unverified_assertions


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
