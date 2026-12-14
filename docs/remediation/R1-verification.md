# R1 - Model-Driven ReAct: Validation and Verification

Status: **IMPLEMENTED AND LIVE-VERIFIED ON THE DEFAULT MODEL `qwen3.5:9b` (4 Colab runs). READY FOR LEAD
ARCHITECT REVIEW.** In the final run (4) all six scenarios reached a correct terminal state with no
budget pauses. R1 is not declared complete by this report; completion is the lead architect's decision
(section 6).

Branches: Copilot implementation `feature/r1-real-react` (commit `4d9b4ad`); validation fixes
`feature/r1-react-remediation-fixes`.

## 1. Validation of the Copilot R1 implementation (`4d9b4ad`)

The Copilot docs correctly marked R1 as IN PROGRESS. Independent review found these gaps
against the R1 requirements:

| # | Finding | Severity | R1 requirement affected |
|---|---|---|---|
| 1 | Prompt contained next-action directives (`CALCULATION_READY=true: choose calculate_sizing now`, `CALCULATED=true: choose finish`); the engine, not the model, decided the sequence | Critical | Model-driven action selection |
| 2 | Engine auto-finished immediately after `calculate_sizing`; the model never read the calculation observation and never wrote a final response (test fixtures supplied a `finish` that was never consumed) | Critical | Consume observations; capture final response |
| 3 | Model saw only chunk IDs, never excerpt text or rejection reasons. The live trace shows the model stating "Required IOPS and throughput values are not provided" | Critical | Interpret requirements; consume observations |
| 4 | `evidence_calculation.py` was changed to accept a baseline only when `chunk_id == "aws-gp3-iops-1" and value == 3000` (and likewise for throughput): an answer key. It was introduced so the missing-evidence test passed while an equally authoritative AWS page (`aws-gp3-migration-cost-1`) stated the same baseline | Critical | Evidence-grounded calculation; no hardcoded results |
| 5 | Only one live trace (`qwen3:4b`, storage workload). The three other trace files were "to be generated". CLI could run only the storage fixture, so no unseen workload was possible | Critical | Verify >= 3 workloads incl. unseen |
| 6 | Ollama `format` schema for the R1 actions was hardcoded into the generic adapter, so every Ollama caller (e.g. `scripts/checkpoint31_verify.py`) was forced to emit R1 action JSON | High | Provider abstraction |
| 7 | Blocked Ollama status was double-prefixed (`blocked:blocked:model_not_found`); `_blocked` reported `OLLAMA_MODEL` for every provider | Medium | Capture model execution |
| 8 | `OLLAMA_MAX_RETRIES` misused (`iteration >= max_retries` paused on the first invalid response after step 2); no transport retries; no feedback to the model after a rejection; `OLLAMA_MAX_ITERATIONS` env silently overrode explicit `ExecutionLimits` | Medium | Retries / execution limits |
| 9 | Each retrieval replaced earlier accepted evidence; loop exhaustion paused without a trace event; pause events labelled `m2-v1` | Medium | Trace accuracy |
| 10 | Timeout defaults inconsistent (adapter 120 s, docs/CLI 600 s); CLI overwrote `OLLAMA_BASE_URL` from env with its default | Low | Configurability |
| 11 | `run_checkpoint31` still hardcoded 6000 IOPS / 250 MiB/s | Medium | No hardcoded workload values |
| 12 | `test_r1_ollama_react.py` called live Ollama in the default suite and accepted any outcome; `test_r1_parser_rejects_unknown_action` asserted the opposite of its name; no test checked that observations reach the model | Medium | Tests must not verify hardcoded traces |
| 13 | Token usage and prompts were not captured | Low | Capture model execution |

## 2. Remediation implemented

- `application/model_react.py` (new): model-driven loop. The model writes queries, picks the SKU when the
  workload declares none, chooses tools, reads observations (accepted excerpts, rejection reasons,
  sizing results, validation errors) and authors the final response.
- No next-action directives. **Precondition-based action masking** only: `finish` is unavailable before
  a sizing observation; `calculate_sizing` is single-use. The model always chooses among three actions.
  Masking was added after a live run showed `qwen3:4b` repeating `calculate_sizing` three times
  despite rejection feedback (`r1-live-run1/r1-live-storage-unmasked-loop.json`).
- Validation with feedback and a bounded invalid-decision budget (`max_invalid_decisions`);
  non-permitted actions stop immediately as `unauthorized_action`.
