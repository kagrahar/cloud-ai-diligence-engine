# Requirements Traceability

## Remediation traceability (R1–R6.1, current)

The M1–M8 table further down records the original milestone claims; several were placeholders (see
[milestone-status.md](milestone-status.md)). This table maps each requirement to the code that now implements it
and to the evidence that verifies it. "Offline" = tests and scripted runs; "live" = recorded `qwen3.5:9b` runs.

| Requirement (spec) | Implementation | Verification | Status |
|---|---|---|---|
| R1 model-driven ReAct; no hardcoded queries | `application/model_react.py` | `tests/test_r1_*`; live runs 1–4 (`R1-verification.md`) | Verified live |
| R1/R6 typed final-response grounding (OI-06) | `application/structured_claims.py`, `model_react._finish` | `tests/test_r1_model_react.py`, `test_r1_claim_check.py` | Verified offline; live R6 and R6.1 runs (mode B: typed claims, judged faithfulness 226/228 in R6.1) |
| R2 real configurations, cited 36/60-month TCO, unknowns explicit | `orchestration/tot.py`, `tools/architecture_sizing.py`, `tools/architecture_tco.py`, `tools/constraints.py` | `tests/test_r2_*`, `r2-search-runs/` | Verified offline; live proposals recorded |
| R2/R6 profile integrity and distinct alternatives (OI-03) | `tot.profile_violation`, `model_proposals`, `architecture_specialist.select_alternatives` | `tests/test_r6_profile_integrity.py` | Verified offline |
| R3 five functional agents, MCP, guardrails, revision loop, checkpoints | `orchestration/multi_agent.py`, `agents/`, `infrastructure/mcp_evidence_server.py` | `tests/test_r3_*`, `r3-runs/` | Verified offline and live (Dec 14) |
| R3/R6 SKU-scoped conflicts (OI-04) | `agents/evidence_researcher.py` | `tests/test_r6_defect_fixes.py` | Verified offline; extraction gap OI-12 |
| R4 Streamlit workflow on the real state | `ui/app.py`, `ui/assessment_service.py` | `tests/test_r4_*`, `r4-runs/` | Verified offline |
| R5 label isolation; three modes; independent reference TCO | `evaluation/` | `tests/test_r5_evaluation.py` | Verified; live Dec 14 |
| R6 injection detection beyond fixed phrases (OI-01) | `safety/injection.py`, `safety/guardrails.py` | `tests/test_r6_injection.py`; fresh sentence set 35/36, FPR 0/30 | Verified offline; miss OI-14 |
| R6 groundedness method (OI-02) | `evaluation/groundedness.py`, `scoring.py` | `tests/test_r6_evaluation.py` | Method verified; judge `gemma3:12b` measured live (R6.1 mode C 0.975, coverage 99.3%); judge–human kappa UNVERIFIED (no human labels) |
| R6 remaining defects OI-05, 08, 09, 10, 11 | `tools/vendor_design.py`, `tools/constraints.py`, `model_proposals.py`, `reference_tco.py`, `evaluation/modes.py` | `tests/test_r6_defect_fixes.py` | Verified offline; new gaps OI-13, OI-15, OI-16 |
| R6 human-review worksheets | `evaluation/manual_artifacts.py`, `scripts/r6_build_worksheets.py` | `tests/test_r6_evaluation.py`; `manual-*.xlsx` | Rebuilt from the R6.1 live run (`r6.1-worksheets/`); human reviews pending |
| R6 strengthened release gate | `evaluation/release.py` | `tests/test_r5_evaluation.py` (release tests) | Verified offline; gate blocked |
| R6.1 fixes OI-12 to OI-20 | `retrieval/technical_claims.py`, `safety/injection.py`, `tools/vendor_design.py`, `evaluation/` | `tests/test_r61_quality_closure.py`; `R6.1-verification.md` | Frozen `f07c350`; live R6.1: OI-12, OI-13, OI-20 (B) held; OI-14 reopened; OI-21 to OI-23 new |
| R6.1 fresh frozen holdout (30 cases, 66 sentences) | `data/evals/r61_*` (commit `fa8951f`) | `R6.1-live-verification.md` | Live run `20261218-2144`: 90/90 attempts; release gate BLOCKED |
| Academic submission (curriculum traceability) | — | [academic/curriculum-traceability.md](academic/curriculum-traceability.md) | Prepared 19 December 2026 |
| R6 fresh frozen holdout (≥20 cases) | `data/evals/r6_holdout_cases.json` + separate labels (commit `5b11f51`) | `R6-verification.md` | Live run `20261215-1816` (all three modes); kept unchanged as R6 evidence |

