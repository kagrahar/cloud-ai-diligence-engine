"""Preflight & LLM health page."""

from __future__ import annotations

import streamlit as st

import demo_common as dc

st.title("Preflight and LLM health")
st.caption("Is this machine ready to demonstrate, and in which execution modes? Workloads are SYNTHETIC; nothing "
           "here approves, purchases or provisions anything.")

url = st.session_state.get("demo_llm_url", dc.DEFAULT_OLLAMA_URL)
model = st.session_state.get("demo_llm_model", dc.DEFAULT_MODEL)
deep = st.checkbox("Also run scenario S1 end to end through the real graph (about 20-60 s)", key="pf_deep")
if st.button("Run preflight", type="primary", key="pf_run") or "pf_checks" not in st.session_state:
    with st.spinner("Checking ..."):
        st.session_state["pf_checks"] = dc.preflight(url, model, deep=deep)
checks = st.session_state["pf_checks"]

st.dataframe([{"Status": c.status, "Check": c.name, "Detail": c.detail, "Needed for": c.needed_for}
              for c in checks], hide_index=True, width="stretch")
modes = dc.available_modes(checks)
cols = st.columns(3)
explain = {"LIVE-DETERMINISTIC": "five-agent graph now, rule-based agents, no LLM",
           "LIVE-LLM": "a model is called now through Ollama",
           "RECORDED": "replay of the saved Colab qwen3.5:9b run"}
for col, (mode, ok) in zip(cols, modes.items()):
    col.metric(mode, "available" if ok else "not available", explain[mode], delta_color="off")

st.subheader("LLM test generation")
st.caption(f"One tiny real generation with {model} at {url}. On a CPU-only machine a 9B model can take minutes; on a "
           "Colab T4 the recorded run averaged about 30-70 s per assessment.")
if st.button("Run test generation", key="pf_gen"):
    with st.spinner("Generating ..."):
        st.session_state["pf_gen_result"] = dc.ollama_test_generation(url, model)
if "pf_gen_result" in st.session_state:
    st.json(st.session_state["pf_gen_result"])

with st.expander("Frozen baseline and recorded evidence"):
    st.markdown(f"- Code freeze: `{dc.FREEZE_COMMIT}` (src tree `{dc.FREEZE_SRC_TREE}`)\n"
                f"- Recorded live run: {dc.RECORDED_IDENTITY}\n"
                f"- Recorded R1 traces: {dc.R1_IDENTITY}\n"
                "- Demo scenarios are not an evaluation holdout and are excluded from every metric.")