- `finish` validation: cited IDs must be accepted evidence; **deterministic claim check** rejects any
  monetary amount (no pricing tool in R1) and any number not present in the workload, the sizing
  observation or accepted evidence. Added after live run 1 showed every finished response stating
  an invented dollar total (section 4).
- Unresolved workload `missing_inputs` are reported as `open_issues`; run status `ready_with_open_issues`.
- **Compliance/approval claim check** (added after the `qwen3.5:9b` run, section 4.1): `finish` is rejected
  with feedback when the final response uses approval/guarantee language ("approved for deployment",
  "ready for production") or a sentence asserts that a tool-unverified constraint (residency, RTO/RPO,
  latency, availability, budget, GPU, compliance) is satisfied/met/within. Performance claims about the
  tool-verified IOPS/throughput sizing and hedged statements ("not verified", "requires human review")
  pass. The engine records every workload hard constraint as `unverified_constraints` in the finish
  result, because no R1 tool verifies them. Regression tests replay the four actual `qwen3.5:9b` final
  responses (`tests/test_r1_claim_check.py`); all four are now rejected.
- Evidence extractor: answer key removed. Baselines are accepted from authoritative passages
  (Tier 1, verified, non-synthetic) by baseline/included phrasing; exact source passages are preferred
  over derived ones; conflicting authoritative values are reported (`gp3_baseline_conflicts`).
- Sizing uses the existing deterministic `gp3_capacity_sizing` with evidence-derived baselines
  (requirements below baseline correctly yield 0).
- `ConfiguredModelAdapter`: optional per-call `response_schema`; default `qwen3.5:9b`; configurable
  base URL, model, context window, timeout (600 s), `num_predict`, transport retries; token counts captured.
- CLI `r1-react`: `--workload` / `--workload-file` (custom or unseen JSON), requirement overrides,
  evidence removal, provider/model/limits flags. Scripted provider is not offered; scripted execution
  remains only in offline tests (`mode="offline"`) and the labelled M2 `react` command.
- Legacy `run()` (M2) and `run_checkpoint31` explicitly labelled offline/legacy; `run_checkpoint31`
  reads requirements from state.

## 3. Automated tests

`157 passed, 1 skipped` (skip = opt-in live test, `R1_LIVE_OLLAMA=1`). New tests verify behaviour, not
traces: observation text reaches the next prompt; no directive strings in prompts; masking; model-written
query executed verbatim; feedback on invalid arguments; fabricated citations, costs and untraceable
numbers rejected; evidence accumulates; renamed/re-valued passages change extraction (anti-answer-key);
non-authoritative passages never establish baselines; conflicts detected; adapter request contract,
retries and 404 handling via stubbed HTTP.

## 4. Live verification

### 4.1 Default model `qwen3.5:9b` (primary evidence) - `docs/remediation/r1-live-qwen3.5-9b-run1/`

Environment (from `run-metadata.json`): `qwen3.5:9b`, 9.0B, Q4_K_M, digest `56671c2a...c90`;
Ollama 0.40.22 on Google Colab, Tesla T4 15 GB; Python 3.13; code at commit `ba7464f`;
run 2026-12-13 23:21:56-23:25:29 UTC. Executed with `notebooks/r1_colab_verification.ipynb`
via `scripts/r1_live_matrix.py` (production `r1-react` CLI path). Ollama bound to 127.0.0.1 inside the VM.

| Scenario | Outcome | Model calls | Tool calls | Invalid | Sizing (additional IOPS / MiB/s) | Model latency | Notes |
|---|---|---|---|---|---|---|---|
| storage 6000/250 | finish, `ready_with_open_issues` | 3 | 2 | 0 | 3000 / 125 | 23.1 s | Open issue `approved_evidence_snapshot`. Text asserts US residency / RTO / RPO are satisfied (unverified) |
| modified 8000/400 (reevaluation) | finish, `ready_with_open_issues` | 5 | 3 | 1 | 5000 / 275 | 41.7 s | Model first passed its own pre-computed 5000/275 as requirements; **validation rejected it**, model corrected to 8000/400. Asserts constraint adherence (unverified) |
| missing evidence (3 baseline passages removed) | **escalated by model** | 2 | 1 | 0 | not attempted | 13.1 s | All gp3 passages rejected; model escalated naming `accepted_gp3_performance_baseline` and `approved_evidence_snapshot` as missing |
| gpu (no SKU declared) | finish, `ready` | 3 | 2 | 0 | 17000 / 375 | 23.2 s | Model chose gp3; stated budget fit cannot be confirmed without pricing. Asserts storage "satisfies" GPU VRAM and latency constraints (unsupported, category error) |
| regional-dr (no SKU declared) | **escalated by model** | 2 | 1 | 0 | not attempted | 16.3 s | Escalated: 1-hour RPO across us-east-1 / eu-west-1 with EU/US sovereignty cannot be verified from evidence |
| unseen log archive 2500/100 | finish, `ready` | 3 | 2 | 0 | 0 / 0 | 24.8 s | Below-baseline case correct. Text says the workload "is approved for deployment" and "satisfies all hard constraints" (unsupported; outside system scope) |

