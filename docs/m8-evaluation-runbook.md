# M8 Evaluation Runbook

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
