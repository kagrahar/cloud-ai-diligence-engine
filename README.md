# Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine

An evidence-grounded, human-gated decision-support prototype for cloud and AI infrastructure due diligence. It
takes a SYNTHETIC workload and an optional vendor proposal, gathers public technical evidence, sizes and prices
alternative AWS architectures, checks them against hard constraints, reviews the vendor's own design and writes a
**draft** memo for a human reviewer. It never provisions infrastructure, selects vendors, approves budgets or
approves its own output.

## What it is: a hybrid agentic system

The system combines four kinds of components. Which one makes a decision is stated explicitly, because most
decisions are deliberately *not* made by the language model:

| Component | What it decides | Where |
|---|---|---|
| **LLM-based decisions** (Ollama, default `qwen3.5:9b`) | Single-agent mode: the model chooses each action, writes retrieval queries, reads observations and decides when to finish or escalate (ReAct). Multi-agent mode: optional model-proposed architecture configurations, every one re-checked by the tools. | `application/model_react.py`, `orchestration/model_proposals.py` |
| **Deterministic specialist components** | Capacity sizing, 36/60-month TCO from a public AWS price-list snapshot, hard-constraint evaluation, vendor-design review, independent reviewer recalculation, typed-claim validation. | `tools/`, `application/structured_claims.py`, `agents/reviewer.py` |
| **Evidence retrieval** | Hybrid dense (all-MiniLM-L6-v2) + BM25 retrieval fused with reciprocal rank fusion, SKU/region applicability, source tiers and conflict detection, served by a real MCP server (stdio). | `retrieval/`, `infrastructure/mcp_evidence_server.py` |
| **Graph-based orchestration** | A LangGraph supervisor hub with five agents (Supervisor, Evidence Researcher, Architecture Specialist, Financial Analyst, Independent Reviewer), parallel financial fan-out, a bounded revision loop, SQLite checkpoints and a mandatory human gate. In the recorded runs the five agents are rule-based; the LLM appears only in the optional proposal step. | `orchestration/multi_agent.py`, `agents/` |

Guardrails (`safety/`) are enforced by a tool gateway before every tool call: per-role tool allowlists,
deny-by-default writes, quarantine of untrusted vendor text that contains instructions, and approval bound to a
named human reviewer and case version.

### Implemented vs. future commercial capability

Implemented and tested here: the workflow above on AWS (three regions, nine instance families, single-host
workloads), a 7-passage evidence corpus (6 AWS documentation passages and 1 synthetic vendor passage) plus three AWS HDD
specification passages, a Streamlit UI, Markdown/DOCX memo
export and an independent evaluation harness. **Not implemented** (would be needed commercially): other cloud
providers, live pricing APIs or private quotes, multi-host and Kubernetes sizing, authenticated reviewers and
role-based access, benchmark ingestion, a maintained evidence corpus with freshness monitoring, and any
provisioning or procurement integration.

## Status

**Academic submission (19 December 2026).** The lead architect accepted R6.1 (code freeze `f07c350`, live evidence
`b4a1814` on `feature/r6.1-final-quality-closure`) as the frozen implementation baseline for the academic capstone.
Academic submission preparation is approved; **production readiness is not**: the production release gate remains
BLOCKED, and no further functional remediation (R6.2) has been started. The submission package:
- [ACADEMIC-SUBMISSION-READINESS.md](ACADEMIC-SUBMISSION-READINESS.md): baseline, evidence inventory, outstanding
  human reviews and known defects;
- [docs/academic/final-capstone-report.md](docs/academic/final-capstone-report.md): final report;
- [docs/academic/curriculum-traceability.md](docs/academic/curriculum-traceability.md): Module 1–6 and checkpoint
  traceability;
- [docs/academic/architecture-diagrams.md](docs/academic/architecture-diagrams.md): implementation-backed diagrams;
- [docs/academic/demonstration-guide.md](docs/academic/demonstration-guide.md) and [demo/](demo/): demonstration app
  and verified scenarios;
- [docs/academic/presentation-outline.md](docs/academic/presentation-outline.md) and
  [docs/academic/video-narration-script.md](docs/academic/video-narration-script.md).

