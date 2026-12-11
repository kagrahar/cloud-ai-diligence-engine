# Milestone Status

## M1 - Foundation and Synthetic Data

Status: Implemented; acceptance tests executed successfully.

### Completed

- Repository and package structure
- Pydantic domain schemas for workloads, evidence, claims, candidates, TCO, review decisions, human approval, and assessment state
- SQLite state and evidence metadata storage
- Application protocols for stores and model adapters
- Deterministic scripted model adapter
- Three synthetic workload fixtures:
  - storage-intensive AWS migration
  - GPU inference
  - regional/DR with conflicting requirements
- Conspicuously labeled synthetic AWS pricing fixture
- Deny-by-default M1 tool policy
- Architecture, requirements traceability, and ADR documents
- CLI fixture listing and offline smoke command
- pytest acceptance suite

### Changed files

Key paths: `CLAUDE.md`, `README.md`, `pyproject.toml`, `src/diligence/`, `data/pricing/`, `tests/`, `docs/`, `scripts/`, and `references/`.

### Commands and actual results

```text
pytest tests/test_m1_acceptance.py -q
8 passed in 2.00s
```

SQLite and Pydantic acceptance tests passed in the selected workspace `.venv`.

Final validation executed in this turn:

- Editable package install: passed
- CLI fixtures: passed, with 3 workload fixtures listed
- CLI smoke: passed, `M1 offline smoke: PASS`
- Full pytest suite: `8 passed in 1.37s`

### Acceptance criteria

- Fresh setup: passed via editable package install
- Invalid units: passed
- Negative rates: passed
- Missing hard constraints: passed
- Unapproved write tools: passed
- Synthetic workloads: passed
- Durable SQLite state/evidence: passed
- Offline smoke: passed

### Architectural decisions

- ADR-0001: Clean Architecture boundaries and typed Pydantic domain schemas
- ADR-0002: Deny-by-default tool policy

### Known limitations and risks

- Module 1–6 course materials were not found in the workspace and could not be inspected.
- The proposal PDF and checkpoint text files were available; the proposal was copied under `references/`.
- M1 does not implement LangGraph, LangChain, CrewAI, RAG, MCP, TCO calculations, or the UI.
- The synthetic AWS rates are not vendor evidence and must not be used for decisions.
- A live integration or benchmark claim has not been made.

### M2 readiness

M1 is ready for lead architect review: setup, smoke commands, and acceptance tests have passed. M2 must not start without explicit approval.
