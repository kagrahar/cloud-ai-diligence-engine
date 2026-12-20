# Demo setup guide

How to set up and start the CloudDiligence AI demonstration on Windows, offline, without AWS credentials, paid
LLM services or a Colab session. Everything shown runs from the frozen R6.1 code (`src/` tree
`c542e8b9cb35…`, code freeze `f07c350`) or replays the saved R6.1 Colab run.

## 1. One-time setup (needs internet once)

```powershell
git clone https://github.com/kagrahar/cloud-ai-diligence-engine.git   # skip on the development laptop
cd cloud-ai-diligence-engine                              # or your existing clone
git checkout feature/academic-submission
py -3.11 -m venv .venv                                   # skip if .venv exists; Python 3.11+ (tested on 3.14.7)
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
& .\.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
```

The last line caches the embedding model (about 90 MB) in the Hugging Face cache. After that the demo needs no
network connection.

Mandatory assets (all in the repository):
- the evidence corpus `data/evidence/checkpoint31/aws-gp3-evidence.json` (7 passages);
- the price snapshot `data/pricing/aws-public-price-snapshot.json`;
- the scenarios `demo/scenarios.json`;
- the recorded R6.1 run `evals/r6.1/colab-qwen3.5-9b-20261218-2144/`.

Ollama is **not** needed. If it is installed, the sidebar shows its health. The live LLM page works only with a
pulled model, and it is not part of the 3-minute demo.

## 2. Start (single command)

```powershell
.\demo\start_demo.ps1 -Reset          # before recording: fresh demo store, re-prepare S2, S3, S4b, then start
.\demo\start_demo.ps1                 # later starts: reuse the prepared store
```

Or double-click `demo\start_demo.cmd`. Both call `demo/start_demo.py`, which:
1. sets offline variables (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`) and the demo store
   `.data/demo.sqlite3`;
2. refuses to start if the port is busy, with a clear message;
3. runs the preflight (`demo/preflight.py`) and stops if any check fails;
4. pre-executes S2, S3 and S4b (`demo/prepare_demo.py`) when the store is new or `-Reset` is given; it stops
   if any scenario check fails;
5. starts Streamlit on `http://localhost:8501` with:
   - localhost only, no usage statistics, no file watcher;
   - a minimal toolbar, light theme and 17 px base font.

Open http://localhost:8501 in the browser you will record.

Options: `-Port 8502` (if 8501 is busy), `-CheckOnly` (preflight and preparation, no server).

> **On the development laptop, port 8501 is already used** by an older Streamlit process (the plain R4 app,
> started on 12 December 2026). Either stop it, or start the demo with `-Port 8502` and open
> http://localhost:8502.

Measured start time: about 36–39 s to a healthy server when the store is already prepared (most of it is the
preflight's MCP check). With `-Reset`, add about 65 s for preparation.

## 3. What the preflight checks

| Check | What it proves |
|---|---|
| Python ≥ 3.11; package imported from this repository's `src/` | Right interpreter and code |
| Streamlit, LangGraph, MCP SDK, sentence-transformers, Pydantic, python-docx | Dependencies installed |
| Evidence corpus, price snapshot, scenarios (SHA-256 shown) | Mandatory assets present |
| Embedding model cached | Offline retrieval works |
| Knowledge base integrity | Corpus parses, has 7 passages, and is byte-identical to the committed file |
| MCP evidence server (stdio) | Starts the real MCP server process and runs one `evidence_search`; accepted passages returned |
| Assessment store writable | SQLite works |
| Runs the frozen R6.1 code | `src/` tree equals the freeze tree, with no uncommitted changes |
| Recorded live run available | All three mode prediction files present |
| LLM (Ollama) health | WARN only; live LLM is optional |

It also reports which execution modes are available. On the development laptop, all checks pass except the
LLM (WARN: `qwen3.5:9b` not installed). LIVE-DETERMINISTIC and RECORDED are available; LIVE-LLM is not.

The full deterministic multi-agent workflow runs without Ollama: `prepare_demo.py` and the live S2 button both
execute it.

## 4. Execution modes (shown in a coloured banner on every view)

| Banner | Meaning |
|---|---|
| **LIVE-DETERMINISTIC** (green) | Executed now on this laptop by the frozen five-agent graph. Rule-based agents, deterministic tools, no language model |
| **PRE-EXECUTED** (blue) | A genuine LIVE-DETERMINISTIC run executed earlier on this laptop by `prepare_demo.py`, loaded from the demo store. The banner shows when it ran, how long it took and whether its checks passed |
| **LIVE-LLM** (orange) | A language model is called now (not used in the 3-minute demo) |
| **RECORDED** (red) | Replay of the saved Colab run files. Nothing executes |

## 5. Reset before recording

```powershell
# stop the app first (Ctrl+C in its window), then:
.\demo\start_demo.ps1 -Reset
```

`-Reset` (or `demo/prepare_demo.py --reset-only`) deletes only:
- `.data/demo.sqlite3` and its journal files;
- `.data/demo-prepared.json`;
- `.data/corpus-*-withheld.json`;
- `.data/exports/demo-*`.

It refuses to delete anything outside `.data/`. The frozen evaluation evidence (`evals/`, `data/`, `docs/`) and
other stores in `.data/` (for example `.data/m2-demo.sqlite3`) are never touched.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| "Port 8501 is already in use" | `.\demo\start_demo.ps1 -Port 8502`, or stop the other app |
| Preflight FAIL on the embedding model | Run the one-time caching command in §1 with internet |
| "Could not delete the demo store" | Stop the Streamlit app (it holds the SQLite file), then reset again |
| PowerShell blocks the script | Use `demo\start_demo.cmd`, or `powershell -ExecutionPolicy Bypass -File demo\start_demo.ps1` |
| Section 2 or 3 says "Not prepared yet" | `.\demo\start_demo.ps1 -Reset` |
| Live S2 run takes more than 45 s | Use the **Fallback: show the pre-executed S2 run** button, and narrate it as pre-executed |
