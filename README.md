# Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine

M1 provides the repository foundation for an evidence-grounded, human-gated due diligence workflow. It currently includes typed domain schemas, SQLite state/evidence persistence, three synthetic workload fixtures, a deterministic offline model adapter, and deny-by-default tool policy.

## Requirements

- Python 3.11+
- Windows PowerShell or another supported shell

## Setup

```powershell
& .\.venv\Scripts\python.exe -m pip install -e "."
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

The repository currently has an isolated `.venv` prepared in the workspace.

## M1 commands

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

Live inference for the final verification (evaluation of all three modes plus the five end-to-end
demonstrations with `qwen3.5:9b`) runs on a Colab GPU: `notebooks/final_colab_verification.ipynb`.
See [docs/remediation/final-verification.md](docs/remediation/final-verification.md).
Known open defects are listed in [docs/remediation/open-issues.md](docs/remediation/open-issues.md).

## Synthetic data

The AWS pricing fixture in `data/pricing/synthetic-aws-rates.json` is synthetic and is not a live vendor quote. Workloads in `src/diligence/infrastructure/fixtures.py` are synthetic test cases, not recommendations.

## Safety boundary

M1 has no cloud provisioning, vendor selection, budget approval, or unrestricted execution. Human approval remains outside the automated workflow. Tool writes are deny-by-default.

## Milestone status

See [docs/milestone-status.md](docs/milestone-status.md).
