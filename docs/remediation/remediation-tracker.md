# Remediation Tracker

| Milestone | Status | Evidence |
|---|---|---|
| R1 - Actual Ollama ReAct | LIVE-VERIFIED ON qwen3.5:9b (run 4: 6/6 correct terminal states) - AWAITING ARCHITECT REVIEW | `R1-verification.md` sections 4.1d and 6; traces in `docs/remediation/r1-live-qwen3.5-9b-run1/` ... `-run4/` |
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
