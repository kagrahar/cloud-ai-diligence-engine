# Checkpoint 3.1 Demo Script

## 1. Run the automated verification

```powershell
& .\.venv\Scripts\python.exe -m pytest tests/test_checkpoint31.py -q
& .\.venv\Scripts\python.exe -m diligence.cli checkpoint31 --refresh --output docs/checkpoints/3.1
```

The `--refresh` run fetches only the three allowlisted `docs.aws.amazon.com` URLs and verifies exact baseline phrases.

## 2. Review actual OFF/ON evidence

Open:

- `docs/checkpoints/3.1/retrieval-comparison.json`
- `docs/checkpoints/3.1/retrieval-traces.json`

Show:

- Retrieval OFF: no evidence, `human_review`, no sizing approval.
- Retrieval ON: ranked AWS passages, Tier 3 rejection, 3,000 additional IOPS and 125 additional MiB/s.
- Evidence removal: primary gp3 passages removed and final status becomes `human_review`.

## 3. Run the Streamlit page

```powershell
& .\.venv\Scripts\python.exe -m streamlit run src/diligence/ui/app.py
```

Open the `Checkpoint 3.1` page, then demonstrate:

1. Workload values 6,000 IOPS and 250 MiB/s.
2. Retrieval ON with the paraphrased query.
3. Ranked passage table, source URL, section, tier and scores.
4. Accepted/rejected evidence decisions.
5. Additional IOPS and throughput calculation.
6. Toggle Retrieval OFF.
7. Enable evidence removal and observe human-review escalation.

## 4. Failure scenarios

- Correct evidence: AWS primary passage retrieved and accepted.
- Wrong gp2/io2 class: wrong-SKU rejection.
- Missing evidence: evidence removal causes abstention or bounded escalation.
- Vendor conflict: synthetic Tier 3 assumption is rejected in favor of AWS Tier 1 evidence.
- Paraphrased query: sentence-transformer retrieval returns authoritative gp3 IOPS/throughput passages.
