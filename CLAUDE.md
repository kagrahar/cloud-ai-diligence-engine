# CLAUDE.md

## Project context

This repository implements the Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine. It is an evidence-grounded research and decision-support system. It does not provision infrastructure, select vendors, approve budgets, or override compliance requirements.

## Source hierarchy

1. `CAPSTONE_IMPLEMENTATION_PLAN.md` is the implementation contract.
2. `references/Capstone Project - Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine.pdf` defines scope.
3. `references/checkpoint*.txt` define checkpoint architectural commitments.
4. Module 1–6 materials are design guidance only and are not technical evidence.

## M1 scope

- Repository and package boundaries
- Pydantic domain schemas
- SQLite state and evidence metadata storage
- Model and case/evidence port protocols
- Scripted offline model
- Three synthetic workload fixtures
- Synthetic AWS pricing fixture, conspicuously labeled
- CLI smoke test
- Unit and integration acceptance tests

## Engineering rules

- Python 3.11+
- Pydantic domain models with `extra="forbid"`
- Use `Decimal` for money and documented accounting boundaries
- Domain and application code must not import UI, SDK, vector-store, or provider implementations
- Prefer small, testable vertical slices
- Write tests alongside implementation
- Never invent live quotes, benchmarks, evidence, or test outcomes
- Synthetic or anonymized data must be explicitly labeled
- No shell, Python REPL, cloud provisioning, or unrestricted network tools
- All writes require an explicit approved tool policy

## M1 acceptance criteria

- Fresh setup creates the package environment and offline tests pass
- Invalid units are rejected
- Negative cost rates are rejected
- Missing hard constraints are rejected
- Unapproved write tools are rejected
- Three workload fixtures are available
- SQLite state and evidence records survive load/save
- Offline CLI smoke run completes

## Execution

```powershell
& .\.venv\Scripts\python.exe -m pytest
& .\.venv\Scripts\python.exe -m diligence.cli smoke --workload storage
& .\.venv\Scripts\python.exe -m diligence.cli fixtures
```

## Stop rule

Do not proceed to M2 until the lead architect approves M1 completion.
