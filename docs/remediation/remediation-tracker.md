# Remediation Tracker

| Milestone | Status | Evidence |
|---|---|---|
| R1 - Actual Ollama ReAct | LIVE-VERIFIED ON qwen3.5:9b (run 4: 6/6 correct terminal states) - TREATED AS APPROVED (user: "proceed with next milestone"); R1 defaults kept | `R1-verification.md` sections 4.1d and 6; traces in `docs/remediation/r1-live-qwen3.5-9b-run1/` ... `-run4/` |
| R2 - Evidence-based ToT | IMPLEMENTED ON VERIFIED PUBLIC AWS PRICES; model-proposal step live-run on qwen3.5:9b (0 of 14 evaluated proposals improved the search); architect-decision recommendations implemented (budget basis, upfront limit, commitment label, budget lower bound, GPU memory scope, evidence work list) - APPROVED, MERGED (PR #13, #14) | `R2-verification.md`; `docs/remediation/r2-search-runs/`, `docs/remediation/r2-model-qwen3.5-9b/` |
| R3 - Functional five-agent orchestration | IMPLEMENTED AND VERIFIED OFFLINE: five functional agents, supervisor-hub LangGraph with parallel financial fan-out, real MCP evidence server (stdio), gateway guardrails on every tool call, independent reviewer with targeted revision loop (cap 2), SQLite checkpoints with resume, human gate and versioned revision - AWAITING ARCHITECT REVIEW | `R3-verification.md`; `docs/remediation/r3-runs/` |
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
- Budget basis explicit (monthly/term x amortized/cash), upfront-cash limit, commitment-dependency label, valid budget lower-bound pruning, explicit GPU memory scope, classified evidence work list for conditional candidates.

## R3 acceptance

- Five agents with functional responsibilities; role tool sets enforced by the gateway.
- Evidence Researcher uses the Checkpoint 3.1 hybrid retriever through a real MCP server (official SDK, stdio); applicability, quarantine, missing parameters and numeric conflicts.
- Architecture Specialist returns real R2 candidates; Financial Analyst runs per-candidate capacity and TCO in parallel; fan-in merges real records.
- Independent Reviewer recalculates line items from its own rate lookups and checks capacity, constraints, evidence support, branch records and memo.
- Bounded revision loop reruns only the affected components (cap 2), then escalates.
- Guardrails checked before every tool call; denials recorded.
- SQLite checkpoints after every step; interrupted runs resume; human decisions scoped to case version; changed requirements create a new version.
