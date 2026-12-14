# M7 Runbook

## Run tests

```powershell
& .\.venv\Scripts\python.exe -m pytest
```

## Export the memo of an assessment

```powershell
& .\.venv\Scripts\python.exe -m diligence.cli export-memo --case-id <case> --db .data/r3.sqlite3 --output-dir .data/exports
```

Since R4 the export is the memo of a stored assessment run, labelled with the run's status
(DRAFT, ESCALATED, INCOMPLETE, HUMAN-REVIEWED, SUPERSEDED) and the release-gate result. It never
represents a vendor, budget or provisioning approval.

## Start the Streamlit UI

```powershell
& .\.venv\Scripts\python.exe -m streamlit run src/diligence/ui/app.py
```

Open the local URL printed by Streamlit. The page uses synthetic workload and evidence labels. It does not provide vendor selection, budget approval, or provisioning actions.
