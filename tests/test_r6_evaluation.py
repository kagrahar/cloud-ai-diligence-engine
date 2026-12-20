"""R6 Tasks 3, 6 and 7: groundedness method, human-review worksheets and their validation.

Development data only: Dec-14 live outputs (historical evidence, read-only) and R5 cases. The fresh
R6 holdout is not read here except for the architecture worksheet's input-only content check.
"""

from datetime import date
import json
from pathlib import Path

from openpyxl import load_workbook

from diligence.evaluation.cases import load_cases
from diligence.evaluation.groundedness import (
    cohen_kappa,
    evaluate_prediction,
    extract_claims_detailed,
    human_agreement,
    judge_claims,
    judge_context,
    relation_check,
    stratified_sample,
    wilson_interval,
)
from diligence.evaluation.manual_artifacts import (
    build_architecture_review,
    build_citation_audit,
    validate_architecture_review,
    validate_citation_audit,
)
from diligence.infrastructure.model_adapters import ModelExecution

ROOT = Path(__file__).resolve().parents[1]
DEC14 = ROOT / "evals/final/colab-qwen3.5-9b-20261214-2028/holdout-all-modes"
CORPUS = {item["chunk_id"]: item for item in json.loads(
    (ROOT / "data/evidence/checkpoint31/aws-gp3-evidence.json").read_text(encoding="utf-8"))}


def _dec14(mode="full_multi_agent"):
    return json.loads((DEC14 / f"predictions-{mode}.json").read_text(encoding="utf-8"))["predictions"]


# ------------------------------------------------------------------ Task 3 extraction
def test_dec14_non_claims_are_excluded_by_reason():
    excluded = {}
    claims = 0
    for prediction in _dec14():
        found, counts = extract_claims_detailed(prediction["answer_text"])
        claims += len(found)
        for key, value in counts.items():
            excluded[key] = excluded.get(key, 0) + value
        texts = [c["text"] for c in found]
        assert not any(t.startswith("Due diligence memo") or "DRAFT - machine-generated" in t for t in texts)
        assert not any("Tier 1, retrieved" in t for t in texts)
    # 17 memos: one title, one banner, one table header per memo
    assert excluded["document_title"] == 17 and excluded["draft_banner"] == 17 and excluded["table_header"] == 17
    assert excluded["citation_metadata"] > 0 and claims > 0


def test_table_rows_and_narrative_stay_claims():
    text = ("# Title\n\n**DRAFT - machine-generated, not approved (case x v1)**\n\n## Architecture candidates\n\n"
            "| Candidate | Profile | Status |\n|---|---|---|\n| cost-1 | cost | conditional |\n\n"
            "- [aws-gp3-iops-1] gp3 volumes deliver 3,000 IOPS. (https://docs.aws.amazon.com/x.html, Tier 1, retrieved 2026-12-12)\n"
            "The design provisions 6000 IOPS.\n---\n")
    claims, excluded = extract_claims_detailed(text)
    assert [c["text"] for c in claims] == ["| cost-1 | cost | conditional |", "The design provisions 6000 IOPS."]
    assert claims[0]["kind"] == "table_row" and claims[1]["kind"] == "numeric"
    assert excluded == {"document_title": 1, "draft_banner": 1, "section_heading": 1, "table_header": 1,
                        "formatting_separator": 2, "citation_metadata": 1}


# ------------------------------------------------------------------ Task 3 relation check
CONTEXT = {
    "workload": json.dumps({"iops": {"value": "6000", "unit": "IOPS"}, "throughput_mib_s": {"value": "250", "unit": "MiB/s"}}),
    "evidence:aws-gp3-throughput-1": "gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s.",
    "candidate:cost-1": json.dumps({"monthly_run_rate_known_usd": "1486.29"}),
    "candidate:perf-1": json.dumps({"monthly_run_rate_known_usd": "1519.26"}),
}


def test_number_with_the_wrong_unit_is_not_supported():
    assert relation_check("The gp3 baseline is 125 MiB/s.", CONTEXT)["supported"]
    wrong = relation_check("The gp3 baseline is 125 IOPS.", CONTEXT)
    assert not wrong["supported"] and wrong["unbound"] == ["125 IOPS"]


def test_number_attached_to_the_wrong_candidate_is_not_supported():
    assert relation_check("cost-1 costs $1486.29 per month.", CONTEXT)["supported"]
    swapped = relation_check("perf-1 costs $1486.29 per month.", CONTEXT)
    assert not swapped["supported"]


def test_judge_context_includes_full_workload_evidence_and_referenced_entries():
    entries, omitted = judge_context("cost-1 costs $1486.29 per month.", CONTEXT, budget_chars=10)
    keys = [key for key, _ in entries]
    assert keys[:2] == ["workload", "evidence:aws-gp3-throughput-1"]
    assert "candidate:cost-1" not in keys or keys.index("candidate:cost-1") >= 2
    assert set(keys) | set(omitted) == set(CONTEXT)


def test_judge_context_never_cuts_material_entries_and_records_what_it_clips():
    """Lead-architect decision (R6 live): material context is never silently truncated."""
    big = {**CONTEXT, "candidate:cost-1": json.dumps({"filler": "x" * 9000, "monthly_run_rate_known_usd": "1486.29"}),
           "plan": "p" * 9000}
    entries, omitted = judge_context("cost-1 costs $1486.29 per month.", big, budget_chars=100, entry_chars=50)
    texts = dict(entries)
    assert texts["candidate:cost-1"] == big["candidate:cost-1"]  # referenced: complete, however long
    assert texts["workload"] == big["workload"]
    assert "plan" in omitted  # unreferenced and over budget: omitted, and the omission is returned

    class Judge:
        def complete(self, prompt, response_schema=None):
            return type("E", (), {"status": "success", "response": '{"verdict": "supported", "reason": "ok"}',
                                  "attempts": 1, "latency_ms": 5, "prompt_tokens": 900, "completion_tokens": 9})()

    clipped = {**CONTEXT, "plan": "cost-1 " + "p" * 9000}
    record = judge_claims(["cost-1 costs $1486.29 per month."], clipped, Judge())[0]
    assert record["truncated_context"] == ["plan"]  # an unreferenced entry clipped to entry_chars is recorded
    assert record["judge_call"]["prompt_tokens"] == 900 and record["prompt_chars"] > 0


