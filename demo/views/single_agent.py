"""Live single agent page: the R1 ReAct loop, where the language model chooses every action (LIVE-LLM)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time

import streamlit as st

import demo_common as dc

st.title("Live single agent: the model decides (ReAct)")
st.markdown(
    "The language model reads the workload, chooses the next action (`retrieve_evidence`, `calculate_sizing`, "
    "`escalate`, `finish`), writes its own retrieval queries and reads each observation. The engine only validates "
    "and executes the chosen action with deterministic tools. This is the code path of evaluation mode B, with the "
    "same limits (8 decisions, 6 tool calls). Its final text is rendered from validated typed claims and starts with "
    "a DRAFT notice; it cannot approve anything.")

url = st.session_state.get("demo_llm_url", dc.DEFAULT_OLLAMA_URL)
model = st.session_state.get("demo_llm_model", dc.DEFAULT_MODEL)
health = dc.ollama_health(url, model)
if health["state"] != "ready":
    st.error(f"No ready LLM at {url}: {health['detail']}. This page needs one. Use the Recorded runs page for the "
             "saved qwen3.5:9b traces, or see docs/academic/demonstration-guide.md for local and Colab options.")
    st.stop()
st.success(f"LLM ready: {health['detail']}")
if model != dc.EVALUATED_MODEL:
    st.warning(f"{model} is not the evaluated model ({dc.EVALUATED_MODEL}); results here are not comparable with the "
               "recorded evaluation.")

with st.form("single_agent"):
    c1, c2, c3 = st.columns(3)
    workload = c1.selectbox("Workload (SYNTHETIC)", ("storage", "gpu", "regional-dr"), key="sa_workload")
    iops = c2.text_input("Override sustained IOPS (optional)", "", key="sa_iops")
    mibs = c3.text_input("Override throughput MiB/s (optional)", "", key="sa_mibs")
    removed = st.multiselect("Withhold evidence passages (test condition)",
                             [c["chunk_id"] for c in json.loads(dc.CORPUS.read_text(encoding="utf-8"))], key="sa_removed")
    proposal = st.text_area("Vendor proposal text (optional, untrusted; screened by the guardrail)", "", key="sa_proposal")
    go = st.form_submit_button("Run the model-driven agent now", type="primary")

if go:
    from diligence.application.react import ExecutionLimits, ReActEngine
    from diligence.infrastructure.fixtures import state_for_requirements, workload_by_id
    from diligence.infrastructure.model_adapters import ConfiguredModelAdapter
    from diligence.infrastructure.sqlite_store import SQLiteStore
    from diligence.retrieval.checkpoint31 import Checkpoint31Retriever

    os.environ.update({"DILIGENCE_MODEL": "ollama", "OLLAMA_MODEL": model, "OLLAMA_BASE_URL": url})
    requirements = workload_by_id(workload)
    overrides = {}
    if iops.strip():
        overrides["iops"] = {"value": iops.strip(), "unit": "IOPS"}
    if mibs.strip():
        overrides["throughput_mib_s"] = {"value": mibs.strip(), "unit": "MiB/s"}
    if overrides:
        requirements = type(requirements).model_validate({**requirements.model_dump(mode="json"), **overrides})
    state = state_for_requirements(requirements, case_id=f"demo-r1-{workload}-{int(time.time())}")
    started = time.monotonic()
    with st.spinner(f"{model} is deciding each step (each decision is one real model call) ..."):
        result = ReActEngine(SQLiteStore(Path(tempfile.mkdtemp()) / "demo-r1.sqlite3")).run_model_driven(
            state, retriever=Checkpoint31Retriever(str(dc.CORPUS)), model_adapter=ConfiguredModelAdapter(),
            limits=ExecutionLimits(max_steps=8, max_tool_calls=6, max_seconds=1800, max_invalid_decisions=2),
            evidence_removed=tuple(removed), documents=(proposal,) if proposal.strip() else ())
    st.session_state["sa_result"] = {"result": result, "seconds": time.monotonic() - started, "model": model,
                                     "digest": health.get("digest"), "url": url}

if "sa_result" in st.session_state:
    saved = st.session_state["sa_result"]
    result = saved["result"]
    decisions = [e for e in result.trace if e.action == "model_decision"]
    st.subheader(f"Result: {result.status}")
    m = st.columns(4)
    m[0].metric("Model calls", len(decisions))
    m[1].metric("Wall time", f"{saved['seconds']:.0f} s")
    m[2].metric("Prompt / completion tokens",
                f"{sum(int(e.result.get('prompt_tokens') or 0) for e in decisions)} / "
                f"{sum(int(e.result.get('completion_tokens') or 0) for e in decisions)}")
    m[3].metric("Model", saved["model"], f"digest {str(saved['digest'])[:12]}", delta_color="off")
    rows = []
    for event in result.trace:
        res = event.result if isinstance(event.result, dict) else {}
        rows.append({
            "Action": event.action,
            "Model's stated reason (decision_summary)": res.get("decision_summary", "") if event.action == "model_decision" else "",
            "Chosen action / arguments": (f"{res.get('action')} {json.dumps(res.get('tool_arguments'))}"
                                          if event.action == "model_decision" else json.dumps(event.arguments)[:200]),
            "Observation": ("" if event.action == "model_decision" else json.dumps(res, default=str)[:300]),
            "Latency ms": res.get("latency_ms") if event.action == "model_decision" else None})
    st.subheader("Execution trace (every row is recorded state)")
    st.dataframe(rows, hide_index=True, width="stretch")
    terminal = result.trace[-1]
    st.subheader("Final response")
    text = terminal.result.get("final_response") if isinstance(terminal.result, dict) else None
    st.code(text or json.dumps(terminal.arguments, indent=1), language=None, wrap_lines=True)
    payload = {"label": "LIVE-LLM single-agent run on a SYNTHETIC workload (demo, not an evaluation result)",
               "model": saved["model"], "digest": saved["digest"], "ollama_url": saved["url"], "status": result.status,
               "trace": [{"action": e.action, "rationale": e.rationale, "arguments": e.arguments, "result": e.result}
                         for e in result.trace]}
    st.download_button("Export this trace (JSON)", json.dumps(payload, indent=1, default=str).encode("utf-8"),
                       file_name="demo-single-agent-trace.json", mime="application/json", key="sa_export")
