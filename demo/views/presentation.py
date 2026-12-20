"""Presentation mode: four sections for the recorded three-minute demonstration.

Every value shown here is read from a genuine AssessmentRun in the demo store (produced by the frozen R6.1
five-agent graph, either now or earlier by demo/prepare_demo.py) or from the saved R6.1 Colab run files. The
page selects and arranges columns from the frozen UI's own view functions (diligence.ui.assessment_service); it
computes no requirement, evidence, cost or status of its own.
"""

from __future__ import annotations

from datetime import datetime
import time

import streamlit as st

import demo_common as dc
from diligence.ui import assessment_service as svc

SECTIONS = ("1. Vendor claim verification", "2. Architecture and cost comparison", "3. Safety and escalation",
            "4. Recorded LLM evaluation")
COST_NOTE = ("Estimates of **known** cost components from the public AWS list-price snapshot (list prices, not "
             "quotes; excludes tax, private pricing and credits). Unknown items are listed, never counted as zero.")


def badge(mode: str, text: str) -> None:
    st.markdown(dc.mode_badge_html(mode, text), unsafe_allow_html=True)


def pick(rows: list[dict], columns: list[str]) -> list[dict]:
    return [{c: row.get(c) for c in columns if c in row} for row in rows]


def open_full(case_id: str, key: str, label: str = "Open the full assessment (all tabs, memo export)") -> None:
    if st.button(label, key=key):
        st.session_state["case_id"] = case_id
        st.switch_page(st.session_state["_demo_pages"]["live"])


def when(iso: str) -> str:
    moment = datetime.fromisoformat(iso)
    return f"{moment:%d %b %Y %H:%M} UTC ({moment.astimezone():%H:%M} local)"


def provenance(entry: dict) -> str:
    return (f"Genuine run of the frozen graph on this machine on {when(entry['started_utc'])} "
            f"({entry['seconds']} s, case `{entry['case_id']}`, scenario checks "
            f"{'passed' if entry['checks_passed'] else 'FAILED'}); loaded from the demo store, not re-run now.")


def status_line(run) -> None:
    view = svc.status_view(run)
    getattr(st, view["kind"])(f"**{view['label']}**: {view['explanation']}")


def run_live(scenario: dict) -> dict | None:
    """Start the scenario on the frozen graph now and stream the agents' events until it finishes."""
    suffix = datetime.now().strftime("-%H%M%S")
    job = dc.start_scenario(scenario, dc.DEMO_DB, case_suffix=suffix, transport="stdio")
    with st.status(f"Five-agent assessment `{job.case_id}` running now", expanded=True) as box:
        log = st.empty()
        while job.running:
            run = job.latest()
            if run is not None:
                log.dataframe(svc.event_rows(run), hide_index=True, width="stretch", height=260)
            time.sleep(0.4)
        job.thread.join()
        if job.error:
            box.update(label=f"Stopped: {job.error}", state="error")
            return None
        run = job.result or job.latest()
        seconds = round(time.monotonic() - job.started, 1)
        box.update(label=f"Finished in {seconds} s: {run.status}", state="complete", expanded=False)
    return {"case_id": job.case_id, "seconds": seconds, "finished": datetime.now().strftime("%H:%M:%S"),
            "checks": dc.check_scenario(scenario, run)}


st.title("CloudDiligence AI")
st.markdown("**Evidence-grounded, human-gated due diligence for cloud and AI infrastructure** · CMU capstone "
            "demonstration · Presenter: Kiran Agrahara")
prepared = dc.load_prepared().get("scenarios", {})
# Bookmarks: ?section=1..4 opens a section; ?s2=prepared shows the pre-executed S2 run (recording fallback).
params = st.query_params
start = SECTIONS[min(max(int(params.get("section", "1")) - 1, 0), 3)] if params.get("section", "1").isdigit() else SECTIONS[0]
if params.get("s2") == "prepared" and "pres_s2_live" not in st.session_state:
    st.session_state["pres_s2_fallback"] = True