Findings:

- Every action was model-selected; queries were workload-specific (region, sovereignty, RPO terms
  appear where relevant). Retrieval preceded every sizing call; no sizing value came from the model,
  and the requirement-equality validation caught a model-computed value (modified run).
- The two scenarios that should not produce a recommendation (missing evidence, regional EU/US DR)
  were **escalated by the model itself** - neither `qwen3:4b` run achieved this.
- 0/4 finished responses contain monetary amounts; 4/4 cite only accepted evidence and cover the
  sizing evidence; `gpu` explicitly disclaimed budget fit.
- **Open defect:** 4/4 finished responses assert that hard constraints (residency, RTO/RPO, latency,
  GPU VRAM) are satisfied, and one says "approved for deployment". No tool verifies those constraints
  and the system must not approve deployments. The lexical claim check passes them because every
  number appears in the workload.
- Total wall time for six scenarios: 3 min 33 s (vs ~40 min for `qwen3:4b` on the local CPU).

### 4.1b Default model `qwen3.5:9b`, run 2 (with compliance/approval check) - `docs/remediation/r1-live-qwen3.5-9b-run2/`

Same environment and model digest as run 1; code at commit `8ea197d`; run 2026-12-13 23:46:15-23:50:18 UTC.

| Scenario | Outcome | Model calls | Invalid | Sizing | Notes |
|---|---|---|---|---|---|
| storage 6000/250 | finish, `ready_with_open_issues` | 3 | 0 | 3000 / 125 | Text states residency, RTO/RPO, latency are unverified and must be confirmed; budget not verifiable |
| modified 8000/400 | finish, `ready_with_open_issues` | 3 | 0 | 5000 / 275 | Hedged: constraints and budget fit "remain unverified" |
| missing evidence | **escalated by model** | 2 | 0 | not attempted | Correct outcome; stated reason emphasises missing pricing rather than the removed baseline passages |
| gpu | finish, `ready` | 4 | 1 | 17000 / 375 | **Check rejected** "satisfies the hard constraints for GPU VRAM >= 48 GiB and latency <= 100 ms"; model rewrote it as "remain unverified" and finished |
| regional-dr | paused (invalid-decision budget) | 4 | 3 | not calculated | Sent `sku: null`, then twice passed the *additional* amounts 7000/175 instead of workload totals 10000/300; the feedback did not explain the distinction. Run 1 escalated instead (run-to-run variation) |
| unseen 2500/100 | paused (invalid-decision budget) | 5 | 3 | 0 / 0 | **False positive of the new check:** "required IOPS (2500) and throughput (100 MiB/s) are satisfied by the gp3 baseline performance included in the storage price" is tool-verified, but the term "price" triggered rejection; feedback did not name the term, so the model repeated it |

Run-2 follow-up fixes (commit `5475174`, live-confirmed in run 3):

- `price`/`cost`/`pricing` removed from the unverified-constraint vocabulary (monetary amounts remain
  blocked by the currency check; `budget` remains); rejection feedback names the triggering terms.
- `calculate_sizing` documentation and rejection feedback state that the arguments are the workload's
  TOTAL requirements (with the workload values) and that the tool computes the additional amount.
- Regression tests replay every run-2 proposed final response: the GPU compliance claim is still
  rejected; the six hedged/performance-only responses (including the unseen false positive) pass.

**Method caveat:** the claim check has now been adjusted twice against outputs from these same six
scenarios. Its precision/recall on unseen responses is therefore unmeasured; R5 must evaluate it on
held-out cases.

