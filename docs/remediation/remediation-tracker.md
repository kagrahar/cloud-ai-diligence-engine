# Remediation Tracker

| Milestone | Status | Evidence |
|---|---|---|
| R1 - Actual Ollama ReAct | LIVE-VERIFIED ON qwen3.5:9b - AWAITING ARCHITECT REVIEW (compliance check live-verified in runs 2-3; run-3 hedge false-positive fixes pending live confirmation) | `R1-verification.md`; traces in `docs/remediation/r1-live-qwen3.5-9b-run1/`, `-run2/`, `-run3/` |
| R2 - Evidence-based ToT | NOT STARTED | Requires R1 approval |
| R3 - Functional five-agent orchestration | NOT STARTED | Requires R2 approval |
| R4 - Functional Streamlit | NOT STARTED | Requires R3 approval |
| R5 - Independent evaluation | NOT STARTED | Requires R4 approval |

## R1 acceptance

- Real Ollama inference succeeds.
- Model dynamically chooses permitted actions and queries.
- Retrieval observations affect subsequent actions.
- Calculation inputs come from validated evidence and requirements.
- Missing/conflicting evidence escalates.
- Offline tests continue to pass.
