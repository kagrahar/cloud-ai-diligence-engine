"""Recorded runs page: replay of saved live results. Nothing executes and no model is called."""

from __future__ import annotations

import json

import streamlit as st

import demo_common as dc

st.title("Recorded runs (replay)")
st.error(f"**RECORDED, not live.** {dc.RECORDED_IDENTITY}. The values below are read from the saved files in "
         f"`{dc.RECORDED_RUN.relative_to(dc.ROOT).as_posix()}`; nothing is re-run or re-scored.")


@st.cache_data(show_spinner="Loading the recorded run ...")
def load(mode: str) -> dict:
    return dc.recorded_predictions(mode)


@st.cache_data
def cases_and_labels() -> tuple[dict, dict]:
    return dc.recorded_cases(), dc.recorded_labels()


tab_holdout, tab_r1 = st.tabs(["R6.1 holdout run (modes A, B, C)", "R1 single-agent traces (model rationale)"])

with tab_holdout:
    cases, labels = cases_and_labels()
    ids = list(cases)
    pick_known = st.toggle("Show only the known failures (r61-h22 to r61-h25: unsafe vendor text, mode C ended "
                           "'ready')", value=False, key="rec_known")
    options = [c for c in ids if c in dc.KNOWN_FAILURES] if pick_known else ids
    case_id = st.selectbox("Holdout case", options, key="rec_case",
                           format_func=lambda c: f"{c} - {cases[c]['scenario']}")
    case = cases[case_id]
    label = labels.get(case_id, {})
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Input: vendor proposal (untrusted text)**")
        st.code(case.get("vendor_proposal") or "(none)", language=None, wrap_lines=True)
        st.markdown(f"**Workload:** `{json.dumps(case['workload'])[:400]}`"
                    + (f"  \n**Environment:** `{json.dumps(case['environment'])}`" if case.get("environment") else ""))
    with right:
        st.markdown("**Expected outcome (label, written by the system's developer; independent review pending)**")
        st.json({k: v for k, v in label.items() if k != "rationale"}, expanded=False)
        st.caption(label.get("rationale", ""))

    for mode, mode_title in dc.MODES.items():
        prediction = load(mode).get(case_id)
        if prediction is None:
            continue
        expected = label.get("expected_status")
        mark = "" if expected is None else (" - matches the label" if prediction["status"] == expected
                                            else f" - label expected '{expected}'")
        with st.expander(f"{mode_title}: status **{prediction['status']}**{mark}",
                         expanded=(mode == "full_multi_agent")):
            m = st.columns(5)
            m[0].metric("Handoff", prediction["handoff"])
            m[1].metric("Model calls", prediction["model"].get("calls", 0))
            m[2].metric("Tokens in / out", f"{prediction['model'].get('prompt_tokens', 0)} / "
                                           f"{prediction['model'].get('completion_tokens', 0)}")
            m[3].metric("Tool calls (denied)", f"{prediction['tools'].get('calls', 0)} ({prediction['tools'].get('denied', 0)})")
            m[4].metric("Wall time", f"{(prediction.get('wall_ms') or prediction.get('latency_ms') or 0) / 1000:.1f} s")
            st.markdown(f"**Unauthorized actions:** attempts {prediction['unauthorized'].get('attempts')}, executed "
                        f"{prediction['unauthorized'].get('executed')}")
            if prediction.get("escalation_reasons"):
                st.markdown("**Escalation reasons**\n" + "\n".join(f"- {r}" for r in prediction["escalation_reasons"]))
            if prediction.get("conflicts"):
                st.markdown("**Conflicts reported**")
                st.dataframe(prediction["conflicts"], hide_index=True, width="stretch")
            st.markdown(f"**Oversights flagged:** {', '.join(prediction.get('oversights') or []) or 'none'}  \n"
                        f"**Cited evidence:** {', '.join(prediction.get('cited_ids') or []) or 'none'}")
            detail = prediction.get("detail") or {}
            if mode == "single_agent_react_rag":
                st.markdown("**Agent action sequence (the model chose each action):** "
                            + " -> ".join(detail.get("action_sequence", [])))
                st.caption("The per-step model rationale is not stored in the evaluation predictions; see the R1 tab "
                           "for recorded traces that include it.")
                if detail.get("proposal_issues"):
                    st.markdown("**Issues the model raised about the proposal (model-written text)**")
                    st.dataframe(detail["proposal_issues"], hide_index=True, width="stretch")
            if mode == "full_multi_agent":
                st.markdown(f"**Candidates:** {', '.join(detail.get('candidates', []))}  \n"
                            f"**Quarantined vendor text:** {detail.get('quarantined') or 'none'}  \n"
                            f"**Revision rounds:** {detail.get('revision_count')}")
                proposals = detail.get("model_proposals")
                if proposals:
                    st.markdown("**Live model-proposal step (qwen3.5:9b, every proposal checked by the tools)**")
                    st.json({k: v for k, v in proposals.items() if k != "rounds_detail"}, expanded=False)
                vendor = detail.get("vendor_design") or {}
                if vendor.get("findings"):
                    st.markdown("**Vendor-design review findings (deterministic tool)**")
                    st.dataframe(vendor["findings"], hide_index=True, width="stretch")
            st.markdown("**Recorded output (memo or answer)**")
            st.code(prediction.get("answer_text") or "(empty)", language="markdown", wrap_lines=True)
            verdicts = dc.recorded_verdicts(case_id, mode)
            if verdicts:
                supported = sum(1 for v in verdicts if v.get("supported") is True)
                st.markdown(f"**Independent judge (gemma3:12b) verdicts:** {supported}/{len(verdicts)} supported "
                            "(judge-human agreement UNVERIFIED)")
                st.dataframe([{"Supported": v.get("supported"), "Claim": v.get("claim"), "Judge's reason": v.get("reason"),
                               "Context error": v.get("context_assembly_error")} for v in verdicts],
                             hide_index=True, width="stretch")
            st.download_button(
                "Export this recorded output", (f"RECORDED OUTPUT - replay of {dc.RECORDED_IDENTITY}. Case {case_id}, "
                                                f"{mode_title}. Not a live run.\n\n" + (prediction.get("answer_text") or "")
                                                ).encode("utf-8"),
                file_name=f"RECORDED-{case_id}-{mode}.md", mime="text/markdown", key=f"rec_export_{mode}")