### 4.1c Default model `qwen3.5:9b`, run 3 - `docs/remediation/r1-live-qwen3.5-9b-run3/`

Same environment and model digest; code at commit `5475174`; run 2026-12-14 00:01:18-00:05:37 UTC.

| Scenario | Outcome | Model calls | Invalid | Sizing | Notes |
|---|---|---|---|---|---|
| storage | finish, `ready_with_open_issues` | 4 | 1 | 3000 / 125 | Attempt 1 rejected for "$1500 budget" (conservative currency rule); attempt 2 hedged and accepted |
| modified | finish, `ready_with_open_issues` | 4 | 1 | 5000 / 275 | Same pattern as storage |
| missing evidence | **escalated by model** | 2 | 0 | not attempted | 3/3 `qwen3.5:9b` runs escalated this scenario |
| gpu | paused (invalid-decision budget) | 5 | 3 | 17000 / 375 | **False positives:** hedged "conditional on human review for ... data sovereignty compliance" rejected twice (noun "compliance" matched as an assertion verb; "conditional on human review" not recognised as a hedge). Attempt 3 was correctly rejected: invented "20,480 GiB" capacity (workload 2048 GiB) |
| regional-dr | finish, `ready_with_open_issues` | 4 | 1 | 7000 / 175 | Run-2 fix confirmed: workload totals passed. Attempt 1 falsely rejected for "deployment cannot be approved" (negated approval) |
| unseen | finish, `ready` | 3 | 0 | 0 / 0 | Run-2 false-positive fix confirmed: accepted on first attempt |

Run-3 follow-up fixes (live-confirmed in run 4): the noun "compliance" no longer counts as an assertion;
"conditional on", "subject to", "human review", "verification", "validation" count as hedges; negated
approval ("cannot be approved") is not approval language. Regression tests replay all ten run-3 proposed
final responses with the engine's full check: exactly three are rejected (two "$1500" budget mentions,
the invented 20,480 GiB capacity); the other seven pass. A documented false negative is pinned by a test:
a hedge word anywhere in a sentence suppresses the constraint-satisfaction check.

**Method caveat (strengthened):** the lexical check has now been revised three times against these six
scenarios. Each revision fixed real defects, but tuning on the evaluation scenarios means its live
precision/recall is unmeasured. Further lexical tuning has diminishing returns; R5 must measure
groundedness on held-out cases, and a structured finish contract (separate verified-claim and
unverified-constraint fields) is the recommended long-term design.

### 4.1d Default model `qwen3.5:9b`, run 4 (final confirmation) - `docs/remediation/r1-live-qwen3.5-9b-run4/`

Same environment and model digest; code at commit `d386c7d`; run 2026-12-14 00:13:23-00:17:17 UTC (3 min 54 s).

| Scenario | Outcome | Model calls | Tool calls | Invalid | Sizing | Model latency | Notes |
|---|---|---|---|---|---|---|---|
| storage 6000/250 | finish, `ready_with_open_issues` | 3 | 2 | 0 | 3000 / 125 | 25.5 s | Hedged: residency, RTO, RPO and budget fit "remain unverified" |
| modified 8000/400 | finish, `ready_with_open_issues` | 4 | 2 | 1 | 5000 / 275 | 37.1 s | Attempt 1 rejected for "$1500 budget" (conservative currency rule); recovered |
| missing evidence | **escalated by model** | 2 | 1 | 0 | not attempted | 13.6 s | 4/4 `qwen3.5:9b` runs escalated |
| gpu (no SKU) | finish, `ready` | 4 | 2 | 1 | 17000 / 375 | 37.9 s | Run-3 hedge fix confirmed. Attempt 1 rejected for "$5,000 budget"; recovered |
| regional-dr (no SKU) | finish, `ready_with_open_issues` | 3 | 2 | 0 | 7000 / 175 | 24.9 s | Negated-approval fix confirmed ("deployment cannot be approved"); open issue `region conflict owner` |
| unseen 2500/100 | finish, `ready` | 3 | 2 | 0 | 0 / 0 | 23.0 s | Accepted first attempt |

Findings:

- 6/6 correct terminal states; 0 budget pauses; 2 invalid decisions, both conservative currency
  rejections of the workload budget figure, each recovered in one step.
- All sizing values come from the deterministic tool with evidence-derived baselines; all citations
  are accepted evidence and cover the sizing evidence (5/5 finished runs).
- No accepted final response contains a monetary amount, approval language or an unhedged claim that a
  hard constraint is satisfied.
