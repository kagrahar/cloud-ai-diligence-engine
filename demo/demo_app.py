"""CloudDiligence AI - capstone demonstration app (Streamlit multipage wrapper).

    .\\demo\\start_demo.ps1                      # recommended: preflight, prepare, then this app
    .\\.venv\\Scripts\\python.exe -m streamlit run demo/demo_app.py

Pages:
- Presentation              four recording sections: vendor claim (live), architecture and cost (pre-executed),
                            safety and escalation (pre-executed), recorded LLM evaluation (replay)
- Live assessment           the frozen R6.1 Streamlit workflow (src/diligence/ui/app.py), unchanged
- Demo scenarios            every verified demo input (+ the known failure), started on the live graph
- Live single agent (LLM)   the R1 ReAct agent: the model chooses every action (needs Ollama)
- Recorded runs (replay)    the saved Colab qwen3.5:9b run 20261218-2144 and R1 traces; nothing executes
- Preflight & LLM health    readiness checks and which execution modes this machine supports

Every page states its execution mode: LIVE-DETERMINISTIC, PRE-EXECUTED, LIVE-LLM or RECORDED.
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
st.set_page_config(page_title="CloudDiligence AI - capstone demo", layout="wide", initial_sidebar_state="collapsed")

# Recording readability: tighter top padding, larger table text. Styling only; no content is changed.
st.markdown("""<style>
.block-container {padding-top: 2.6rem; padding-bottom: 1rem; max-width: 1840px;}
[data-testid="stMetricValue"] {font-size: 1.6rem;}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {line-height: 1.45;}
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=15, show_spinner=False)
def _health(url: str, model: str) -> dict:
    return dc.ollama_health(url, model)


pages = {
    "presentation": st.Page(str(HERE / "views" / "presentation.py"), title="Presentation", default=True),
    "live": st.Page(str(dc.ROOT / "src" / "diligence" / "ui" / "app.py"), title="Live assessment",
                    url_path="live"),
    "scenarios": st.Page(str(HERE / "views" / "scenarios.py"), title="Demo scenarios"),
    "single": st.Page(str(HERE / "views" / "single_agent.py"), title="Live single agent (LLM)"),
    "recorded": st.Page(str(HERE / "views" / "recorded.py"), title="Recorded runs"),
    "preflight": st.Page(str(HERE / "views" / "preflight.py"), title="Preflight & LLM health"),
}
st.session_state["_demo_pages"] = pages

with st.sidebar:
    st.markdown("## CloudDiligence AI\nCapstone demonstration")
    st.markdown("### LLM endpoint")
    url = st.text_input("Ollama URL", dc.DEFAULT_OLLAMA_URL, key="demo_llm_url")
    model = st.text_input("Model", dc.DEFAULT_MODEL, key="demo_llm_model")
health = _health(st.session_state.get("demo_llm_url", dc.DEFAULT_OLLAMA_URL),
                 st.session_state.get("demo_llm_model", dc.DEFAULT_MODEL))
with st.sidebar:
    if health["state"] == "ready":
        st.success(f"LLM ready: {model}\n\n{health['detail']}")
    elif health["state"] == "model_missing":
        st.warning(f"LLM server up, model missing\n\n{health['detail']}")
    else:
        st.error(f"LLM unavailable\n\n{health['detail']}")
    st.caption("LIVE-LLM features need a ready LLM. LIVE-DETERMINISTIC, PRE-EXECUTED and RECORDED views work "
               "without one.")

page = st.navigation(list(pages.values()), position="top")

llm_chip = {"ready": "LLM ready", "model_missing": "LLM model not installed"}.get(health["state"], "LLM unavailable")


def live_page_banner() -> tuple[str, str]:
    case_id = st.session_state.get("case_id")
    entry = dc.prepared_entry_for_case(case_id)
    if entry:
        return "PRE-EXECUTED", (f"Case `{case_id}` is a genuine run of the frozen graph executed on this machine on "
                                f"{entry['started_utc'][:16].replace('T', ' ')} UTC and loaded from the demo store. New runs started on "
                                "this page execute now (LIVE-DETERMINISTIC).")
    if case_id:
        return "LIVE-DETERMINISTIC", (f"Case `{case_id}` was executed on this machine by the frozen five-agent graph "
                                      "(rule-based agents, deterministic tools, no language model unless "
                                      "'Add model-proposed candidates' is on, which is LIVE-LLM).")
    return "LIVE-DETERMINISTIC", ("Assessments started here run now on the frozen five-agent graph; no language "
                                  "model is called unless 'Add model-proposed candidates' is on (LIVE-LLM).")


BANNERS = {
    "Presentation": None,  # each section shows its own mode
    "Live assessment": live_page_banner,
    "Demo scenarios": lambda: ("LIVE-DETERMINISTIC", "Scenarios run now on the frozen five-agent graph; no language "
                                                     "model is called unless model proposals are turned on."),
    "Live single agent (LLM)": lambda: ("LIVE-LLM", "The language model chooses every action on this page."),
    "Recorded runs": lambda: ("RECORDED", "A replay of saved results. Nothing on this page executes and no model is "
                                          "called now."),
    "Preflight & LLM health": lambda: ("CHECKS", "Readiness checks run now on this machine."),
}
banner = BANNERS.get(page.title)
if banner:
    mode, text = banner()
    st.markdown(dc.mode_badge_html(mode, f"{text} &nbsp;|&nbsp; {llm_chip}"), unsafe_allow_html=True)
page.run()