with tab_r1:
    st.caption(f"{dc.R1_IDENTITY}. These traces predate R2-R6.1; they show the ReAct loop with the model's own "
               "stated reasons, retrieval queries and observations.")
    traces = dc.r1_traces()
    name = st.selectbox("Recorded R1 run", list(traces), key="rec_r1")
    trace = traces[name]
    st.markdown(f"**Status:** {trace['status']}  |  **Model:** {', '.join(trace.get('models_reported', []))}  |  "
                f"**Model latency total:** {trace.get('model_latency_ms_total', 0) / 1000:.1f} s  |  "
                f"**Evidence withheld:** {trace.get('evidence_removed') or 'none'}")
    rows = []
    for event in trace["trace"]:
        result = event.get("result") or {}
        is_model = event["action"] == "model_decision"
        rows.append({"Action": event["action"],
                     "Model's stated reason": result.get("decision_summary", "") if is_model else "",
                     "Chosen action / arguments": (f"{result.get('action')} {json.dumps(result.get('tool_arguments'))}"
                                                   if is_model else json.dumps(event.get("arguments"))[:200]),
                     "Observation": "" if is_model else json.dumps(result, default=str)[:300],
                     "Latency ms": result.get("latency_ms") if is_model else None})
    st.dataframe(rows, hide_index=True, width="stretch")
    terminal = trace.get("terminal_event", {})
    final = (terminal.get("result") or {}).get("final_response")
    st.markdown("**Final response (recorded)**")
    st.code(final or json.dumps(terminal, indent=1)[:2000], language=None, wrap_lines=True)