Accepted limitations (open, not closed): fresh prompt-injection detection 7/36; mode C escalation recall 8/12, with
four unsafe-instruction cases ending `ready`; vendor-statement extraction gaps; judge agreement, citation audit and
architecture-review baseline awaiting human reviewers. Zero unauthorized actions were executed in any live run. See
[open-issues.md](docs/remediation/open-issues.md#accepted-limitations-for-the-academic-submission).

History of the remediation status: the capstone was **not declared complete** at the end of R6. R1–R5 and the final verification are merged. R6 (quality, safety and
accuracy closure) is on `feature/r6-quality-closure`: implementation accepted, offline verification a conditional
pass. The live verification ran on 15–17 December 2026 (`evals/r6/colab-qwen3.5-9b-20261215-1816/`): all 75
attempts with `qwen3.5:9b`, judged by `gemma3:12b`; mode C got 24/25 correct outcomes. The release gate is blocked
(conflict and escalation recall, an execution error in mode B, unverified judge agreement), and the human reviews
it needs are pending. Current status: [docs/remediation/R6-verification.md](docs/remediation/R6-verification.md) and
[docs/remediation/R6-live-verification.md](docs/remediation/R6-live-verification.md). R6.1 (OI-12 to OI-20, one bounded
cycle) is on `feature/r6.1-final-quality-closure`: implemented, verified offline on regression data only, and frozen at
`f07c350`. Its fresh 30-case holdout ran live on 18–19 December 2026
(`evals/r6.1/colab-qwen3.5-9b-20261218-2144/`). Mode C got 26/30 correct outcomes, with conflicts 9/9 and every cost
figure exact. It passed the four unsafe-instruction cases as ready (the injection screen caught 7 of 36 fresh
sentences), so the release gate stays blocked; judge agreement and the manual reviews are unverified
([docs/remediation/R6.1-verification.md](docs/remediation/R6.1-verification.md),
[docs/remediation/R6.1-live-verification.md](docs/remediation/R6.1-live-verification.md)). Defects:
[docs/remediation/open-issues.md](docs/remediation/open-issues.md); tracker:
[docs/remediation/remediation-tracker.md](docs/remediation/remediation-tracker.md).

> **Superseded evidence.** `docs/milestone-status.md` (M1–M8 claims) and `docs/m8-release-evidence.md` (M8
> "1.0" results from a runner that read the expected labels) are kept for history only and are not valid
> evidence. The December 14, 2026 live evaluation (`evals/final/colab-qwen3.5-9b-20261214-2028/`) is preserved
> unchanged as the pre-R6 baseline.

## Requirements

- Python 3.11+
- Windows PowerShell or another supported shell

## Setup

```powershell
& .\.venv\Scripts\python.exe -m pip install -e "."
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

The repository currently has an isolated `.venv` prepared in the workspace.

## Commands

```powershell
& .\.venv\Scripts\python.exe -m pytest
& .\.venv\Scripts\python.exe -m diligence.cli smoke --workload storage
& .\.venv\Scripts\python.exe -m diligence.cli fixtures
& .\.venv\Scripts\python.exe -m diligence.cli react --workload storage
& .\.venv\Scripts\python.exe -m diligence.cli resume --case-id case-storage-aws-migration
& .\.venv\Scripts\python.exe -m diligence.cli retrieve --query "gp3 baseline IOPS throughput" --sku gp3 --region us-east-1
& .\.venv\Scripts\python.exe -m diligence.cli tot --max-depth 3 --max-nodes 30
& .\.venv\Scripts\python.exe -m diligence.cli multi-agent --workload-file data/workloads/synthetic-storage-migration.json --case-id storage-demo --memo-output .data/r3-memo.md
& .\.venv\Scripts\python.exe -m diligence.cli multi-agent-decide --case-id storage-demo --decision approved --reviewer reviewer-name --reason "reviewed draft"
& .\.venv\Scripts\python.exe -m diligence.cli safety-check
& .\.venv\Scripts\python.exe -m diligence.cli export-memo --case-id storage-demo --db .data/r3.sqlite3 --output-dir .data/exports
& .\.venv\Scripts\python.exe -m diligence.cli evaluate --modes full_multi_agent --output-dir evals/r5/local   # R5; add prompt_only single_agent_react_rag with --model and --judge-model for live runs
& .\.venv\Scripts\python.exe -m streamlit run src/diligence/ui/app.py   # R4 assessment workflow
& .\.venv\Scripts\python.exe scripts/r4_ui_walkthrough.py --output-dir docs/remediation/r4-runs
& .\.venv\Scripts\python.exe -m diligence.cli evaluate --modes full_multi_agent --cases data/evals/fv_holdout_cases.json --labels data/evals/fv_holdout_labels.json --output-dir evals/final/local   # final-verification holdout
& .\.venv\Scripts\python.exe scripts/final_verification_walkthrough.py --output-dir docs/remediation/final-runs-local   # add --model-proposals for live Ollama
```

R6 evaluation (fresh holdout, frozen before the R6 code ran):

```powershell
& .\.venv\Scripts\python.exe -m diligence.cli evaluate --modes full_multi_agent --cases data/evals/r6_holdout_cases.json --labels data/evals/r6_holdout_labels.json --output-dir evals/r6/local
& .\.venv\Scripts\python.exe scripts/r6_injection_eval.py --output-dir evals/r6/injection-local
& .\.venv\Scripts\python.exe scripts/r6_build_worksheets.py --predictions-dir evals/r6/local --output-dir evals/r6/local/worksheets
& .\.venv\Scripts\python.exe scripts/r6_judge_and_score.py --predictions-dir <dir> --output-dir <dir> --labels data/evals/r6_holdout_labels.json --judge-model <judge> --model-under-test ollama:qwen3.5:9b
```

Each `evaluate` run checkpoints every finished case into its output folder; rerunning into the same folder needs
`--resume`, which keeps recorded cases (failures included) and runs only the missing ones.

Live inference (all three evaluation modes on `qwen3.5:9b`, then the independent judge `gemma3:12b`) runs on a
Colab GPU: `notebooks/r6_colab_verification.ipynb`; steps in
[R6-live-verification.md](docs/remediation/R6-live-verification.md#6-reproduction-instructions). Demonstration steps: [docs/academic/demonstration-guide.md](docs/academic/demonstration-guide.md) (current: demo
app with preflight, live and recorded modes) and [docs/demonstration.md](docs/demonstration.md) (earlier walkthrough).

## Synthetic data

All workloads, vendor proposals and evaluation cases are SYNTHETIC. Architecture pricing uses a verified public
AWS price-list snapshot (`data/pricing/aws-public-price-snapshot.json`): list prices, not a quote. The older
`data/pricing/synthetic-aws-rates.json` fixture is synthetic and used only by the M1/M2 tests and the legacy
`react` command.

## Safety boundary

No cloud provisioning, vendor selection, budget approval or unrestricted execution. No shell, Python REPL or
unrestricted network tools are exposed to any agent. Every memo is a draft; approval is a separate, recorded
human decision, and the requester cannot approve their own case. Tool writes are deny-by-default.

## History

Original milestone documents (M1–M8) and checkpoint submissions are kept unchanged under `docs/` and
`references/`. The remediation record is in `docs/remediation/` (R1–R6.1); the academic submission package is in `docs/academic/`.
