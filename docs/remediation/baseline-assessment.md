# Remediation Baseline Assessment

Assessment date: 2026-12-13

## Executed baseline

- Full suite: `80 passed in 24.25s` before R1 implementation.
- Local Ollama runtime: version 0.40.22; `qwen3:4b` available and callable.
- Live provider credentials: no OpenAI or Anthropic variables configured.

## Capability classification

| Capability | Classification | Evidence |
|---|---|---|
| M1 Pydantic/SQLite foundation | IMPLEMENTED AND VERIFIED | Domain, storage, and M1 tests |
| M2 scripted ReAct | IMPLEMENTED BUT UNVERIFIED as model-driven behavior | `src/diligence/application/react.py` static gp3 sizing/TCO sequence |
| Ollama provider | NOT IMPLEMENTED | Provider abstraction has OpenAI, Anthropic, and scripted only |
| Model-selected retrieval tools | NOT IMPLEMENTED | R1 action loop absent |
| Checkpoint 3.1 hybrid retrieval | IMPLEMENTED AND VERIFIED | Live AWS refresh, dense/BM25/RRF tests |
| Evidence-derived gp3 calculations | IMPLEMENTED AND VERIFIED | Evidence-substitution and ReAct tests |
| M4 ToT search | SIMULATED | Variant IDs drive cost/feasibility and performance increments |
| M5 multi-agent graph | PARTIAL | LangGraph graph exists, but seeded reviewer flags determine revisions |
| M6 safety guardrails | IMPLEMENTED AND VERIFIED | Policy, isolation, redaction, approval tests |
| M7 Streamlit/reporting | IMPLEMENTED AND VERIFIED | Functional export UI, but static sample areas remain |
| M8 evaluation | SIMULATED | Expected labels are used to generate predictions |

## R1 deficiencies

1. `DILIGENCE_MODEL=scripted` is the default; no Ollama branch exists.
2. `ReActEngine.run` follows a fixed gp3 sizing and TCO sequence.
3. `run_checkpoint31` uses a hardcoded query and hardcoded workload values for additional sizing.
4. Retrieval is not selected dynamically by model output.
5. Tool observations are persisted, but the model does not determine subsequent actions.
6. M8 report output is invalid for performance claims because labels generate mode predictions.

## Historical claim invalidation

Existing M8 18/18 status matches, conflict metrics, escalation recall and TCO labels are invalidated for release readiness because they are generated from expected labels rather than independent actual execution. Historical files remain preserved and must be labeled simulated.
