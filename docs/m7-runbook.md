# M7 Runbook

## Run tests

```powershell
& .\.venv\Scripts\python.exe -m pytest
```

## Export a draft memo

```powershell
& .\.venv\Scripts\python.exe -m diligence.cli export-memo --output-dir .data/m7
```

Outputs remain labeled DRAFT and do not represent approval.

## Start the Streamlit UI

```powershell
& .\.venv\Scripts\python.exe -m streamlit run src/diligence/ui/app.py
```

Open the local URL printed by Streamlit. The page uses synthetic workload and evidence labels. It does not provide vendor selection, budget approval, or provisioning actions.
