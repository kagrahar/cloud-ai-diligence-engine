# Demonstration app

A thin layer over the frozen R6.1 application for the capstone demonstration. It does not change `src/`.
Full guide: [docs/academic/demonstration-guide.md](../docs/academic/demonstration-guide.md).

```powershell
.\demo\start_demo.ps1 -Reset                                    # one command: preflight, prepare, start (add -Port 8502 if 8501 is busy)

# or step by step
$env:HF_HUB_OFFLINE = "1"
& .\.venv\Scripts\python.exe demo/preflight.py                  # checks and available modes
& .\.venv\Scripts\python.exe demo/run_scenarios.py --output-dir .data/demo-verification   # verify S1-S4, K1
& .\.venv\Scripts\python.exe -m streamlit run demo/demo_app.py   # the app
```

| File | Purpose |
|---|---|
| `start_demo.ps1`, `start_demo.cmd`, `start_demo.py` | One-command start: offline environment, busy-port check, preflight, preparation, Streamlit on localhost |
| `prepare_demo.py` | Resets only the demo's own files in `.data/` and pre-executes S2, S3, S4b through the frozen graph, with a provenance manifest |
| `demo_app.py` | Streamlit entry point: Presentation as the default page, top navigation, LLM health, execution-mode banners |
| `demo_common.py` | Preflight, LLM health, scenario runner and checks, recorded-run readers |
| `preflight.py`, `run_scenarios.py` | Command-line preflight and scenario verification |
| `scenarios.json` | The SYNTHETIC demo scenarios (not an evaluation holdout) |
| `views/` | Presentation mode (four demo sections), preflight, scenarios, live single agent (LLM), recorded replay pages |
| `verification/2026-12-19-live-deterministic/` | The verification run of every scenario: run JSON, memo, summary |
| `verification/2026-12-19-demo-readiness/` | Re-verification of S2, S3, S4b after the demo changes |

Execution modes: **LIVE-DETERMINISTIC** (real graph and tools, no LLM), **LIVE / LIVE-LLM** (needs a reachable
Ollama with `qwen3.5:9b`), **PRE-EXECUTED** (a LIVE-DETERMINISTIC run made before recording and shown with its timestamp), **RECORDED**
(replay of saved Colab results; nothing executes). Each page says which. Demo readiness:
[docs/academic/demo-readiness/](../docs/academic/demo-readiness/).
