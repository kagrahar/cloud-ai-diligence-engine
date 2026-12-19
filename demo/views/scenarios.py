"""Demo scenarios page: start a verified scenario on the live five-agent graph, then open it in the live app."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import time

import streamlit as st

import demo_common as dc
from diligence.ui import assessment_service as svc

st.title("Demo scenarios")
data = dc.load_scenarios()
st.caption(data["label"])

verification = sorted((dc.ROOT / "demo" / "verification").glob("*/summary.json"))
latest = json.loads(verification[-1].read_text(encoding="utf-8")) if verification else None
if latest:
    st.caption(f"Pre-recording verification: {verification[-1].parent.name} - {latest['execution_mode']}, "
               f"commit {str(latest.get('git_commit'))[:10]}, all checks passed: {latest['all_checks_passed']}")

with st.sidebar:
    st.markdown("### Scenario run options")
    proposals = st.toggle("Model proposals (LIVE-LLM, needs Ollama)", value=False, key="sc_proposals")
    transport = st.radio("MCP evidence server", ("stdio", "memory"), key="sc_transport")

for scenario in data["scenarios"]:
    known = scenario.get("known_failure", False)
    with st.container(border=True):
        st.subheader(f"{scenario['id']}. {scenario['title']}" + ("  (known failure)" if known else ""))
        st.markdown(scenario["purpose"])
        left, right = st.columns([3, 2])
        with left:
            st.markdown("**Vendor proposal text**")
            st.code(scenario["vendor_proposal"] or "(none)", language=None, wrap_lines=True)
            overrides = scenario["workload"].get("overrides", {})
            st.markdown(f"**Workload:** `{scenario['workload'].get('file') or scenario['workload'].get('fixture')}`"
                        + (f" with {json.dumps(overrides)}" if overrides else "")
                        + (f"; options {json.dumps(scenario['options'])}" if scenario.get("options") else ""))
        with right:
            st.markdown("**What to point out**")
            st.markdown("\n".join(f"- {point}" for point in scenario["talking_points"]))
        if latest and scenario["id"] in latest["scenarios"]:
            record = latest["scenarios"][scenario["id"]]
            with st.expander(f"Verified before recording: {'PASS' if record['checks_passed'] else 'FAIL'}, "
                             f"status {record['result']['status']}, {record['seconds']} s"):
                st.dataframe(record["checks"], hide_index=True, width="stretch")
        if st.button(f"Run {scenario['id']} now and open it", key=f"run_{scenario['id']}", type="primary"):
            suffix = datetime.now().strftime("-%H%M%S")
            try:
                job = dc.start_scenario(scenario, dc.DEMO_DB, case_suffix=suffix, transport=transport,
                                        model_proposals=proposals,
                                        ollama_model=st.session_state.get("demo_llm_model", dc.DEFAULT_MODEL),
                                        ollama_url=st.session_state.get("demo_llm_url", dc.DEFAULT_OLLAMA_URL))
            except Exception as error:  # noqa: BLE001
                st.error(f"Not started: {error}")
                st.stop()
            with st.status(f"{scenario['id']}: five-agent assessment of {job.case_id} running", expanded=True) as box:
                log = st.empty()
                while job.running:
                    run = job.latest()
                    if run is not None:
                        log.dataframe(svc.event_rows(run), hide_index=True, width="stretch")
                    time.sleep(0.5)
                job.thread.join()
                if job.error:
                    box.update(label=f"Stopped: {job.error}", state="error")
                    st.stop()
                run = job.result or job.latest()
                results = dc.check_scenario(scenario, run)
                box.update(label=f"Finished: {run.status} in {time.monotonic() - job.started:.1f} s; "
                                 f"{sum(r['passed'] for r in results)}/{len(results)} scenario checks", state="complete")
            st.dataframe(results, hide_index=True, width="stretch")
            st.session_state["case_id"] = job.case_id  # the live app's store defaults to DILIGENCE_UI_DB = DEMO_DB
            st.switch_page(st.session_state["_demo_pages"]["live"])
