"""CloudDiligence AI - Streamlit assessment workflow (R4).

Every value on this page comes from an AssessmentRun produced by the R3 five-agent graph and stored
in the SQLite checkpoint store. The page holds no requirements, evidence, candidates or costs of its
own. Run from the repository root:

    .\\.venv\\Scripts\\python.exe -m streamlit run src/diligence/ui/app.py
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import os
import time

import streamlit as st

from diligence.infrastructure.run_store import RunStore
from diligence.reporting.assessment_report import render_assessment_markdown, markdown_to_docx
from diligence.ui import assessment_service as svc

st.set_page_config(page_title="CloudDiligence AI", layout="wide")
st.title("CloudDiligence AI - infrastructure due diligence")
st.caption("Evidence-grounded decision support. Workloads are synthetic. Nothing here approves a vendor, "
           "budget or design, or provisions anything.")

# ------------------------------------------------------------------------------------------- settings
with st.sidebar:
    st.header("Settings")
    db_path = st.text_input("Assessment store (SQLite)", os.getenv("DILIGENCE_UI_DB", ".data/r4-ui.sqlite3"),
                            key="db_path")
    transport_default = os.getenv("DILIGENCE_UI_TRANSPORT", "stdio")
    transport = st.radio("MCP evidence server", ("stdio", "memory"),
                         index=0 if transport_default == "stdio" else 1, key="transport",
                         help="stdio: separate MCP server process. memory: same MCP server over in-process "
                              "streams (faster start).")
    as_of = st.date_input("Evidence freshness date", date.today(), key="as_of")
    corpus_path = st.text_input("Evidence corpus (approved snapshot)", os.getenv("DILIGENCE_UI_CORPUS", ""),
                                key="corpus_path", help="Empty: the default Checkpoint 3.1 corpus.")
    model_proposals = st.toggle("Add model-proposed candidates (Ollama)", value=False, key="model_proposals",
                                help="Runs the R2 model-proposal step; every proposal is checked by the "
                                     "deterministic tools.")
    ollama_model = st.text_input("Ollama model", "qwen3.5:9b", key="ollama_model", disabled=not model_proposals)
    ollama_url = st.text_input("Ollama URL", "http://127.0.0.1:11434", key="ollama_url",
                               disabled=not model_proposals)
    store = RunStore(db_path)
    cases = store.case_ids()
    st.header("Open a case")
    if cases:
        current = st.session_state.get("case_id")
        opened = st.selectbox("Assessed cases", cases, index=cases.index(current) if current in cases else 0,
                              key="open_case")
        if st.button("Open", key="open_button"):
            st.session_state["case_id"] = opened
    else:
        st.caption("No assessments yet.")


def options(daily: Decimal | None = None, growth: Decimal = Decimal("0")) -> svc.AssessmentOptions:
    return svc.AssessmentOptions(db_path=db_path, transport=transport, as_of=as_of, daily_change_percent=daily,
                                 annual_growth_percent=growth, model_proposals=model_proposals,
                                 ollama_model=ollama_model, ollama_base_url=ollama_url,
                                 corpus_path=corpus_path or None)


def follow(job: svc.AssessmentJob, title: str) -> None:
    """Show the agents' events from the checkpoints while the graph runs, then open the case."""
    with st.status(title, expanded=True) as box:
        log = st.empty()
        while job.running:
            latest = job.latest()
            if latest is not None and latest.request.case_id == job.case_id:
                log.dataframe(svc.event_rows(latest), hide_index=True, width="stretch")
            time.sleep(0.5)
        job.thread.join()
        final = job.result or job.latest()
        if final is not None:
            log.dataframe(svc.event_rows(final), hide_index=True, width="stretch")
        if job.error:
            box.update(label=f"Stopped: {job.error}", state="error")
        else:
            box.update(label=f"Finished: {svc.status_view(final)['label']} "
                             f"({time.monotonic() - job.started:.1f} s)", state="complete")
    st.session_state["case_id"] = job.case_id
    st.session_state.pop("job", None)


case_id = st.session_state.get("case_id")
run = store.latest(case_id) if case_id in cases else None

# ---------------------------------------------------------------------------------------------- inputs
st.header("1. Workload, vendor proposal and constraints")
choices = svc.workload_choices()
if run is not None:
    choices = {f"case:{case_id}": f"Current case {case_id} {run.request.case_version} (edit and rerun)", **choices}