# ------------------------------------------------------------------ Task 3 sampling and statistics
def test_stratified_sample_is_deterministic_and_proportional():
    claims = [{"text": f"t{i}", "kind": "table_row" if i < 20 else "numeric" if i < 50 else "qualitative"}
              for i in range(100)]
    first, skipped = stratified_sample(claims, 10, "seed")
    again, _ = stratified_sample(claims, 10, "seed")
    assert [c["text"] for c in first] == [c["text"] for c in again]
    assert len(first) == 10 and len(skipped) == 90
    assert {c["kind"] for c in first} == {"table_row", "numeric", "qualitative"}
    assert stratified_sample(claims, None, "seed") == (claims, [])


def test_statistics():
    assert wilson_interval(0, 0) is None
    low, high = wilson_interval(49, 50)
    assert low < 0.98 < high
    assert cohen_kappa([(True, True), (False, False)]) == 1.0
    assert human_agreement([{"claim_id": "a", "supported": True}], {})["status"].startswith("pending")


class _Judge:
    def __init__(self):
        self.prompts = []

    def complete(self, prompt, response_schema=None):
        self.prompts.append(prompt)
        return ModelExecution(mode="offline", provider="test", model="judge", response='{"verdict": "supported", "reason": "x"}',
                              status="success", latency_ms=1)


def test_every_material_claim_is_judged_and_coverage_reported():
    prediction = _dec14()[0]
    judge = _Judge()
    result = evaluate_prediction(prediction, CORPUS, judge, judge_name="ollama:test-judge")
    assert result["judge"]["material_claims"] == result["material_claims"]
    assert result["judge"]["judged"] == result["material_claims"] and result["judge"]["skipped_beyond_limit"] == 0
    assert result["judge"]["judge_model"] == "ollama:test-judge"
    assert all(len(v["claim_id"]) == 16 for v in result["judge"]["verdicts"])
    assert "same resource, property, unit and candidate" in judge.prompts[0]
    assert "CONTEXT [workload]" in judge.prompts[0]


# ------------------------------------------------------------------ Task 6/7 worksheets
def _fill(path, verdicts, reviewer=("A. Reviewer", "Cloud architect", date(2026, 12, 20), "yes", "no"), column="human_verdict"):
    book = load_workbook(path)
    sheet = book["Review"]
    header = [c.value for c in sheet[1]]
    col = header.index(column) + 1
    rationale = header.index("human_rationale" if column == "human_verdict" else "reviewer_rationale") + 1
    for row, value in zip(range(2, sheet.max_row + 1), verdicts):
        sheet.cell(row=row, column=col, value=value)
        sheet.cell(row=row, column=rationale, value="checked")
    for row, value in enumerate(reviewer, start=1):
        book["Reviewer"].cell(row=row, column=2, value=value)
    book.save(path)


def test_citation_audit_round_trip_and_tamper_detection(tmp_path):
    path = tmp_path / "audit.xlsx"
    rows = build_citation_audit(path, _dec14(), CORPUS, "dec14")
    assert rows > 0
    sheet = load_workbook(path)["Review"]
    header = [c.value for c in sheet[1]]
    assert {"claim_text", "source_passage", "evidence_id", "assessment_id"} <= set(header)
    assert all(sheet.cell(row=r, column=header.index("human_verdict") + 1).value is None for r in range(2, sheet.max_row + 1))
    assert validate_citation_audit(path).status == "incomplete"

    _fill(path, ["supported"] * rows)
    summary = validate_citation_audit(path)
    assert summary.status == "complete", summary.problems
    assert summary.metrics["entailment_rate"] == 1.0

    book = load_workbook(path)
    book["Review"].cell(row=2, column=header.index("claim_text") + 1, value="edited claim")
    book.save(path)
    assert validate_citation_audit(path).status == "invalid"


def test_citation_audit_rejects_a_model_as_reviewer(tmp_path):
    path = tmp_path / "audit.xlsx"
    rows = build_citation_audit(path, _dec14()[:2], CORPUS, "dec14")
    _fill(path, ["supported"] * rows, reviewer=("Claude assistant", "reviewer", date(2026, 12, 20), "yes", "no"))
    summary = validate_citation_audit(path)
    assert summary.status == "invalid" and any("names a system or model" in p for p in summary.problems)


def test_architecture_worksheet_holds_inputs_only(tmp_path):
    _, cases = load_cases(ROOT / "data/evals/r6_holdout_cases.json", ROOT)
    path = tmp_path / "review.xlsx"
    assert build_architecture_review(path, cases, "r6-holdout-cases-v1") == len(cases) >= 20
    text = json.dumps([[c.value for c in row] for sheet in load_workbook(path) for row in sheet.iter_rows()], default=str)
    for forbidden in ("expected_", "ready_with_open_issues", "escalated", "blocked", "oversights\": [", "conflict-"):
        assert forbidden not in text, forbidden
    labels_text = (ROOT / "data/evals/r6_holdout_labels.json").read_text(encoding="utf-8")
    assert "rationale" in labels_text  # labels exist separately and are not copied into the worksheet
    _fill(path, ["none"] * len(cases), column="reviewer_oversights")
    assert validate_architecture_review(path).status == "complete"
