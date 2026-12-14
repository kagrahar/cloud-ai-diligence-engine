# Remediation Tracker

| Milestone | Status | Evidence |
|---|---|---|
| R1 - Actual Ollama ReAct | LIVE-VERIFIED ON qwen3.5:9b (run 4: 6/6 correct terminal states) - TREATED AS APPROVED (user: "proceed with next milestone"); R1 defaults kept | `R1-verification.md` sections 4.1d and 6; traces in `docs/remediation/r1-live-qwen3.5-9b-run1/` ... `-run4/` |
| R2 - Evidence-based ToT | IMPLEMENTED, VERIFIED OFFLINE ON VERIFIED PUBLIC AWS PRICES - AWAITING ARCHITECT REVIEW; Colab model-proposal step planned | `R2-verification.md`; runs in `docs/remediation/r2-search-runs/` |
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

## R2 acceptance

- Candidates are real configurations (price-list instances, evidence-limited EBS layouts, topologies).
- No arbitrary increments; status comes only from constraint results.
- 36/60-month TCO from cited public list prices; unknown costs listed, never zero.
- Hard constraints evaluated as pass/fail/unknown; unknown never scored as pass.
- Weighted scoring, stratified beam, Pareto front and cumulative budgets tested.
