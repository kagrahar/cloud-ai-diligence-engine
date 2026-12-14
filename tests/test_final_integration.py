"""Final verification - one assessment state flows through every component.

The test drives the real Streamlit app (AppTest) to start an assessment, then checks the stored run
against each component called directly, not against recorded traces or expected labels:

- retrieval: the passages in the state are exactly what the Checkpoint 3.1 retriever returns for the
  researcher's own queries;
- architecture search: every selected candidate has a matching MCP branch record in the case store;
- calculation tools: each financial record equals a fresh call of the TCO tool on the stored candidate;
- reviewer: re-reviewing the stored state reproduces the stored decision, and a tampered financial
  record is caught by the reviewer and by the release gate;
- reporting and UI: the memo, the exported report and the page show the same vendor-design findings
  and figures that the state holds.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from diligence.agents.evidence_researcher import EvidenceResearcher, accepted_chunks
from diligence.agents.mcp_client import MCPClient
from diligence.agents.reviewer import IndependentReviewer
from diligence.agents.runtime import AgentRuntime, build_gateway, money
from diligence.infrastructure.mcp_evidence_server import BranchRecordStore, build_server
from diligence.infrastructure.run_store import RunStore
from diligence.orchestration.multi_agent import DEFAULT_CORPUS, DEFAULT_PRICING, load_rate_card
from diligence.reporting.assessment_report import render_assessment_markdown
from diligence.reporting.release_gate import check_memo_release
from diligence.retrieval.checkpoint31 import Checkpoint31Retriever
from diligence.tools.architecture_tco import CostAssumptions, calculate_candidate_tco
from diligence.tools.volume_limits import derive_volume_limits
from diligence.ui import assessment_service as svc

APP = str(Path(__file__).resolve().parents[1] / "src" / "diligence" / "ui" / "app.py")
STORAGE = "file:data/workloads/synthetic-storage-migration.json"
CASE = "fv-integration"
PROPOSAL = ("Proposed design: one m6i.4xlarge in us-east-1 with an 8,192 GiB gp3 volume at 6,000 IOPS and "
            "250 MiB/s, for $900 per month. gp3 includes a baseline of 16,000 IOPS.")


def _click(at: AppTest, label: str) -> AppTest:
    return at.button[[b.label for b in at.button].index(label)].click().run()


def _frame(at: AppTest, column: str):
    return next(df.value for df in at.dataframe if column in df.value.columns)


@pytest.fixture(scope="module")
def assessed(tmp_path_factory):
    db = tmp_path_factory.mktemp("fv") / "fv.sqlite3"
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("DILIGENCE_UI_DB", str(db))
    monkeypatch.setenv("DILIGENCE_UI_TRANSPORT", "memory")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.date_input(key="as_of").set_value(date(2026, 12, 14))
    at.run()
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_area(key=f"proposal:{STORAGE}").set_value(PROPOSAL)
    at.text_input(key=f"budget:{STORAGE}").set_value("2000")
    at.text_input(key=f"caseid:{STORAGE}").set_value(CASE)
    at = _click(at, "Start new assessment")
    assert not at.exception and not at.error
    yield at, db, RunStore(db).latest(CASE)
    monkeypatch.undo()


def _runtime(run, db):
    client = MCPClient.in_memory(build_server(case_id=run.case_id, db_path=db, corpus_path=DEFAULT_CORPUS)).start()
    rate_card = load_rate_card(DEFAULT_PRICING)
    gateway = build_gateway(run.request, rate_card, client)
    return AgentRuntime(request=run.request, rate_card=rate_card, mcp=client, gateway=gateway), client


def test_retrieval_in_state_is_the_retriever_output(assessed):
    _, _, run = assessed
    retriever = Checkpoint31Retriever(DEFAULT_CORPUS)
    for need, sku, query in EvidenceResearcher().queries_for(run):
        stored = [(p.evidence_id, p.retriever_accepted) for p in run.evidence.passages
                  if p.need == need and p.query == query]
        direct = [(r.chunk.chunk_id, r.accepted) for r in
                  retriever.search(query=query, sku=sku, dense_limit=5, bm25_limit=5, final_limit=5)]
        assert stored == direct, need
    assert {c.tool for c in run.tool_calls if c.agent == "evidence_researcher"} == {"evidence_search"}


def test_search_candidates_are_recorded_in_the_mcp_branch_store(assessed):
    _, db, run = assessed
    records = {r["record_id"]: r for r in BranchRecordStore(db).list(CASE)}
    assert set(run.architecture.branch_record_ids) <= set(records)
    for candidate in run.architecture.selected:
        record = next(r for rid, r in records.items() if rid.endswith(":" + candidate.candidate_id))
        assert record["status"] == candidate.status
        assert record["monthly_run_rate_known_usd"] == str(candidate.tco.monthly_run_rate_known_usd)


def test_financial_records_equal_a_fresh_tool_call_on_the_stored_candidates(assessed):
    _, _, run = assessed
    request = run.request
    rate_card = load_rate_card(DEFAULT_PRICING)
    assumptions = CostAssumptions(terms_months=tuple(sorted({36, 60, request.requirements.term_months})),
                                  annual_storage_growth=request.annual_storage_growth,
                                  daily_change_fraction=request.daily_change_fraction)
    chunks = accepted_chunks(run.evidence)
    assert len(run.architecture.selected) == 3
    for candidate in run.architecture.selected:
        fresh = calculate_candidate_tco(
            requirements=request.requirements, compute=candidate.compute, storage=candidate.storage,
            resilience=candidate.resilience, network=candidate.network, rate_card=rate_card,
            limits=derive_volume_limits(chunks, candidate.storage.volume_type), assumptions=assumptions)
        record = run.financial_for(candidate.candidate_id)
        assert record.tco == fresh
        assert record.monthly_run_rate_known_usd == fresh.monthly_run_rate_known_usd
        assert run.memo.figures[f"{candidate.candidate_id}.monthly_run_rate_known_usd"] == money(
            fresh.monthly_run_rate_known_usd)


def test_reviewer_and_release_gate_read_the_state_and_catch_tampering(assessed):
    _, db, run = assessed
    runtime, client = _runtime(run, db)
    try:
        again = IndependentReviewer().run(run, runtime)
        assert again.decision == run.reviews[-1].decision
        assert [f.check for f in again.findings] == [f.check for f in run.reviews[-1].findings]

        leading = run.memo.figures["leading_candidate"]
        record = run.financial_for(leading)
        tampered_record = record.model_copy(update={"monthly_run_rate_known_usd":
                                                    record.monthly_run_rate_known_usd + Decimal("100")})
        tampered = run.model_copy(update={"financial": tuple(
            tampered_record if r.candidate_id == leading else r for r in run.financial)})
        review = IndependentReviewer().run(tampered, runtime)
        flagged = [f for f in review.findings if leading in f.candidate_ids]
        assert flagged and review.decision != "approve_draft"
        gate = check_memo_release(tampered)
        assert any(name == "figures_match_financial_records" and not passed for name, passed, _ in gate.checks)
    finally:
        client.close()


def test_vendor_review_conflict_and_memo_are_one_state_in_report_and_ui(assessed):
    at, _, run = assessed
    review = run.architecture.vendor_design
    assert review is not None and review.stated["instance_type"] == "m6i.4xlarge"
    categories = {f.category for f in review.findings if f.status == "fail"}
    # $900/month is below the design's own lower bound, and it leaves out the workload's 2,000 GiB egress
    assert {"cost_claim", "network_egress_cost"} <= categories
    assert Decimal(review.cost_basis["monthly_lower_bound_usd"]) > Decimal("900")
    conflict = next(c for c in run.evidence.conflicts if c.parameter == "gp3.baseline_iops")
    assert conflict.claimed_value == Decimal("16000") and conflict.authoritative_value == Decimal("3000")

    memo = run.memo.markdown
    assert "## Vendor proposal design review" in memo
    for finding in review.findings:
        assert finding.detail in memo
    assert "500 IOPS per GiB" in memo  # evidence quoted whole, not cut mid-number
    report = render_assessment_markdown(run)
    # the export replaces the memo's status line with the run's status banner and appends its own review
    # section; everything between them is the memo itself
    body = memo.split(f"**{run.memo.status_label}**", 1)[1].split("\n## Review and approval", 1)[0].strip()
    assert body in report.replace("\r\n", "\n")

    shown = _frame(at, "Finding")
    assert list(shown["Finding"]) == [row["Finding"] for row in svc.vendor_design_rows(run)]
    shown_conflicts = _frame(at, "Conflict")
    assert set(shown_conflicts["Conflict"]) == {c.conflict_id for c in run.evidence.conflicts}