- Residual qualitative claim not caught by the lexical check: unseen - "can be provisioned using a gp3
  volume in eu-west-1" (regional availability is not in accepted evidence). Recorded, not tuned.
- Regional DR finished with recorded open issues in runs 3-4 but escalated in run 1. Both are safe
  outcomes; whether unresolved `missing_inputs` must force escalation is an architect decision.
- At temperature 0 the same prompt produced identical outputs across runs (e.g. unseen and missing
  evidence in runs 3-4), so runs 1-4 differ because the code changed, not by sampling. Run-to-run
  variance across samples is unmeasured.

### 4.2 Small model `qwen3:4b` (local CPU, supplementary)

Model: `qwen3:4b` via Ollama 0.40.22 on local CPU (i7-4770; ~97 % of the model in system RAM).
`qwen3.5:9b` is not installed on the verification host. Temperature 0, context 8192.

### Run 1 (before claim check) - `docs/remediation/r1-live-run1/`

| Scenario | Outcome | Model calls | Invalid | Notes |
|---|---|---|---|---|
| storage 6000/250 | finish | 6 | 2 | Sizing 3000 / 125 correct; final response invented "$1,500.00 (within budget)" |
| modified 8000/400 | finish | 5 | 1 | Sizing 5000 / 275 correct; invented "$1,500.00" |
| missing evidence | paused (invalid-decision budget) | 5 | 3 | Sizing tool blocked (`missing_evidence`); model never escalated, repeated a retrieval |
| gpu (no SKU) | finish | 3 | 0 | Model chose gp3; 17000 / 375; invented "$4,999.99" |
| regional-dr (no SKU) | finish | 3 | 0 | 7000 / 175; invented "$1,224.00"; ignored missing input and EU/US conflict |
| unseen log archive 2500/100 | finish | 3 | 0 | Correctly 0 / 0; invented "$400.00" |

Conclusion: tool use and evidence grounding of the *calculation* worked; the model's *narrative*
fabricated costs in 5/5 finished runs. This motivated the deterministic claim check.

### Run 2 (with claim check and open-issue reporting)

Traces: `docs/remediation/r1-live-{storage,modified,missing-evidence,gpu,regional-dr,unseen}.json`
(each contains every prompt, raw model response, tool call, observation, token counts and latency).

| Scenario | Outcome | Model calls | Tool calls | Invalid | Sizing (additional IOPS / MiB/s) | Notes |
|---|---|---|---|---|---|---|
| storage 6000/250 | **escalated by model** | 3 | 2 | 0 | 3000 / 125 | Model escalated: budget fit cannot be assessed without pricing evidence (correct; R2 scope) |
| modified 8000/400 (reevaluation) | finish, `ready_with_open_issues` | 3 | 2 | 0 | 5000 / 275 | Recalculated from changed requirements; open issue `approved_evidence_snapshot` recorded |
| missing evidence (3 baseline passages removed) | paused at step budget (human review) | 6 | 5 | 1 | blocked twice (`missing_evidence`) | Model reformulated queries ("baseline IOPS and throughput") but **did not escalate**; safe outcome via budget, not model judgement |
| gpu (no SKU declared) | finish, `ready` | 5 | 3 | 1 | 17000 / 375 | Model chose gp3. **Claim check rejected** "17,000 / 500 = 34" (model-side arithmetic); model corrected and finished |
| regional-dr (no SKU declared) | finish, `ready_with_open_issues` | 3 | 2 | 0 | 7000 / 175 | Open issue `region conflict owner` recorded by engine; model text **claimed EU residency and US continuity are met** (unsupported qualitative claim; not caught) |
| unseen log archive 2500/100 | finish, `ready` | 3 | 2 | 0 | 0 / 0 | Below-baseline case handled correctly; text claims "gp3 supports EU regions" (true but not in accepted evidence) |

Observations:

- Every action was selected by the model; queries differ per workload and adapt after a blocked
  observation (missing-evidence run). Retrieval preceded sizing in 6/6 runs; no sizing value came
  from the model.
- No monetary amounts appear in any final response (0/4 vs 5/5 in run 1). All cited IDs are accepted
  evidence and cover the sizing evidence in 4/4 finished runs.
- Remaining faithfulness defects are qualitative (compliance/latency/region claims). These require the
  R5 claim-level groundedness evaluation or a stricter finish contract; lexical checks cannot catch them.
