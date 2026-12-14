# M8 Evaluation Runbook

> **Superseded by R5.** The M8 runner copied `expected_escalation` and `expected_conflict` into its
> predictions, so `evals/m8_actual_results.json` (18/18 for every mode) is invalid. The `evaluate-m8`
> command has been removed. See `docs/remediation/R5-verification.md` and run
> `python -m diligence.cli evaluate`. The text below is kept for history.


## Run the offline suite

```powershell
& .\.venv\Scripts\python.exe -m pytest
& .\.venv\Scripts\python.exe -m diligence.cli evaluate-m8 --cases data/evals/m8_labeled_cases.json --output evals/m8_actual_results.json
```

## Dataset

- 18 synthetic cases
- 5 tuning cases
- 13 holdout cases
- Covers valid workloads, hidden egress, GPU memory, bandwidth, stale rates, SKU mismatch, benchmark conditions, conflicts, missing evidence, invalid units, budget, sovereignty/DR, injection, tool outage, and review bypass.

## Interpretation

The actual 18/18 status matches are deterministic evaluation labels, not production accuracy. The release gate remains blocked until live groundedness, Ragas/citation audit, independent TCO baselines, and manual review evidence are measured.

No claim of production readiness is made.