choice = st.selectbox("Start from", list(choices), format_func=choices.get, key="choice")
base = run.request.requirements if choice.startswith("case:") else svc.load_choice(choice)
mode = st.radio("Requirements input", ("Edit fields", "Structured JSON"), horizontal=True, key="mode")

with st.form("inputs"):
    k = choice  # widget keys follow the selected base so defaults refresh when it changes
    if mode == "Structured JSON":
        json_text = st.text_area("WorkloadRequirements JSON", base.model_dump_json(indent=2), height=360,
                                 key=f"json:{k}")
    else:
        c1, c2, c3 = st.columns(3)
        regions = c1.text_input("Allowed regions", ", ".join(base.allowed_regions), key=f"regions:{k}")
        residency = c1.text_input("Data residency", ", ".join(base.data_sovereignty), key=f"residency:{k}")
        storage_types = ["gp3", "io2", "(not stated)"]
        storage_type = c1.selectbox("Storage type", storage_types,
                                    index=storage_types.index(base.storage_type or "(not stated)"),
                                    key=f"stype:{k}")
        storage_gib = c1.text_input("Storage GiB", str(base.storage_gib.value), key=f"gib:{k}")
        iops = c2.text_input("Sustained IOPS", str(base.iops.value), key=f"iops:{k}")
        throughput = c2.text_input("Throughput MiB/s", str(base.throughput_mib_s.value), key=f"mibs:{k}")
        latency = c2.text_input("Latency ms (optional)", str(base.latency_ms.value) if base.latency_ms else "",
                                key=f"lat:{k}")
        availability = c2.text_input("Availability %", str(base.availability_percent.value), key=f"avail:{k}")
        rto = c2.text_input("RTO hours", str(base.rto_hours.value), key=f"rto:{k}")
        rpo = c2.text_input("RPO hours", str(base.rpo_hours.value), key=f"rpo:{k}")
        budget = c3.text_input("Budget USD", "" if base.budget_usd is None else str(base.budget_usd),
                               key=f"budget:{k}")
        periods = ["(not stated)", "monthly", "term"]
        period = c3.selectbox("Budget period", periods, index=periods.index(base.budget_period or "(not stated)"),
                              key=f"period:{k}")
        views = ["(not stated)", "amortized", "cash"]
        view = c3.selectbox("Budget cost view", views, index=views.index(base.budget_cost_view or "(not stated)"),
                            key=f"view:{k}")
        term = c3.selectbox("Term months", [36, 60], index=0 if base.term_months <= 36 else 1, key=f"term:{k}")
        constraints = c3.text_area("Hard constraints (comma or line separated)",
                                   "\n".join(base.hard_constraints), key=f"hard:{k}")
    claims_default = ("\n".join(c.text for c in run.request.vendor_claims)
                      if run is not None and choice.startswith("case:") else "")
    proposal = st.text_area("Vendor proposal text (each sentence is checked against authoritative evidence)",
                            claims_default, key=f"proposal:{k}")
    upload = st.file_uploader("...or upload a vendor proposal (.txt / .md)", type=["txt", "md"], key=f"upload:{k}")
    d1, d2, d3 = st.columns(3)
    daily = d1.text_input("Daily data change % (optional; enables backup and replication costs)", "",
                          key=f"daily:{k}")
    growth = d2.text_input("Annual storage growth %", "0", key=f"growth:{k}")
    new_case_id = d3.text_input("New case ID", f"{base.workload_id}-{len(cases) + 1}", key=f"caseid:{k}")
    start = st.form_submit_button("Start new assessment", type="primary")
    rerun = st.form_submit_button("Rerun current case as a new version", disabled=run is None)

