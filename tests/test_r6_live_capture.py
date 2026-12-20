"""R6 live-run evaluation capture: incremental checkpoints, resume without replacing failures,
per-call model logs and the judge's context guard. Capture only: the modes' behaviour is unchanged."""

from __future__ import annotations

import json

from diligence.cli import _FixedOllamaJudge
from diligence.evaluation.runner import CallRecorder, predict, read_jsonl
from diligence.infrastructure.model_adapters import ModelExecution

CASES = "data/evals/r6_holdout_cases.json"
TWO = ("r6-h01", "r6-h02")


class TimeoutThenText:
    """r6-h01: the transport gave up after 3 attempts. r6-h02: a non-JSON answer."""

    def __init__(self):
        self.prompts = 0

    def complete(self, prompt, response_schema=None):
        self.prompts += 1
        if self.prompts == 1:
            return ModelExecution(mode="live", provider="ollama", model="m", response="", status="blocked:TimeoutError",
                                  latency_ms=30, attempts=3)
        return ModelExecution(mode="live", provider="ollama", model="m", response="not json", status="success",
                              latency_ms=20, prompt_tokens=100, completion_tokens=7, attempts=1)


class MustNotBeCalled:
    def complete(self, prompt, response_schema=None):
        raise AssertionError("a checkpointed case was run again")


def test_each_prediction_and_model_call_is_saved_as_it_finishes(tmp_path):
    predicted = predict(("prompt_only",), CASES, model=TimeoutThenText(), case_ids=TWO, checkpoint_dir=tmp_path,
                        progress=lambda _: None)
    saved = read_jsonl(tmp_path / "partial-prompt_only.jsonl")
    assert [p["case_id"] for p in saved] == list(TWO)
    assert saved[0]["status"] == "error" and "TimeoutError" in saved[0]["error"]
    calls = read_jsonl(tmp_path / "model-calls.jsonl")
    assert [(c["case_id"], c["attempts"], c["status"]) for c in calls] == [
        ("r6-h01", 3, "blocked:TimeoutError"), ("r6-h02", 1, "success")]
    first = predicted["predictions"]["prompt_only"][0]["model_call_log"]
    assert first["retried_calls"] == 1 and first["transport_attempts"] == 3 and first["failed_calls"] == 1


def test_resume_keeps_recorded_failures_and_never_reruns_them(tmp_path):
    predict(("prompt_only",), CASES, model=TimeoutThenText(), case_ids=TWO[:1], checkpoint_dir=tmp_path,
            progress=lambda _: None)
    resumed = predict(("prompt_only",), CASES, model=TimeoutThenText(), case_ids=TWO, checkpoint_dir=tmp_path,
                      resume=True, progress=lambda _: None)
    first, second = resumed["predictions"]["prompt_only"]
    assert first["status"] == "error"  # the recorded failure is kept, not replaced by a retry
    assert resumed["metadata"]["resumed_from_checkpoint"] == {"prompt_only": ["r6-h01"]}
    assert [p["case_id"] for p in read_jsonl(tmp_path / "partial-prompt_only.jsonl")] == list(TWO)
    again = predict(("prompt_only",), CASES, model=MustNotBeCalled(), case_ids=TWO, checkpoint_dir=tmp_path,
                    resume=True, progress=lambda _: None)
    assert [p["status"] for p in again["predictions"]["prompt_only"]] == [first["status"], second["status"]]


def test_a_line_cut_by_an_interruption_is_ignored(tmp_path):
    path = tmp_path / "partial.jsonl"
    path.write_text(json.dumps({"case_id": "a"}) + "\n" + '{"case_id": "b", "sta', encoding="utf-8")
    assert read_jsonl(path) == [{"case_id": "a"}]


def test_call_recorder_passes_calls_through_unchanged(tmp_path):
    inner = TimeoutThenText()
    recorder = CallRecorder(inner, tmp_path / "calls.jsonl")
    recorder.start("prompt_only", "x")
    first = recorder.complete("p")
    assert first.status == "blocked:TimeoutError" and first.attempts == 3
    assert recorder.prompts == 1  # attribute access reaches the wrapped adapter


def test_judge_refuses_a_prompt_too_long_for_its_context_instead_of_cutting_it():
    judge = _FixedOllamaJudge("gemma3:12b", "http://127.0.0.1:9", context_window=100)
    execution = judge.complete("x" * 201)
    assert execution.status == "blocked:prompt_exceeds_judge_context" and execution.response == ""


# ------------------------------------------------------------------ label review and judge agreement
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from openpyxl import load_workbook  # noqa: E402

from diligence.evaluation.cases import load_cases  # noqa: E402
from diligence.evaluation.groundedness import claim_id  # noqa: E402
from diligence.evaluation.manual_artifacts import (build_judge_agreement, build_label_review,  # noqa: E402
                                                   judge_agreement_sample, validate_label_review)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from r6_judge_agreement import agreement  # noqa: E402

