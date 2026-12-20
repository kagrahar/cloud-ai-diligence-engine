"""CloudDiligence AI - capstone demonstration app (Streamlit multipage wrapper).

    .\\.venv\\Scripts\\python.exe -m streamlit run demo/demo_app.py

Pages:
- Preflight & LLM health    readiness checks and which execution modes this machine supports
- Demo scenarios            the four verified demo inputs (+ the known failure), started on the live graph
- Live assessment           the frozen R6.1 Streamlit workflow (src/diligence/ui/app.py), unchanged
- Live single agent (LLM)   the R1 ReAct agent: the model chooses every action (needs Ollama)
- Recorded runs (replay)    the saved Colab qwen3.5:9b run 20261218-2144 and R1 traces; nothing executes

Every page states its execution mode: LIVE-DETERMINISTIC, LIVE-LLM or RECORDED.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys

import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import demo_common as dc  # noqa: E402

os.environ.setdefault("DILIGENCE_UI_DB", dc.DEMO_DB)  # the live app and the scenarios share one store
st.set_page_config(page_title="CloudDiligence AI - capstone demo", layout="wide")


@st.cache_data(ttl=15, show_spinner=False)
def _health(url: str, model: str) -> dict:
    return dc.ollama_health(url, model)


pages = {
    "preflight": st.Page(str(HERE / "views" / "preflight.py"), title="Preflight & LLM health", default=True),
    "scenarios": st.Page(str(HERE / "views" / "scenarios.py"), title="Demo scenarios"),
    "live": st.Page(str(dc.ROOT / "src" / "diligence" / "ui" / "app.py"), title="Live assessment (five agents)",
                    url_path="live"),
    "single": st.Page(str(HERE / "views" / "single_agent.py"), title="Live single agent (LLM decides)"),
    "recorded": st.Page(str(HERE / "views" / "recorded.py"), title="Recorded runs (replay)"),
}
st.session_state["_demo_pages"] = pages

with st.sidebar:
    st.markdown("### LLM endpoint")
    url = st.text_input("Ollama URL", dc.DEFAULT_OLLAMA_URL, key="demo_llm_url")
    model = st.text_input("Model", dc.DEFAULT_MODEL, key="demo_llm_model")
    health = _health(url, model)
    if health["state"] == "ready":
        st.success(f"LLM ready: {model}\n\n{health['detail']}")
    elif health["state"] == "model_missing":
        st.warning(f"LLM server up, model missing\n\n{health['detail']}")
    else:
        st.error(f"LLM unavailable\n\n{health['detail']}")
    st.caption("LIVE-LLM features need a ready LLM. LIVE-DETERMINISTIC and RECORDED pages work without one.")

page = st.navigation(list(pages.values()))
MODE_BANNERS = {
    "Preflight & LLM health": ("info", "Checks run now on this machine."),
    "Demo scenarios": ("info", "LIVE-DETERMINISTIC: scenarios run now on the frozen five-agent graph; the agents are "
                               "rule-based and no language model is called (unless you turn on model proposals)."),
    "Live assessment (five agents)": ("info", "LIVE: executes now on this machine. LIVE-DETERMINISTIC unless "
                                              "'Add model-proposed candidates (Ollama)' is on, then the model-proposal "
                                              "step is LIVE-LLM. Every number comes from deterministic tools."),
    "Live single agent (LLM decides)": ("warning", "LIVE-LLM: the language model chooses every action on this page."),
    "Recorded runs (replay)": ("error", "RECORDED: a replay of saved results. Nothing on this page executes and no "
                                        "model is called now."),
}
kind, text = MODE_BANNERS.get(page.title, ("info", ""))
if text:
    getattr(st, kind)(f"**Execution mode** - {text}")
page.run()