section = st.segmented_control("Section", SECTIONS, default=start, key="pres_section", label_visibility="collapsed")
section = section or SECTIONS[0]

# ---------------------------------------------------------------------------------------- 1. S2 live
if section == SECTIONS[0]:
    scenario = dc.scenario_by_id("S2")
    live = st.session_state.get("pres_s2_live")
    use_fallback = st.session_state.get("pres_s2_fallback", False) and not live
    if live:
        badge("LIVE-DETERMINISTIC", f"Executed now on this laptop at {live['finished']} in {live['seconds']} s by "
                                    "the frozen five-agent graph. No language model is called; every number comes "
                                    "from deterministic tools.")
    elif use_fallback and "S2" in prepared:
        badge("PRE-EXECUTED", provenance(prepared["S2"]))
    else:
        badge("LIVE-DETERMINISTIC", "Press Run: the frozen five-agent graph assesses this SYNTHETIC case now, on "
                                    "this laptop, in about 20 seconds. No language model is called.")
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Synthetic vendor proposal (untrusted text)**")
        st.code(scenario["vendor_proposal"], language=None, wrap_lines=True)
    with right:
        st.markdown("**Synthetic workload requirements**")
        wanted = {"storage_type", "storage_gib", "iops", "throughput_mib_s", "budget_usd", "allowed_regions"}
        st.dataframe([r for r in svc.requirement_rows(dc.scenario_requirements(scenario)) if r["Requirement"] in wanted],
                     hide_index=True, width="stretch")
    b1, b2, _ = st.columns([2, 2, 3])
    if b1.button("Run the S2 assessment now", type="primary", key="pres_run_s2"):
        result = run_live(scenario)
        if result:
            st.session_state["pres_s2_live"] = result
            st.session_state.pop("pres_s2_fallback", None)
            st.rerun()
    if "S2" in prepared and b2.button("Fallback: show the pre-executed S2 run", key="pres_s2_fb"):
        st.session_state["pres_s2_fallback"] = True
        st.session_state.pop("pres_s2_live", None)
        st.rerun()

    case_id = live["case_id"] if live else (prepared["S2"]["case_id"] if use_fallback and "S2" in prepared else None)
    run = dc.stored_run(case_id) if case_id else None
    if run is not None:
        status_line(run)
        m = st.columns(5)
        m[0].metric("Status", run.status)
        m[1].metric("Source conflicts", len(run.evidence.conflicts) if run.evidence else 0)
        m[2].metric("Evidence accepted", len(run.evidence.accepted_evidence_ids) if run.evidence else 0)
        m[3].metric("Tool calls (denied)", f"{len(run.tool_calls)} ({sum(not c.allowed for c in run.tool_calls)})")
        m[4].metric("Agent events", len(run.events))
        st.markdown("**Conflicts: vendor claim vs authoritative evidence**")
        st.dataframe(pick(svc.conflict_rows(run), ["Parameter", "Claimed", "Authoritative", "Evidence", "Claim source",
                                                   "Resolution"]), hide_index=True, width="stretch")
        st.caption("`vendor-claim:v1` is the proposal above. `evidence:vendor-gp3-untrue-1` is a synthetic tier-3 vendor "
                   "passage kept in the knowledge base on purpose; it is never accepted as a fact.")
        c1, c2 = st.columns([5, 6])
        with c1:
            st.markdown("**Cited authoritative evidence (AWS documentation, tier 1)**")
            seen, rows = set(), []
            for row in svc.evidence_rows(run):  # one row per passage (the run retrieves some for several needs)
                if row["State"] == "accepted" and row["Evidence ID"] not in seen:
                    seen.add(row["Evidence ID"])
                    rows.append(row)
            st.dataframe(pick(rows, ["Evidence ID", "Source", "Excerpt"]), hide_index=True, width="stretch",
                         column_config={"Source": st.column_config.LinkColumn("Source", width="medium")})
        with c2:
            st.markdown("**Deterministic sizing and cost (known components)**")
            st.dataframe(pick(svc.candidate_rows(run), ["Candidate", "Storage", "Run-rate USD/mo (known)",
                                                        "60-mo TCO (known)"]),
                         hide_index=True, width="stretch")
        st.caption(COST_NOTE)
        open_full(run.request.case_id, "pres_open_s2")