if start or rerun:
    try:
        if mode == "Structured JSON":
            requirements = svc.requirements_from_json(json_text)
        else:
            requirements = svc.apply_changes(base, svc.RequirementChanges(
                allowed_regions=svc.split_list(regions), data_sovereignty=svc.split_list(residency),
                storage_type=None if storage_type == "(not stated)" else storage_type,
                storage_gib=svc.decimal_or_none(storage_gib), iops=svc.decimal_or_none(iops),
                throughput_mib_s=svc.decimal_or_none(throughput), latency_ms=svc.decimal_or_none(latency),
                availability_percent=svc.decimal_or_none(availability), rto_hours=svc.decimal_or_none(rto),
                rpo_hours=svc.decimal_or_none(rpo), budget_usd=svc.decimal_or_none(budget),
                budget_period=None if period == "(not stated)" else period,
                budget_cost_view=None if view == "(not stated)" else view, term_months=int(term),
                hard_constraints=svc.split_list(constraints)))
            if storage_type == "(not stated)" and base.storage_type is not None:
                requirements = requirements.model_copy(update={"storage_type": None})
        text = upload.getvalue().decode("utf-8") if upload is not None else proposal
        claims = svc.vendor_claims(text)
        opts = options(svc.decimal_or_none(daily), svc.decimal_or_none(growth) or Decimal("0"))
        if start:
            job = svc.start_assessment(svc.build_request(new_case_id.strip(), requirements, claims, opts), opts)
            follow(job, f"Five-agent assessment of {new_case_id} running")
        else:
            job = svc.rerun_assessment(case_id, requirements, claims, opts)
            follow(job, f"Re-assessing {case_id} as a new version")
        st.rerun()
    except Exception as error:  # validation and guardrail refusals are shown, not swallowed
        st.error(f"Not started: {error}")

if run is None:
    st.info("Start an assessment or open an existing case to see results.")
    st.stop()

# ---------------------------------------------------------------------------------------------- status
view = svc.status_view(run)
getattr(st, view["kind"])(f"**{case_id} {run.request.case_version} - {view['label']}**: {view['explanation']}")
m = st.columns(6)
m[0].metric("Case version", run.request.case_version)
m[1].metric("Status", run.status)
m[2].metric("Revision rounds", run.revision_count)
m[3].metric("Tool calls (denied)", f"{len(run.tool_calls)} ({sum(not c.allowed for c in run.tool_calls)})")
m[4].metric("Evidence accepted", len(run.evidence.accepted_evidence_ids) if run.evidence else 0)
m[5].metric("Source conflicts", len(run.evidence.conflicts) if run.evidence else 0)
if run.status == "incomplete" and st.button("Resume from checkpoint", key="resume"):
    follow(svc.resume(case_id, options()), f"Resuming {case_id}")
    st.rerun()

tabs = st.tabs(["2. Agent execution", "3. Evidence", "4. Candidates", "5. Calculations",
                "6. Conflicts & open issues", "7. Versions", "8. Review & export"])

with tabs[0]:
    st.subheader("Agent events")
    st.dataframe(svc.event_rows(run), hide_index=True, width="stretch")
    if run.plan is not None:
        st.caption("Supervisor plan - evidence needs: " + ", ".join(run.plan.evidence_needs))
    st.subheader("Tool calls checked by the guardrail gateway")
    st.dataframe(svc.tool_call_rows(run), hide_index=True, width="stretch")

with tabs[1]:
    st.subheader("Retrieved passages (Checkpoint 3.1 hybrid retrieval over MCP)")
    if run.evidence is None:
        st.warning("No evidence step completed.")
    else:
        st.caption(f"Queries: {' | '.join(run.evidence.queries)}")
        st.dataframe(svc.evidence_rows(run), hide_index=True, width="stretch")
        if run.memo is not None:
            st.markdown("**Cited in the memo:** " + ", ".join(f"`{e}`" for e in run.memo.cited_evidence_ids))

with tabs[2]:
    st.subheader("Architecture candidates (one per objective profile)")
    rows = svc.candidate_rows(run)
    if not rows:
        st.warning("No architecture step completed.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")
        a = run.architecture
        st.caption(f"Search: {a.search_status}; {a.evaluated_count} configurations evaluated; "
                   f"Pareto front: {', '.join(a.pareto_front) or 'empty'}; stop reason: {a.stop_reason or '-'}")
        proposal_rows = svc.model_proposal_rows(run)
        if proposal_rows:
            st.subheader("Model-proposed configurations (live inference, checked by the tools)")
            st.dataframe(proposal_rows, hide_index=True, width="stretch")

with tabs[3]:
    if run.architecture is None:
        st.warning("No candidates to calculate.")
    else:
        selected = st.selectbox("Candidate", [c.candidate_id for c in run.architecture.selected], key="calc_cand")
        record = run.financial_for(selected)
        if record is None:
            st.warning("The Financial Analyst has not calculated this candidate.")
        else:
            st.caption(f"Financial Analyst record (revision {record.revision}); matches search TCO: "
                       f"{record.matches_search_tco}; unknown cost items: "
                       f"{', '.join(record.unknown_cost_items) or 'none'}")
            for note in record.notes:
                st.warning(note)
        st.markdown("**Cost lines**")
        st.dataframe(svc.cost_line_rows(run, selected), hide_index=True, width="stretch")
        st.markdown("**Term totals**")
        st.dataframe(svc.term_rows(run, selected), hide_index=True, width="stretch")
        left, right = st.columns(2)
        left.markdown("**Capacity**")
        left.dataframe(svc.capacity_rows(run, selected), hide_index=True, width="stretch")
        right.markdown("**Constraint checks**")
        right.dataframe(svc.constraint_rows(run, selected), hide_index=True, width="stretch")
        findings = svc.review_check_rows(run, selected)
        st.markdown("**Independent reviewer findings for this candidate**")
        if findings:
            st.dataframe(findings, hide_index=True, width="stretch")
        else:
            st.caption("None: the reviewer's own recalculation agreed with these figures."
                       if run.reviews else "Not reviewed yet.")