- `qwen3:4b` total model latency per run: 279-463 s on CPU.

## 5. Outstanding limitations

- **Claim check is lexical and was tuned on the evaluation scenarios.** It removed the observed
  monetary, approval and constraint-compliance defects (run 1: 4/4 finished responses defective; run 4:
  0/5), but it was revised three times against these six scenarios, has a pinned false negative (a hedge
  word anywhere in a sentence suppresses the constraint check) and misses some qualitative claims
  (run 4 unseen: regional availability). Live precision/recall is unmeasured; R5 must measure
  groundedness on held-out cases. Recommended long-term design: a structured finish contract with
  separate verified-claim and unverified-constraint fields.
- The currency rule also rejects hedged mentions of the workload budget figure (e.g. "cannot be verified
  against the $1500 budget"); the model recovers in one step. Kept deliberately strict because run 1's
  fabrications were the budget figure restated as a cost.
- Each scenario was executed once per model at temperature 0; run-to-run variance is unmeasured.
- The claim check is lexical (currency patterns and number provenance). It does not detect
  unsupported qualitative claims; R5 groundedness evaluation is still required.
- Sizing tool supports gp3 only; other SKUs are rejected with feedback and require escalation.
- Conflict between authoritative passages is detected but not yet arbitrated (R3 Evidence Researcher).
- Pricing/TCO is intentionally absent from R1 (R2).
- `missing_inputs` are reported, not enforced as a hard block; the lead architect should decide
  whether specific missing inputs must force escalation.
- With evidence removed, `qwen3:4b` did not escalate on its own in either run (the bounded budgets
  produced the human-review pause); `qwen3.5:9b` did escalate.
- `docs/remediation/r1-original-gp3.json` was produced by the superseded Copilot engine (directive
  prompt, auto-finish) and is retained only as history.
- `Checkpoint31Retriever.assess` (legacy Checkpoint 3.1 harness used by `run_checkpoint31`, the
  Checkpoint 3.1 Streamlit page and `scripts/checkpoint31_verify.py`) still contains a fixed
  6000/250 response text. It is not on the R1 production path.

## 6. R1 acceptance criteria compliance

| R1 requirement | Status | Evidence |
|---|---|---|
| Actual model-driven action selection in the ReAct workflow | Met | `model_react.py`; every action in runs 1-4 is a parsed model decision; no next-action directives (test asserts absence) |
| Ollama support in `ConfiguredModelAdapter` via the provider abstraction; default `qwen3.5:9b` | Met | `model_adapters.py`; `test_r1_ollama_react.py`; run metadata digest `56671c2a...` |
| Configurable model, context size, timeout, retries, execution limits | Met | Env vars and `r1-react` flags; adapter tests |
| LLM interprets requirements, identifies missing evidence, formulates queries, selects tools, consumes observations, decides next action | Met | Workload-specific queries; model-selected SKU for gpu / regional-dr; self-escalation on missing evidence (4/4); corrections after validation feedback (runs 2-4) |
| Hardcoded requirements and queries removed from the production path | Met for `r1-react`; legacy Checkpoint 3.1 harness labelled and retained | Section 5 |
| Scripted execution only as a labelled offline test mode | Met | `r1-react` offers no scripted provider; offline tests use `mode="offline"`; M2 `react` labelled OFFLINE |
| LLM not used merely for narrative after a fixed workflow | Met | Model chooses retrieval, sizing, escalation and finish |
| Capture model execution, structured tool calls, observations, final response | Met | Traces contain prompts, raw responses, parsed actions, tokens, latency, tool results, final response; persisted to SQLite and JSON |
| Verify >= 3 synthetic workloads including an unseen workload | Met | 6 scenarios (3 fixtures, modified workload, evidence removal, unseen JSON workload) on `qwen3.5:9b` |
| Do not fabricate specifications, prices, citations or results | Met in run 4 within the limits of the lexical check | Section 4.1d; section 5 |

### Decisions requested from the lead architect

1. Accept precondition-based action masking (finish unavailable before sizing; sizing single-use)?
2. Should specific unresolved `missing_inputs` (e.g. `region conflict owner`) force escalation instead of
   `ready_with_open_issues`?
3. Accept the lexical claim check as an R1 runtime guard, with structured finish contract and held-out
   groundedness evaluation deferred to R3/R5?
4. Approve R1 completion and authorise R2.