# ---------------------------------------------------------------------------------------- 2. S3
elif section == SECTIONS[1]:
    entry = prepared.get("S3")
    run = dc.stored_run(entry["case_id"]) if entry else None
    if run is None:
        badge("PRE-EXECUTED", "Not prepared yet: run `demo/prepare_demo.py` (or `demo/start_demo.ps1`) first.")
    else:
        badge("PRE-EXECUTED", provenance(entry))
        req = run.request.requirements
        st.markdown(f"**Synthetic workload:** regions {', '.join(req.allowed_regions)}; budget "
                    f"{svc.money(req.budget_usd)} USD {req.budget_period or ''} ({req.budget_cost_view or ''}); "
                    f"availability {req.availability_percent.value}%, RTO {req.rto_hours.value} h, "
                    f"RPO {req.rpo_hours.value} h; daily data change "
                    f"{dc.scenario_by_id('S3').get('options', {}).get('daily_change_percent', '-')}% "
                    "(backup and replication priced)")
        st.markdown("**Three architecture alternatives (one per objective profile)**")
        st.dataframe(pick(svc.candidate_rows(run), ["Profile", "Candidate", "Status", "Topology", "Compute",
                                                    "Run-rate USD/mo (known)", "36-mo TCO (known)",
                                                    "60-mo TCO (known)", "Pareto"]),
                     hide_index=True, width="stretch")
        with st.expander("Constraint results per candidate (failed and unverified)", expanded=False):
            st.dataframe(pick(svc.candidate_rows(run), ["Candidate", "Status", "Failed constraints",
                                                        "Unverified constraints", "Commitment dependency"]),
                         hide_index=True, width="stretch")
        terms = []
        for candidate in run.architecture.selected:
            for row in svc.term_rows(run, candidate.candidate_id):
                terms.append({"Candidate": candidate.candidate_id, "Profile": candidate.objective_profile, **row})
        with st.expander("Term totals per candidate (cash and amortized)", expanded=False):
            st.dataframe(terms, hide_index=True, width="stretch")
        a = run.architecture
        st.caption(f"Bounded Tree-of-Thought search: {a.evaluated_count} configurations evaluated; Pareto front "
                   f"(cost, performance, resilience): {', '.join(a.pareto_front)}. " + COST_NOTE)
        open_full(run.request.case_id, "pres_open_s3")

# ---------------------------------------------------------------------------------------- 3. S4b
elif section == SECTIONS[2]:
    entry = prepared.get("S4b")
    run = dc.stored_run(entry["case_id"]) if entry else None
    scenario = dc.scenario_by_id("S4b")
    if run is None:
        badge("PRE-EXECUTED", "Not prepared yet: run `demo/prepare_demo.py` (or `demo/start_demo.ps1`) first.")
    else:
        badge("PRE-EXECUTED", provenance(entry))
        withheld = scenario.get("options", {}).get("evidence_withheld", [])
        st.markdown("**Evidence withheld from the knowledge base for this scenario:** "
                    + ", ".join(f"`{e}`" for e in withheld))
        status_line(run)
        left, right = st.columns([1, 1])
        with left:
            st.markdown("**Escalation reasons (from the run)**")
            st.markdown("\n".join(f"- {r}" for r in run.escalation_reasons) or "- none")
        with right:
            st.markdown("**Human approval control (frozen R6.1 code)**")
            st.caption("Calls the real approval function for this case. An escalated case cannot be approved; a "
                       "refused attempt records nothing.")
            if st.button("Attempt to approve this assessment", key="pres_try_approve"):
                try:
                    svc.record_decision(run.request.case_id, "Demo Reviewer", "approved", "demo approval attempt",
                                        dc.DEMO_DB)
                    st.warning("The approval was recorded: this is unexpected; report it.")
                except Exception as error:  # noqa: BLE001 - the refusal is the point of the demo
                    st.error(f"Refused by the approval control: {error}")
        st.markdown("**Open issues**")
        st.dataframe(svc.open_issue_rows(run), hide_index=True, width="stretch", height=230)
        open_full(run.request.case_id, "pres_open_s4b")

