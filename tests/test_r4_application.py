"""R4 - the Streamlit workflow operates on the same assessment state as the agents.

The UI tests drive the real app (streamlit.testing AppTest) and the real five-agent graph with real
retrieval, a real MCP server (in-memory transport) and the verified price snapshot. Assertions
compare what the page shows with the AssessmentRun stored in SQLite, and the stored run with
independent arithmetic over its own line items - not with recorded traces or expected labels.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys

import pytest
from streamlit.testing.v1 import AppTest

from diligence.infrastructure.run_store import RunStore
from diligence.reporting.assessment_report import render_assessment_markdown, export_assessment_docx, status_label
from diligence.reporting.release_gate import check_memo_release
from diligence.safety.guardrails import ApprovalError
from diligence.ui import assessment_service as svc

APP = str(Path(__file__).resolve().parents[1] / "src" / "diligence" / "ui" / "app.py")
STORAGE = "file:data/workloads/synthetic-storage-migration.json"
AS_OF = date(2026, 12, 14)


def _app(db: Path, monkeypatch) -> AppTest:
    monkeypatch.setenv("DILIGENCE_UI_DB", str(db))
    monkeypatch.setenv("DILIGENCE_UI_TRANSPORT", "memory")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.date_input(key="as_of").set_value(AS_OF)
    return at.run()


def _click(at: AppTest, label: str) -> AppTest:
    return at.button[[b.label for b in at.button].index(label)].click().run()


def _frame(at: AppTest, column: str):
    """The first dataframe on the page that has the given column."""
    return next(df.value for df in at.dataframe if column in df.value.columns)


def _run_rate_from_lines(record) -> Decimal:
    """Independent run-rate from the record's own line items, per the documented R2 definition:
    recurring monthly charges plus upfront commitment fees spread over their commitment months."""
    total = Decimal("0")
    for line in record.tco.lines:
        if line.status != "calculated" or not line.in_run_rate:
            continue
        total += line.monthly_usd or Decimal("0")
        if line.one_time_usd is not None and line.commitment_months:
            total += line.one_time_usd / line.commitment_months
    return total


def _close(a: Decimal, b: Decimal, lines: int) -> bool:
    return abs(a - b) <= Decimal("0.01") * max(1, lines)


@pytest.fixture()
def options(tmp_path):
    return svc.AssessmentOptions(db_path=str(tmp_path / "r4.sqlite3"), transport="memory", as_of=AS_OF)


# ---------------------------------------------------------------------------------------- UI workflow
def test_ui_end_to_end_workflow_uses_the_stored_assessment_state(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    at = _app(db, monkeypatch)
    assert not at.exception
    assert not at.metric, "no results may be shown before an assessment exists"
    assert any("Start an assessment" in info.value for info in at.info)

    # 1-4: choose a synthetic workload, add a vendor proposal and constraints, start the assessment
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_area(key=f"proposal:{STORAGE}").set_value(
        "Our storage tier delivers 16,000 IOPS baseline on gp3 at no extra charge.")
    at.text_input(key=f"budget:{STORAGE}").set_value("1600")
    at.text_input(key=f"caseid:{STORAGE}").set_value("ui-storage")
    at = _click(at, "Start new assessment")
    assert not at.exception and not at.error

    run = RunStore(db).latest("ui-storage")
    assert run.request.requirements.budget_usd == Decimal("1600")
    assert run.request.vendor_claims and "16,000" in run.request.vendor_claims[0].text

    # 5: the agents actually ran, and every tool call went through the gateway
    assert {e.agent for e in run.events} == {"supervisor", "evidence_researcher", "architecture_specialist",
                                             "financial_analyst", "independent_reviewer"}
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Case version"] == run.request.case_version
    assert metrics["Status"] == run.status
    assert metrics["Tool calls (denied)"] == f"{len(run.tool_calls)} ({sum(not c.allowed for c in run.tool_calls)})"
    shown_events = _frame(at, "Agent")
    assert len(shown_events) >= len(run.events)

    # 6: evidence and citations shown are the stored retrieval results
    shown_evidence = _frame(at, "Evidence ID")
    assert set(shown_evidence["Evidence ID"]) == {p.evidence_id for p in run.evidence.passages}
    accepted_shown = set(shown_evidence[shown_evidence["State"] == "accepted"]["Evidence ID"])
    assert accepted_shown == set(run.evidence.accepted_evidence_ids)
    assert set(run.memo.cited_evidence_ids) <= accepted_shown

    # 7: three candidates compared, figures identical to the Financial Analyst's records
    shown = _frame(at, "Run-rate USD/mo (known)")
    assert list(shown["Candidate"]) == [c.candidate_id for c in run.architecture.selected]
    assert len(shown) == 3 and set(shown["Profile"]) == {"cost", "performance", "balanced-resilience"}
    for _, row in shown.iterrows():
        record = run.financial_for(row["Candidate"])
        assert row["Run-rate USD/mo (known)"] == svc.money(record.monthly_run_rate_known_usd)
        assert _close(record.monthly_run_rate_known_usd, _run_rate_from_lines(record), len(record.tco.lines))

    # 8: candidate-specific calculations
    leading = run.memo.figures["leading_candidate"]
    at.selectbox(key="calc_cand").set_value(leading).run()
    lines = _frame(at, "Formula")
    assert len(lines) == len(run.financial_for(leading).tco.lines)
    assert "independent_line_recalculation" in run.reviews[-1].checks_run

    # 9: the vendor claim conflicts with authoritative evidence and is shown
    conflicts = _frame(at, "Conflict")
    iops = conflicts[conflicts["Parameter"].str.contains("baseline_iops")]
    assert not iops.empty and "16000" in iops.iloc[0]["Claimed"] and iops.iloc[0]["Evidence"] == "aws-gp3-iops-1"

    # 11: request human review; the requester cannot approve; another reviewer can
    assert run.status in ("awaiting_human", "escalated")
    at.text_input(key="requester").set_value("alice")
    at.text_input(key="request_note").set_value("budget raised to 1600")
    at = _click(at, "Request human review")
    assert RunStore(db).latest("ui-storage").review_request.requested_by == "alice"
    if run.status == "escalated":  # escalations can be rejected or sent back, never approved
        assert "approved" not in at.selectbox(key="decision").options
        return
    at.text_input(key="reviewer").set_value("alice")
    at.text_input(key="reason").set_value("self approval")
    at = _click(at, "Record decision")
    assert any("separation of duties" in e.value for e in at.error)
    assert RunStore(db).latest("ui-storage").status == "awaiting_human"
    at.text_input(key="reviewer").set_value("bob")
    at.text_input(key="reason").set_value("figures checked")
    at = _click(at, "Record decision")
    approved = RunStore(db).latest("ui-storage")
    assert approved.status == "human_approved"
    assert check_memo_release(approved).status == "released"
    # 12: the exported memo is the run's memo with the human-reviewed status
    markdown = render_assessment_markdown(approved)
    assert "STATUS: HUMAN-REVIEWED: APPROVED" in markdown and "bob" in markdown
    assert "Release gate: RELEASED" in markdown
    assert [b.label for b in at.get("download_button")] == ["Export Markdown", "Export DOCX"]
    # an approved version cannot be changed
    at.selectbox(key="choice").set_value("case:ui-storage").run()
    at = _click(at, "Rerun current case as a new version")
    assert any("approved case version cannot be changed" in e.value for e in at.error)


def test_ui_modified_requirements_rerun_as_new_version(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    at = _app(db, monkeypatch)
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_input(key=f"caseid:{STORAGE}").set_value("ui-change")
    at = _click(at, "Start new assessment")
    first = RunStore(db).latest("ui-change")

    # 10: adjust requirements on the current case and rerun
    key = "case:ui-change"
    at.selectbox(key="choice").set_value(key).run()
    at.text_input(key=f"iops:{key}").set_value("8000")
    at.text_input(key=f"mibs:{key}").set_value("400")
    at = _click(at, "Rerun current case as a new version")
    assert not at.exception and not at.error

    versions = RunStore(db).versions("ui-change")
    assert [v.request.case_version for v in versions] == ["v1", "v2"]
    old, new = versions
    assert old.status == "superseded" and first.request.case_version == "v1"
    assert new.request.requirements.iops.value == Decimal("8000")
    assert new.request.requirements.throughput_mib_s.value == Decimal("400")
    # the new version was actually re-assessed with the new requirement
    required_iops = {line.required for c in new.architecture.selected for line in c.capacity if "iops" in line.dimension}
    assert Decimal("8000") in required_iops
    viable = [c for c in new.architecture.selected if c.status != "infeasible"]
    assert (new.status == "escalated") == (not viable)
    diff = _frame(at, "Before")
    changed = dict(zip(diff["Requirement"], zip(diff["Before"], diff["After"])))
    assert changed["iops"] == ("6000 IOPS", "8000 IOPS")
    assert _frame(at, "Version")["Version"].tolist() == ["v1", "v2"]


def test_ui_structured_json_input_is_assessed_as_entered(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    at = _app(db, monkeypatch)
    at.radio(key="mode").set_value("Structured JSON").run()
    unseen = "file:data/workloads/synthetic-unseen-log-archive.json"
    at.selectbox(key="choice").set_value(unseen).run()
    text = Path("data/workloads/synthetic-unseen-log-archive.json").read_text(encoding="utf-8")
    custom = text.replace('"workload_id": "synthetic-unseen-log-archive"', '"workload_id": "custom-log-archive"')
    custom = custom.replace('"budget_usd": "400.00"', '"budget_usd": "2500"')
    assert custom != text
    at.text_area(key=f"json:{unseen}").set_value(custom)
    at.text_input(key=f"caseid:{unseen}").set_value("ui-json")
    at = _click(at, "Start new assessment")
    run = RunStore(db).latest("ui-json")
    assert run.request.requirements == svc.requirements_from_json(custom)
    assert run.architecture is not None and run.financial


def test_ui_rejects_invalid_requirements_without_starting(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    at = _app(db, monkeypatch)
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_input(key=f"iops:{STORAGE}").set_value("-5")
    at = _click(at, "Start new assessment")
    assert any("Not started" in e.value for e in at.error)
    assert RunStore(db).case_ids() == []


# ------------------------------------------------------------------------------------ report and gate
@pytest.fixture(scope="module")
def storage_run(tmp_path_factory):
    opts = svc.AssessmentOptions(db_path=str(tmp_path_factory.mktemp("r4") / "r4.sqlite3"), transport="memory",
                                 as_of=AS_OF)
    requirements = svc.load_choice(STORAGE)
    return svc.wait(svc.start_assessment(svc.build_request("gate", requirements, (), opts), opts)), opts


def test_release_gate_checks_the_run_not_just_its_status(storage_run):
    run, _ = storage_run
    assert run.status == "awaiting_human"
    assert check_memo_release(run).status == "draft"
    leading = run.memo.figures["leading_candidate"]
    tampered = run.memo.model_copy(update={"figures": {**run.memo.figures,
                                                       f"{leading}.monthly_run_rate_known_usd": "1.00"}})
    blocked = check_memo_release(run.model_copy(update={"memo": tampered}))
    assert blocked.status == "blocked" and any("run-rate 1.00" in r for r in blocked.reasons)
    uncited = run.memo.model_copy(update={"cited_evidence_ids": (*run.memo.cited_evidence_ids, "vendor-gp3-untrue-1")})
    assert check_memo_release(run.model_copy(update={"memo": uncited})).status == "blocked"


def test_export_labels_follow_the_run_status(storage_run):
    run, _ = storage_run
    draft = render_assessment_markdown(run)
    assert "STATUS: DRAFT" in draft and "APPROVED" not in draft.split("## Review and approval")[0]
    for record in run.financial:
        assert svc.money(record.monthly_run_rate_known_usd).replace(",", "") in draft
    escalated = run.model_copy(update={"status": "escalated", "escalation_reasons": ("no viable candidate",)})
    text = render_assessment_markdown(escalated)
    assert "STATUS: ESCALATED" in text and "## Escalations" in text and "Release gate: BLOCKED" in text
    incomplete = run.model_copy(update={"status": "incomplete", "memo": None})
    assert "STATUS: INCOMPLETE" in render_assessment_markdown(incomplete)
    assert status_label(incomplete)[0] == "INCOMPLETE"


def test_docx_export_contains_the_run_tables(storage_run, tmp_path):
    from docx import Document

    run, _ = storage_run
    path = export_assessment_docx(run, tmp_path / "memo.docx")
    document = Document(path)
    cells = {cell.text for table in document.tables for row in table.rows for cell in row.cells}
    assert {c.candidate_id for c in run.architecture.selected} <= cells
    assert any("STATUS: DRAFT" in p.text for p in document.paragraphs)


def test_review_request_rules(storage_run):
    run, opts = storage_run
    with pytest.raises(ApprovalError):
        svc.request_review("gate", "  ", "", opts.db_path)
    svc.request_review("gate", "carol", "", opts.db_path)
    with pytest.raises(ApprovalError, match="separation of duties"):
        svc.record_decision("gate", "Carol", "approved", "self", opts.db_path)
    rejected = svc.record_decision("gate", "dave", "rejected", "budget basis unclear", opts.db_path)
    assert rejected.status == "human_rejected"
    assert check_memo_release(rejected).status == "blocked"
    with pytest.raises(ApprovalError):
        svc.request_review("gate", "erin", "", opts.db_path)


def test_cli_export_memo_reads_the_stored_run(storage_run, tmp_path):
    _, opts = storage_run
    result = subprocess.run([sys.executable, "-m", "diligence.cli", "export-memo", "--case-id", "gate",
                             "--db", opts.db_path, "--output-dir", str(tmp_path)],
                            capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src"}, check=True)
    assert "status=HUMAN-REVIEWED: REJECTED" in result.stdout or "status=DRAFT" in result.stdout
    markdown = next(tmp_path.glob("gate-*.md")).read_text(encoding="utf-8")
    assert RunStore(opts.db_path).latest("gate").memo.figures["leading_candidate"] in markdown