with tabs[4]:
    st.subheader("Source conflicts")
    conflicts = svc.conflict_rows(run)
    if conflicts:
        st.dataframe(conflicts, hide_index=True, width="stretch")
    else:
        st.caption("None detected.")
    st.subheader("Vendor proposal design review")
    vendor_rows = svc.vendor_design_rows(run)
    if vendor_rows:
        st.dataframe(vendor_rows, hide_index=True, width="stretch")
    else:
        st.caption("No design stated in the vendor proposal.")
    st.subheader("Open issues and escalations")
    st.dataframe(svc.open_issue_rows(run), hide_index=True, width="stretch")

with tabs[5]:
    st.subheader("Case versions")
    versions = store.versions(case_id)
    st.dataframe(svc.version_rows(db_path, case_id), hide_index=True, width="stretch")
    if len(versions) > 1:
        st.markdown(f"**Requirement changes {versions[-2].request.case_version} -> "
                    f"{versions[-1].request.case_version}**")
        st.dataframe(svc.requirement_diff(versions[-2].request.requirements, versions[-1].request.requirements),
                     hide_index=True, width="stretch")
    with st.expander("Current requirements"):
        st.dataframe(svc.requirement_rows(run.request.requirements), hide_index=True, width="stretch")

with tabs[6]:
    release_status, checks = svc.release_rows(run)
    st.subheader(f"Release gate: {release_status.upper()}")
    st.dataframe(checks, hide_index=True, width="stretch")
    reviewable = run.status in ("awaiting_human", "escalated")
    st.subheader("Human review")
    if run.review_request is not None:
        st.info(f"Review requested by {run.review_request.requested_by} for {run.review_request.case_version}"
                + (f": {run.review_request.note}" if run.review_request.note else ""))
    if run.human_decision is not None:
        st.success(f"Decision: {run.human_decision.action} by {run.human_decision.authorized_reviewer} - "
                   f"{run.human_decision.reason}")
    if reviewable and run.review_request is None:
        with st.form("request_review"):
            requester = st.text_input("Your name", key="requester")
            note = st.text_input("Note for the reviewer", key="request_note")
            if st.form_submit_button("Request human review"):
                try:
                    svc.request_review(case_id, requester, note, db_path)
                    st.rerun()
                except Exception as error:
                    st.error(str(error))
    if reviewable and run.review_request is not None:
        with st.form("decide"):
            st.caption("Reviewer identity is a typed name (no authentication in this prototype). The requester "
                       "cannot approve their own request. Escalated cases cannot be approved.")
            reviewer = st.text_input("Reviewer name", key="reviewer")
            actions = (["approved"] if run.status == "awaiting_human" else []) + ["rejected", "revision_requested"]
            action = st.selectbox("Decision", actions, key="decision")
            reason = st.text_input("Reason", key="reason")
            if st.form_submit_button("Record decision"):
                try:
                    svc.record_decision(case_id, reviewer, action, reason, db_path)
                    st.rerun()
                except Exception as error:
                    st.error(str(error))
    st.subheader("Diligence memo")
    markdown = render_assessment_markdown(run)
    stem = f"{case_id}-{run.request.case_version}-{svc.status_view(run)['label'].split(':')[0].lower()}"
    docx_path = markdown_to_docx(markdown, os.path.join(os.path.dirname(db_path) or ".", "exports", f"{stem}.docx"))
    e1, e2 = st.columns(2)
    e1.download_button("Export Markdown", markdown.encode("utf-8"), file_name=f"{stem}.md", mime="text/markdown",
                       key="export_md")
    e2.download_button("Export DOCX", docx_path.read_bytes(), file_name=f"{stem}.docx", key="export_docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    with st.container(border=True):
        st.markdown(markdown)