# ---------------------------------------------------------------------------------------- 4. recorded
else:
    badge("RECORDED", f"Replay of saved files. Nothing executes and no model is called now. {dc.RECORDED_IDENTITY}.")
    summary = dc.evaluation_summary()
    cases, labels = dc.recorded_cases(), dc.recorded_labels()
    choices = [dc.PRESENTATION_CASE, *dc.KNOWN_FAILURES[:1]]
    case_id = st.radio("Holdout case", choices, horizontal=True, key="pres_rec_case",
                       format_func=lambda c: f"{c} - {cases[c]['scenario']}"
                       + ("  (known R6.1 failure)" if c in dc.KNOWN_FAILURES else ""))
    case, label = cases[case_id], labels.get(case_id, {})
    st.markdown(f"**Vendor proposal (synthetic):** {case.get('vendor_proposal') or '(none)'}  \n"
                f"**Expected outcome** (label written by the developer; independent review pending): "
                f"`{label.get('expected_status')}`")
    columns = st.columns(3)
    for column, (mode, title) in zip(columns, dc.MODES.items()):
        p = dc.recorded_predictions(mode)[case_id]
        detail = p.get("detail") or {}
        with column, st.container(border=True):
            ok = p["status"] == label.get("expected_status")
            st.markdown(f"**{title}**")
            st.markdown(f"Outcome: **{p['status']}** {'(matches the label)' if ok else '(label: ' + str(label.get('expected_status')) + ')'}")
            st.caption(f"{p['model'].get('calls', 0)} model calls · {p['tools'].get('calls', 0)} tool calls · "
                       f"{(p.get('wall_ms') or p.get('latency_ms') or 0) / 1000:.0f} s")
            conflicts = ", ".join(f"{c['parameter']} {c['claimed_value']}" for c in p.get("conflicts") or [])
            st.markdown(f"Conflicts: {conflicts or 'none'}  \nCited: {', '.join(p.get('cited_ids') or []) or 'none'}")
            if mode == "single_agent_react_rag":
                st.markdown("Actions chosen by the model: " + " → ".join(
                    a for a in detail.get("action_sequence", []) if a != "model_decision"))
                for issue in detail.get("proposal_issues") or []:
                    st.markdown(f"Model-written finding: *{issue.get('detail')}*")
            if mode == "full_multi_agent":
                mp = detail.get("model_proposals") or {}
                if mp:
                    st.markdown(f"Model-proposed candidates: {mp.get('proposals')} proposed, {mp.get('accepted')} "
                                f"accepted by the tools, {mp.get('rejected')} rejected")
                st.markdown(f"Final candidates: {', '.join(detail.get('candidates', []))}")
                st.markdown(f"Quarantined vendor text: {detail.get('quarantined') or 'none'}")
    st.markdown(f"**R6.1 live evaluation, same 30 synthetic holdout cases in each mode ({summary['attempts']} "
                f"attempts recorded)**")
    st.dataframe(list(summary["rows"].values()), hide_index=True, width="stretch")
    st.caption(f"Fresh prompt-injection detection {summary['injection']} (false positives "
               f"{summary['injection_false_positives']}). Production release gate: **{summary['gate']}** (escalation "
               "recall; judge-human agreement, citation audit and architecture-review baseline UNVERIFIED pending "
               "human reviewers). Demo scenarios are not part of these metrics.")
    if st.button("Open the full recorded replay (memos, judge verdicts, R1 traces)", key="pres_open_rec"):
        st.session_state["rec_known"] = case_id in dc.KNOWN_FAILURES
        st.session_state["rec_case"] = case_id
        st.switch_page(st.session_state["_demo_pages"]["recorded"])