## Original milestone traceability (M1–M8, historical)

| Requirement | Source | M1 implementation | Verification |
|---|---|---|---|
| Typed workload requirements | Implementation plan section 5 | `WorkloadRequirements` and `MeasuredValue` | Unit and missing constraint tests |
| Typed evidence and claims | Implementation plan section 5 | `EvidenceRecord`, `Claim` | Evidence round-trip test |
| Typed candidates/TCO/review/approval | Implementation plan section 5 | Domain schemas | Pydantic validation tests |
| Durable case state | M1/M2 foundation | SQLite store | State round-trip test |
| ReAct observe-act-observe loop | M2, Checkpoint 2.1 | `ReActEngine` | Trace action sequence test |
| GP3 sizing and storage TCO | M2 | Typed sizing/TCO tools | Independent decimal reference test |
| Bounded retries and timeout | M2 | Execution limits | Budget and timeout tests |
| Durable pause/resume | M2 | SQLite state/action traces | Pause/resume CLI verification |
| Hybrid retrieval | M3, Checkpoint 3.1 | BM25 + TF-IDF cosine + RRF | Retrieval ranking test |
| Exact SKU/region filtering | M3 | Retriever applicability filter | Wrong-SKU test |
| Source freshness | M3 | Effective-date cutoff | Stale evidence test |
| Conflict/missing evidence escalation | M3 | Arbitration rules | Conflict and missing tests |
| Bounded breadth-wise ToT | M4, Checkpoint 4.1 | Stratified beam search | Node/depth/hard-pruning tests |
| Weighted critic and Pareto analysis | M4 | Deterministic score and dominance rules | Tie/Pareto/no-feasible tests |
| Search timeout/cost bounds | M4 | Execution limits and incomplete status | Deadline/cost tests |
| Exactly five logical agents | M5, Checkpoint 5.1 | Typed role contracts | Role contract test |
| LangGraph fan-out/fan-in | M5 | `StateGraph` orchestration | Graph trace and fanout/fanin tests |
| Independent review revision cap | M5 | Reviewer loop | Revision and escalation tests |
| Mandatory human gate | M5 | Human-gate terminal state | Human bypass test |
| MCP evidence lookup | M5 | Scoped typed evidence adapter | MCP lookup test |
| Prompt-injection and secret redaction | M6, Checkpoint 6.1 | Safety guardrails | Adversarial input tests |
| Streamlit case and human-review experience | M7 | Draft memo UI | Browser runbook and export tests |
| Markdown and DOCX export | M7 | Reporting exporters | Markdown/DOCX tests |
| Draft-only release and scoped approval | M7 | Release gate | Evidence and case-version tests |
| 18 labeled M8 cases with tuning/holdout split | M8 | Synthetic JSON dataset | Dataset integrity tests |
| Prompt/single-agent/multi-agent comparison | M8 | Deterministic evaluation runner | Runner and release tests |
| Fail-closed release gate | M8 | Required-target blocker | Release gate test |
| Source allowlist and stale evidence | M6 | Source and snapshot validators | Source/staleness tests |
| Per-role least privilege | M6 | Role tool allowlist | Role authorization test |
| Human escalation and forged approval | M6 | Guardrail decisions and approval binding | Escalation/approval tests |
| Cross-case isolation | M6 | Case ID identity check | Isolation test |
| Offline scripted model | M1 acceptance | Scripted model adapter | CLI smoke test |
| Three synthetic workloads | M1 acceptance | Infrastructure fixtures | Fixture test |
| Synthetic priced data | M1 acceptance | JSON pricing fixture | Fixture labeling and test review |
| Deny unapproved writes | M1 safety gate | Tool policy | Policy test |
| Architecture and ADR evidence | M1 acceptance | Architecture doc and ADRs | Repository review |

## Known source gaps

- Module 1–6 course materials were not present in the workspace when this table was first written. They have since been
  reviewed; the course-level mapping is in [academic/curriculum-traceability.md](academic/curriculum-traceability.md).
- The proposal and checkpoint text files were copied from the parent workspace into `references/`; the proposal PDF is retained there.
