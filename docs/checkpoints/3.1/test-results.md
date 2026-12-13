# Checkpoint 3.1 Automated Test Results

## Focused verification

Command:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests/test_checkpoint31.py -q
```

Actual result:

```text
11 passed in 14.15s
```

The integration marker is registered in `pyproject.toml`.

## Live source refresh

The focused test and CLI refresh executed the allowlisted AWS URLs. The generated comparison records:

```json
{
  "verified": {
    "https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html": true,
    "https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html": true,
    "https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html": true
  }
}
```

## Measured retrieval

- Recall@5 on the three labeled local queries: 1.0
- Embedding model: `all-MiniLM-L6-v2`
- Metric: cosine similarity
- Dense limit: 5
- BM25 limit: 5
- Final passed limit: 5
- Fusion: reciprocal rank fusion

- Citation support: 1.0

The full project suite is 74 passed in 23.19s.

These are small checkpoint-specific measurements, not production guarantees or the proposed final evaluation targets.