PERSON = {"reviewer_name": "A. Reviewer", "reviewer_role": "Cloud architect", "date_completed": "2026-12-20",
          "independent_of_system_author (yes/no)": "yes", "used_ai_assistance (yes/no)": "no"}


def _fill(path, column, values, extra=None):
    book = load_workbook(path)
    sheet = book["Review"]
    header = [cell.value for cell in sheet[1]]
    for r, value in enumerate(values, start=2):
        sheet.cell(row=r, column=header.index(column) + 1, value=value)
        for name, other in (extra or {}).items():
            sheet.cell(row=r, column=header.index(name) + 1, value=other)
    reviewer = book["Reviewer"]
    for row in reviewer.iter_rows():
        if row[0].value in PERSON:
            row[1].value = PERSON[row[0].value]
    book.save(path)


def test_label_review_shows_inputs_and_labels_and_validates_completion(tmp_path):
    metadata, cases = load_cases(CASES)
    labels = json.loads(Path("data/evals/r6_holdout_labels.json").read_text(encoding="utf-8"))
    path = tmp_path / "label-review.xlsx"
    assert build_label_review(path, cases, labels, metadata["dataset_version"]) == 25
    assert validate_label_review(path).status == "incomplete"
    _fill(path, "reviewer_decision", ["agree"] * 25)
    assert validate_label_review(path).status == "complete"
    book = load_workbook(path)
    header = [cell.value for cell in book["Review"][1]]
    book["Review"].cell(row=2, column=header.index("expected_status") + 1, value="escalated")
    book.save(path)
    assert validate_label_review(path).status == "invalid"  # an edited label is detected


def _prediction(case, mode, claims):
    return {"case_id": case, "mode": mode, "answer_text": "\n".join(claims),
            "context": {"workload": json.dumps({"iops": "6000"}), "evidence:e1": "gp3 delivers 3,000 IOPS."}}


def test_judge_agreement_sample_is_preregistered_deterministic_and_covers_every_mode():
    predictions = ([_prediction(f"c{i}", "full_multi_agent", [f"Claim {i}-{k} needs 6000 IOPS." for k in range(10)])
                    for i in range(20)] +
                   [_prediction(f"c{i}", "prompt_only", [f"Prompt claim {i}-{k} is 3000 IOPS." for k in range(2)])
                    for i in range(10)])
    first = judge_agreement_sample(predictions, size=40, min_per_mode=10)
    again = judge_agreement_sample(predictions, size=40, min_per_mode=10)
    assert [r["claim_id"] for r in first] == [r["claim_id"] for r in again]
    modes = [r["assessment_id"].split("|")[1] for r in first]
    assert len(first) == 40 and modes.count("prompt_only") >= 10
    assert all("CONTEXT [workload]" in r["full_context"] for r in first)  # the judge's exact context


def test_agreement_is_unverified_without_human_verdicts_and_measured_with_them(tmp_path):
    claims = [f"Volume {k} delivers 3000 IOPS." for k in range(6)]
    prediction = _prediction("c1", "full_multi_agent", claims)
    path = tmp_path / "judge-agreement.xlsx"
    assert build_judge_agreement(path, [prediction], "test", size=6) == 6
    scored = tmp_path / "scored"
    scored.mkdir()
    judged = [{"claim_id": claim_id("c1", "full_multi_agent", c), "claim": c, "supported": k != 5, "reason": "r"}
              for k, c in enumerate(claims)]
    (scored / "predictions-full_multi_agent.json").write_text(json.dumps({"mode": "full_multi_agent", "predictions": [
        {**prediction, "groundedness": {"judge": {"verdicts": judged}}}]}), encoding="utf-8")
    assert agreement(path, scored)["status"] == "UNVERIFIED"
    book = load_workbook(path)
    header = [cell.value for cell in book["Review"][1]]
    ids = [book["Review"].cell(row=r, column=header.index("claim_id") + 1).value for r in range(2, 8)]
    human = ["not_supported" if i in (judged[4]["claim_id"], judged[5]["claim_id"]) else "supported" for i in ids]
    _fill(path, "human_verdict", human, {"human_rationale": "checked"})
    result = agreement(path, scored)
    assert result["sample_size"] == 6 and result["raw_agreement"] == round(5 / 6, 4)
    assert len(result["disagreements"]) == 1 and result["disagreements"][0]["judge"] == "supported"
    assert result["class_distribution"] == {"human_supported": 4, "human_not_supported": 2,
                                            "judge_supported": 5, "judge_not_supported": 1}
    assert result["cohen_kappa"] is not None


def test_a_second_run_into_the_same_folder_without_resume_is_refused(tmp_path):
    import pytest

    predict(("prompt_only",), CASES, model=TimeoutThenText(), case_ids=TWO[:1], checkpoint_dir=tmp_path,
            progress=lambda _: None)
    with pytest.raises(FileExistsError):
        predict(("prompt_only",), CASES, model=TimeoutThenText(), case_ids=TWO[:1], checkpoint_dir=tmp_path,
                progress=lambda _: None)
