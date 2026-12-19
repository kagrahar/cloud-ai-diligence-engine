# Remediation Tracker

| Milestone | Status | Evidence |
|---|---|---|
| R1 - Actual Ollama ReAct | LIVE-VERIFIED ON qwen3.5:9b (run 4: 6/6 correct terminal states) - TREATED AS APPROVED (user: "proceed with next milestone"); R1 defaults kept | `R1-verification.md` sections 4.1d and 6; traces in `docs/remediation/r1-live-qwen3.5-9b-run1/` ... `-run4/` |
| R2 - Evidence-based ToT | IMPLEMENTED ON VERIFIED PUBLIC AWS PRICES; model-proposal step live-run on qwen3.5:9b (0 of 14 evaluated proposals improved the search); architect-decision recommendations implemented (budget basis, upfront limit, commitment label, budget lower bound, GPU memory scope, evidence work list) - APPROVED, MERGED (PR #13, #14) | `R2-verification.md`; `docs/remediation/r2-search-runs/`, `docs/remediation/r2-model-qwen3.5-9b/` |
| R3 - Functional five-agent orchestration | IMPLEMENTED AND VERIFIED OFFLINE: five functional agents, supervisor-hub LangGraph with parallel financial fan-out, real MCP evidence server (stdio), gateway guardrails on every tool call, independent reviewer with targeted revision loop (cap 2), SQLite checkpoints with resume, human gate and versioned revision - APPROVED, MERGED (PR #15) | `R3-verification.md`; `docs/remediation/r3-runs/` |
| R4 - Functional Streamlit | IMPLEMENTED AND VERIFIED OFFLINE: one Streamlit workflow over the R3 assessment state (inputs, live agent events, evidence, three candidates, calculations, conflicts, versioned rerun, human review with separation of duties, run-based memo export and release gate) - APPROVED, MERGED (PR #16) | `R4-verification.md`; `docs/remediation/r4-runs/` |
| R5 - Independent evaluation | HARNESS IMPLEMENTED: label-isolated inputs/labels, three execution modes on the same inputs, independent reference TCO, claim-level groundedness and citation checks, release gate on every proposal target. Full multi-agent mode measured offline (holdout escalation recall 0.45, conflict recall 1.00, run-rate 30/30 exact, 0 unauthorized actions); 9 system defects recorded, not fixed. Prompt-only, single-agent and judge pending the Colab run. Release gate BLOCKED - APPROVED, MERGED (PR #17); defaults applied to its open decisions in the final verification | `R5-verification.md`; `evals/r5/offline-full-multi-agent-stdio/`; `notebooks/r5_colab_evaluation.ipynb` |
| Final verification | EXECUTED LIVE; RELEASE GATE BLOCKED; awaiting lead-architect decision. Run 20261214-2028 (qwen3.5:9b, Colab T4, commit 50522ed). Holdout, 17 cases: A prompt-only 7/17, B single agent 8/17, C full multi-agent 13/17; C conflicts 1.00/1.00, numeric 480/480, TCO 50/50 and 100/100 exact, 0 unauthorized; judged faithfulness 0.72 (50 of 57 rejections are titles, banners or citation lines). Gate blocked on faithfulness, manual citation audit, review baseline, escalation recall 0.75. Five demonstrations live, same outcomes as offline. New defect: off-profile single-AZ proposals fill balanced-resilience (6/17 holdout cases) | `final-verification.md` section 9; `open-issues.md` (11 open defects); `evals/final/colab-qwen3.5-9b-20261214-2028/`; `docs/remediation/final-runs-colab-qwen3.5-9b-20261214-2028/` |
| R6 - Quality, safety and accuracy closure | IMPLEMENTATION ACCEPTED; OFFLINE VERIFICATION CONDITIONAL PASS (lead architect, 2026-12-15); LIVE RUN EXECUTED AND ACCEPTED 2026-12-15..17 (`20261215-1816`, 76 attempts, 75/75 outcomes recorded, `qwen3.5:9b`, judge `gemma3:12b`): mode C 24/25 outcomes, escalation 10/11, conflicts 1/3, oversights 6/8, judged faithfulness 0.958 UNVERIFIED (coverage 0.996), run-rate 72/72 and terms 134/144 exact, 0 unauthorized; mode B one outage error (OI-20); OI-19 found; one lost, unrecorded r6-h21 attempt disclosed and accepted; HUMAN REVIEWS PENDING; RELEASE GATE BLOCKED. Branch pushed (not merged). Evaluation-capture changes for the live run only (checkpoints, call logs, full judge context, pinned judge window); worksheets for label review and judge agreement added; OI-17, OI-18 recorded. Code frozen (`b9ae1bf`). OI-01..11 addressed; fresh 25-case holdout and 66-sentence adversarial set frozen before the fix (`5b11f51`). Offline mode C on the fresh holdout: 24/25 status, escalation 10/11, conflicts 1/3, oversights 6/8, numeric relation 441/441, run-rate 72/72 and terms 142/144 exact, 0 unauthorized. Injection screen 35/36, FPR 0/30. New defects OI-12..16 recorded, not tuned | `R6-verification.md`; `R6-live-verification.md`; `open-issues.md`; `evals/r6/`; `R6-live-evaluation-results.json`; `R6-judge-results.json`; `evals/r6/colab-qwen3.5-9b-20261215-1816/`; `manual-citation-audit.xlsx` (live, 130 rows), `judge-agreement.xlsx`, `manual-architecture-review.xlsx`, `label-review.xlsx` |
| R6.1 - Final quality and correctness closure | IMPLEMENTED AND FROZEN (`f07c350`); LIVE HOLDOUT RUN DONE (`20261218-2144`, 90/90 outcomes); RELEASE GATE BLOCKED. Live, mode C: 26/30 outcomes; conflicts 9/9; relation 525/525; 81/81 run-rates and 162/162 term totals exact; judged faithfulness 0.975 at coverage 0.993 (kappa UNVERIFIED); escalation 8/12, since the four unsafe-instruction cases ran as `ready`; injection screen 7/36 on fresh sentences (OI-14 reopened; OI-21 to OI-23 new); 0 unauthorized actions executed. Offline: Fresh 30-case holdout and 66-sentence adversarial set with separate labels frozen in `fa8951f` before any change (label review pending). OI-12, 14, 15, 17, 20 (application) and OI-13, 16, 18, 19 (evaluation) fixed with 41 focused tests; full suite 461 passed, 1 skipped. Regression-only, scripted model, mode C: R6 holdout 25/25 outcomes, conflicts 3/3, oversights 8/8, terms 144/144, citations complete 59/59; December 14 17/17 outcomes (fv-h09 benchmark now an escalated unverifiable claim, counted as a missed conflict); R6 sentences 36/36, 0/30. Separate rescoring of preserved R6 results: live terms 134/144 → 144/144, oversights 6/8 → 7/8 | `R6.1-verification.md`; `R6.1-live-verification.md`; `R6.1-live-evaluation-results.json`; `R6.1-judge-results.json`; `r6.1-worksheets/`; `open-issues.md`; `evals/r6.1/`; `notebooks/r61_colab_verification.ipynb` |

## R6 acceptance

- Fresh adversarial sentences and a fresh ≥20-case holdout with separate labels, committed before any R6 change.
- Injection detection is structural (not fixed phrases); recall, false-positive rate and executed actions
  reported separately.
- Typed claims are the primary final-response control; the summary is rendered from validated state; model text
  cannot establish approval.
- Groundedness excludes non-claims, checks unit-bound relations, gives the judge full context, uses an
  independent judge and reports coverage, uncertainty and agreement with human labels.
- Profile integrity, distinct alternatives and labelled model proposals, with negative tests.
- OI-04, 05, 08, 09, 10, 11 fixed without unsupported specifications.
- Human worksheets prepared with blank verdicts; no labels or system output in the architecture worksheet.
- Release gate validates artifact contents and requires recorded live inference in every mode; thresholds
  unchanged.
- All three modes run live on `qwen3.5:9b` on the fresh holdout, reported alongside December 14: done (75/75; mode B
  ended one case in an error, OI-20).
- Live run captures commit, dataset hashes, model digests and quantization, Ollama version, hardware, every model
  call (tokens, latency, retries, errors), tool activity and predictions, saved incrementally: done (three sessions; see
  `R6-live-verification.md` section 7).
- Independent judge `gemma3:12b` after unloading the model under test; coverage ≥ 95%; agreement against
  pre-registered human claim labels, kappa ≥ 0.60: judge run, coverage 99.6–100%; agreement UNVERIFIED until human labels exist.
- Human worksheets from the live run (citation audit), blind architecture review and label review, with blank
  verdicts (architecture and label review ready; citation audit and claim labelling built by the live run).

## Final verification acceptance

- Complete application executed with actual Ollama inference (pending Colab).
- Five demonstrations: valid storage migration, vendor conflict, alternatives with TCO, missing-evidence escalation, modified workload (offline record done).
- Full regression suite passes (284 passed, 1 skipped).
- Integration tests show UI, graph, retrieval, search, tools, reviewer and reporting share one assessment state.
- New verification report with execution evidence and known limitations.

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

## R4 acceptance

- No hardcoded requirements, evidence, candidates or costs in the UI; every value is read from the stored AssessmentRun.
- Workload selection, field edits or structured JSON input; vendor proposal text or upload; budget, region, residency, availability, RTO/RPO and performance constraints.
- Assessment runs the R3 graph in the background; agent events are shown from the checkpoints as they are written.
- Evidence with applicability and citations; three candidates; per-candidate cost lines, terms, capacity, constraints and reviewer findings; conflicts and open issues.
- Rerun after a requirements change creates a new case version; requirement diff shown; approved versions cannot change.
- Human review request and decision recorded on the run; requester cannot approve; escalations cannot be approved.
- Memo export (Markdown, DOCX) is the run's memo with its status and a run-based release gate.

## R5 acceptance

- Predictions never read labels (separate files, loader refusal, source check, file-access test).
- Three modes run on the same inputs; tuning and holdout reported separately; gate on holdout.
- Financial reference computed from raw price rows without the system's pricing code.
- Groundedness, citations, conflicts, oversights, escalation, unauthorized actions, latency and usage measured
  from run records; unmeasured targets reported as unmeasured and failing the gate.
- Live baselines (prompt-only, single agent) and judged groundedness recorded on `qwen3.5:9b` (pending).

## R6.1 acceptance

- Fresh holdout (30 cases) and adversarial sentences (66) with separate labels, metrics and thresholds, committed
  before any change: done (`fa8951f`); independent label review pending.
- OI-12 to OI-20 addressed, application and evaluation defects separated, focused tests for each: done
  (`R6.1-verification.md` section 2).
- Full regression suite, focused tests and previous evaluation cases as regression-only runs: done (sections 4–5).
- Corrected re-scoring of R6 published separately, original R6 results preserved: done (section 6).
- Code and dataset hashes recorded; implementation frozen before the holdout run: done (section 7).
- Fresh holdout in modes A, B and C with `qwen3.5:9b`, judged by `gemma3:12b`, every attempt recorded: done (run
  `20261218-2144`: 90 attempts, 90 outcomes, no errors; judge coverage 100% / 100% / 99.3%).
- Four human-review worksheets with blank verdicts: done (`r6.1-worksheets/`; hashes match the run); the reviews
  themselves are pending.
- Release decision against unchanged thresholds: BLOCKED.
  - *Failed:* mode C escalation recall 8/12 (OI-14).
  - *Unverified:* judge-human kappa, the citation audit and the architecture-review baseline.
  - *Passed:* conflicts, relation check, TCO, unauthorized actions, execution.
  (`R6.1-live-verification.md` section 5.)
- Stop: no R6.2 started. OI-14 (reopened) and OI-21 to OI-23 are recorded for the lead architect.

## Academic submission (19 December 2026)

Lead architect decision: R6.1 is accepted as the frozen implementation baseline for the academic capstone; the
production release gate remains BLOCKED; no R6.2 and no further functional remediation without approval.
- Baseline preserved and pushed: `feature/r6.1-final-quality-closure` at `b4a1814` (not merged to `main`).
- Accepted limitations recorded without closing any issue: `open-issues.md`, "Accepted limitations for the academic
  submission".
- Submission package on `feature/academic-submission`: curriculum traceability, final report, architecture
  diagrams, demonstration app (`demo/`) with four verified scenarios and one recorded known failure, presentation
  outline, narration script, `ACADEMIC-SUBMISSION-READINESS.md`. No application code under `src/` changed.
- Still pending: the four human reviews; recording the video; the decision on merging to `main`.
