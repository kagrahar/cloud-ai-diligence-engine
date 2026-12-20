# Demonstration app

A thin layer over the frozen R6.1 application for the capstone demonstration. It does not change `src/`.
Full guide: [docs/academic/demonstration-guide.md](../docs/academic/demonstration-guide.md).

```powershell
$env:HF_HUB_OFFLINE = "1"
& .\.venv\Scripts\python.exe demo/preflight.py                  # checks and available modes
& .\.venv\Scripts\python.exe demo/run_scenarios.py --output-dir .data/demo-verification   # verify S1-S4, K1
& .\.venv\Scripts\python.exe -m streamlit run demo/demo_app.py   # the app
```

| File | Purpose |
|---|---|
| `demo_app.py` | Streamlit entry point: navigation, LLM health sidebar, execution-mode banners |
| `demo_common.py` | Preflight, LLM health, scenario runner and checks, recorded-run readers |
| `preflight.py`, `run_scenarios.py` | Command-line preflight and scenario verification |
| `scenarios.json` | The SYNTHETIC demo scenarios (not an evaluation holdout) |
| `views/` | Preflight, scenarios, live single agent (LLM), recorded replay pages |
| `verification/2026-12-19-live-deterministic/` | The verification run of every scenario: run JSON, memo, summary |

Execution modes: **LIVE-DETERMINISTIC** (real graph and tools, no LLM), **LIVE / LIVE-LLM** (needs a reachable
Ollama with `qwen3.5:9b`), **RECORDED** (replay of saved Colab results; nothing executes). Each page says which.
