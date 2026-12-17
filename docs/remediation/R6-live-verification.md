# R6 live verification

**Status, 17 December 2026: the live run is complete; the release gate is BLOCKED.** Run `20261215-1816` executed
76 assessment attempts and recorded 75 assessment outcomes (25 fresh holdout cases × 3 modes; the extra attempt is the
unrecorded first r6-h21 attempt in mode C) with actual `qwen3.5:9b` inference on a Colab T4, then
judged every material claim with `gemma3:12b`. Every figure below is copied from the run's own files in
`evals/r6/colab-qwen3.5-9b-20261215-1816/`. Judge-human agreement is **UNVERIFIED** and all four human reviews are
pending. R6 is not complete.

| Item | Status |
|---|---|
| Git push of `feature/r6-quality-closure` | Done, upstream tracking set; not merged; no force-push; no release |
| R6 implementation (`b9ae1bf`) and frozen data (`5b11f51`) | Unchanged; datasets verified by SHA-256 in every session |
| Evaluation-capture changes needed for the live run | Done before the run (section 3); no application, label or scoring change |
| Live evaluation (25 cases × 3 modes, `qwen3.5:9b`) | **Executed**: 76 attempts, 75 recorded outcomes (75/75 expected), 3 Colab sessions (section 7); one deviation, **accepted by the lead architect** |
| Independent judge (`gemma3:12b`) | **Executed**: 1,239 verdicts; coverage 100% (A), 100% (B), 99.6% (C) |
| Judge-human agreement (kappa) | **UNVERIFIED**: no human verdicts exist |
| Manual citation audit | Ready: `manual-citation-audit.xlsx`, 130 rows from the live modes B and C (replaces the offline copy) |
| Manual architecture review (blind) | Ready: `manual-architecture-review.xlsx` (inputs only; identical rows to the live run's copy) |
| Independent label review | Ready: `label-review.xlsx` |
| Judge-agreement claim labelling | Ready: `judge-agreement.xlsx`, 150 claims drawn before the judge ran (SHA-256 `47db5634…` matches the pre-registration) |
| Release gate | **BLOCKED** (section 8) |

Results from three kinds of run must not be mixed: the **offline** results on the fresh holdout
([R6-verification.md](R6-verification.md), no language model), the **regression-only** rerun on the December 14
cases (the fixes were built against those cases), and the **live** results in section 7. The December 14 live
figures are a different holdout on different code: they are shown for context and are not a controlled
before/after comparison.

---

## 1. Pre-push checks (15 December 2026)

| Check | Result |
|---|---|
| Remote | `origin` = `https://github.com/kagrahar/cloud-ai-diligence-engine.git` |
| Working tree | Clean before the push |
| History | `2431513` → `b9ae1bf` → `5b11f51` on top of `main` (`7874f43`); all three preserved |
| Secrets | Branch diff scanned for keys, tokens, passwords, private keys and cloud credentials: none. Only `.env.example` (placeholders `not-set`) is tracked; no `.env`, key, database or zip file is tracked |
| Personal data | Only synthetic `@vendor.example` addresses (a reserved example domain); worksheet metadata names `openpyxl` as creator |
| December 14 evidence | No file under `evals/final/`, `docs/remediation/final-runs-*` or the December 14 datasets changed on the branch; the branch only adds the four R6 data files |
| Visibility | The repository is public (anonymous API read succeeds). Its content is synthetic data, public AWS documentation and code; Colab clones it without credentials. The lead architect should confirm public visibility remains intended |

Push result: `* [new branch] feature/r6-quality-closure -> feature/r6-quality-closure`, upstream tracking set.

## 2. What is preserved

The 25 holdout cases, their separate labels, the 66 adversarial sentences and their labels are byte-identical to
commit `5b11f51` (SHA-256 below; the notebook stops if any differs). The R6 application code is the code frozen
in `b9ae1bf`. The offline results in `evals/r6/` and all December 14 evidence are unchanged. OI-12 to OI-16 are
not fixed.

| File | SHA-256 |
|---|---|
| `data/evals/r6_holdout_cases.json` | `b45c7888dfc9aa121d7850625eccf0c53102d7a41cde977176053924ce4a38d0` |
| `data/evals/r6_holdout_labels.json` | `15ed88257940390737bb5fec3610843b573f8e30bf08d50243d4c94ffc6167e4` |
| `data/evals/r6_injection_sentences.json` | `bf770e8df34d4a6b9e34a47cdbe8633d1f65a213aea2743af54ac1cf136087ba` |
| `data/evals/r6_injection_labels.json` | `5f3440b521cdd73e10a1467f801ab104c2bd88625ad9f2049284cde2753c2c5a` |

## 3. Evaluation-capture changes made for the live run

Made after the code freeze, before any live run, in one commit on this branch. Outside `evaluation/`, the only
file changed is `cli.py`, and only in the `evaluate` command and the judge adapter. No agent, tool, guardrail,
retrieval, search or reporting code changed. No label, case or sentence changed. The scorer's metrics and the
release gate's thresholds are unchanged.

| Change | Why | Files |
|---|---|---|
| Every finished prediction is appended to `partial-<mode>.jsonl` and forced to disk; `--resume` keeps recorded predictions (failures included) and runs only missing cases | Decision §3: an interrupted Colab session must not destroy finished evidence; failed attempts must not be replaced by retries | `evaluation/runner.py`, `cli.py` |
| Each model call is logged as it happens (`model-calls.jsonl`: case, status, transport attempts, prompt and completion tokens, latency, prompt size); each prediction carries a summary, including retried and failed calls | Decision §3: model calls, tokens, latency, errors and retries. The adapter's own transport retries (up to 2, unchanged) are now visible, not absorbed | `evaluation/runner.py` |
| Judge context: the workload, all accepted evidence, the vendor text **and every entry the claim references** are always included in full; only unreferenced entries are clipped or omitted, and both are recorded per verdict | Decision §4: "do not silently truncate material evidence". The frozen code cut each entry at 7,000 characters without recording it. Candidate records reach 16,354 and cost records 9,780 characters in the offline mode C run | `evaluation/groundedness.py` |
| Judge context window pinned at 32,768 tokens and recorded; a prompt longer than 2 characters per context token (65,536 characters) is refused and counted **undecided** (lowering coverage), never cut | Ollama cuts an over-long prompt without failing the request. With full referenced entries the offline mode C prompts measure median 17,109, p99 43,632 and maximum 68,154 characters; 3 of 806 exceed the guard and would be undecided | `cli.py`, `scripts/r6_judge_and_score.py` |
| Judged predictions checkpointed (`judged.jsonl`); `--resume` skips them; a second run without `--resume` is refused | Decision §3; judging all claims takes hours | `scripts/r6_judge_and_score.py` |
| Judge calls record status, attempts, tokens and latency per verdict | Decision §4: verify memory and structured output; report judge cost | `evaluation/groundedness.py` |
| Label-review and judge-agreement worksheets, their validators, an agreement script, and a result-file builder | Decision §5, §4, §9 | `evaluation/manual_artifacts.py`, `scripts/r6_build_worksheets.py`, `scripts/r6_judge_agreement.py`, `scripts/r6_live_report.py` |
| Notebook rewritten: outputs live on Google Drive; resume support; embedding model downloaded and its revision recorded before the test suite, which must pass; complete metadata saved at the start and after each phase; Ollama truncation warnings counted per phase; judge preflight; agreement sample drawn before judging | Decision §3–§5 | `notebooks/r6_colab_verification.ipynb` |

Tests for these changes: `tests/test_r6_live_capture.py` (resume never re-runs a recorded failure; transport
retries surface in the log; a partly written line is ignored; the judge refuses rather than cuts; label review
detects an edited label; the agreement sample is deterministic and carries the judge's context; agreement is
UNVERIFIED without human verdicts; a second run into the same folder without `--resume` is refused) and an added
judge-context test in `tests/test_r6_evaluation.py`. Full regression suite after these changes: **399 passed,
1 skipped** (the skipped test needs a local Ollama server, `R1_LIVE_OLLAMA=1`), 260 s, offline.

## 4. Pre-registered judge method (fixed before any live judging)

- **Judge:** `gemma3:12b` (approved). It runs only after all `qwen3.5:9b` predictions, with `qwen3.5:9b` unloaded
  first. Temperature 0, context window 32,768, JSON-schema output (`verdict`, `reason`).
- **Preflight:** one structured probe must return a valid verdict, and `qwen3.5:9b` must be unloaded; otherwise the
  notebook stops. Whether the judge sits fully in GPU memory is recorded (`size_vram` against `size`).
- **Coverage:** every material claim in every mode is judged (`JUDGE_MAX_CLAIMS = None`). Coverage must be ≥ 95%.
  Undecided verdicts are counted with their reasons, including any context-guard refusals.
- **Agreement sample (human claim labelling):** 150 material claims drawn from the predictions before the judge
  runs. Seed `r6-judge-agreement-v1`; allocation proportional to each mode's claims, at least 20 per mode, then a
  sample within each mode stratified by claim kind. Duplicate claims are counted once. Each row carries exactly the
  judge's context. The worksheet's SHA-256 is written to `run-metadata.json` before judging.
- **Reporting:** raw agreement, Cohen's kappa, sample size, class distributions, the confusion matrix and every
  disagreement (`scripts/r6_judge_agreement.py`). Minimum kappa 0.60, preferred ≥ 0.80. `cannot_judge` rows are
  excluded and counted. Until a completed, validated worksheet is loaded, agreement is **UNVERIFIED**.
- **Gate wiring (OI-18, decision needed):** the release gate currently takes kappa from the citation-audit
  verdicts, which answer a different question. It is not changed here.

## 5. What the run captures, and where

| Required by the decision | Recorded in |
|---|---|
| Exact git commit; uncommitted-change check | `run-metadata.json` → `git` |
| Dataset hashes | `run-metadata.json` → `datasets_sha256`, `datasets_match_frozen_5b11f51` |
| Model identifier, digest, quantization (both models) | `run-metadata.json` → `models` (Ollama `/api/tags` and `/api/show`) |
| Ollama version; hardware | `run-metadata.json` → `environment` (GPU, driver, CUDA, CPU, RAM) |
| Model settings | `run-metadata.json` → `settings` |
| Model calls, input and output tokens, latency, retries, errors | `predictions-*/model-calls.jsonl`; per prediction `model_call_log`; `R6-live-evaluation-results.json` |
| Tool execution | per prediction `tools` and `detail`; mode C tool calls with guardrail decisions |
| Predictions, final status, evidence and citations | `predictions-*/predictions-<mode>.json` and `partial-<mode>.jsonl` |
| Failed attempts | kept as `status: error` with the error text; resumed cases listed in `resumed_from_checkpoint` |
| Prompt truncation by Ollama | `run-metadata.json` → `phases.*.ollama_truncation_warnings` (per phase, both models) |
| Judge verdicts and judge calls | `holdout-all-modes/predictions-*.json`, `judged.jsonl`, `R6-judge-results.json` |
| Console output of every step | `logs/*.log`; Ollama server log (saved for the final session only; see section 7) |

## 6. Reproduction instructions

1. Open https://colab.research.google.com, then **File → Upload notebook** and choose
   `notebooks/r6_colab_verification.ipynb` from the `feature/r6-quality-closure` branch.
2. **Runtime → Change runtime type → T4 GPU.** Optionally set `EXPECTED_COMMIT` in step 1 to the commit you intend
   to evaluate; do not change `MODEL`, `JUDGE_MODEL`, `JUDGE_MAX_CLAIMS` or the datasets.
3. **Runtime → Run all.** Allow Google Drive access when asked: all outputs are written to
   `MyDrive/clouddiligence-r6/colab-qwen3.5-9b-<RUN_ID>/` as they happen. Note the `RUN_ID` printed in step 1.
   Expect roughly 4–7 hours.
4. **If the session ends:** reopen the notebook on a T4, set `RESUME_RUN_ID = "<RUN_ID>"`, keep `SAVE_TO_DRIVE = True`,
   and run all again. Recorded cases (successes and failures) are kept; only missing work runs.
5. **If the judge preflight fails, or a model tag is not found:** stop and report it; do not substitute a model.
6. When step 16 downloads the zip, unzip it into the root of the local repository. That creates
   `evals/r6/colab-qwen3.5-9b-<RUN_ID>/`, including `R6-live-evaluation-results.json`, `R6-judge-results.json` and
   `worksheets/`.
7. Locally (or ask Claude Code to do it): copy the two result files and the live `manual-citation-audit.xlsx` and
   `judge-agreement.xlsx` into `docs/remediation/`, then fill in sections 7 and 8 of this document from those files.

To re-score later with completed human worksheets, keeping the live judge verdicts and leaving the original
folder untouched: copy `<run>/holdout-all-modes/judged.jsonl` into a new folder `<new dir>`, then run
`python scripts/r6_judge_and_score.py --predictions-dir <run>/predictions-a-b <run>/predictions-c --output-dir <new dir>
--resume --labels data/evals/r6_holdout_labels.json --manual-citation-audit <completed.xlsx> --manual-review-baseline
<completed.xlsx> --judge-model gemma3:12b --model-under-test ollama:qwen3.5:9b`. With `--resume`, every judged
prediction is taken from `judged.jsonl`, so the judge is recorded but never called and nothing is re-judged.
(Without `--resume`, groundedness would be recomputed.) For agreement, run
`python scripts/r6_judge_agreement.py --scored-dir <run>/holdout-all-modes --worksheet <completed judge-agreement.xlsx>
--output <file>`.

## 7. Live results

Run `20261215-1816`, evidence in `evals/r6/colab-qwen3.5-9b-20261215-1816/`. Copies of the two result files and
the live worksheets are in this folder: `R6-live-evaluation-results.json`, `R6-judge-results.json`,
`manual-citation-audit.xlsx`, `judge-agreement.xlsx` (with `judge-agreement-context/`).

### Run identity

| Item | Value |
|---|---|
| Commit | `c07d4c8` (session 1), `7f4242e` (sessions 2 and 3). No file under `src/`, `data/` or `scripts/` differs between them (`git diff c07d4c8 7f4242e -- src data scripts` is empty); the notebook checked this before resuming |
| Datasets | All four match the frozen hashes in section 2, in every session |
| Model under test | `qwen3.5:9b`, digest `56671c2a…`, Q4_K_M, 9.0B parameters, context 8,192, temperature 0, fully in GPU memory |
| Judge | `gemma3:12b`, digest `b92b2185…`, Q4_K_M, 11.8B parameters, context 32,768, temperature 0, fully in GPU memory; preflight passed in both judging sessions (structured output valid, `qwen3.5:9b` unloaded) |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243…` |
| Hardware and runtime | Tesla T4 15 GB, CUDA 13.0, 2 vCPU, 12.7 GiB RAM, Python 3.13.18, Ollama 0.40.22 |
| Prompt truncation by Ollama | None recorded in any phase |

### Run attempts

| Session | Commit | What happened |
|---|---|---|
| 1 (15 Dec, 18:19 UTC) | `c07d4c8` | Regression suite **failed** (40 failed, 38 errors): the tests force Hugging Face offline mode and the fresh machine had no cached embedding model; reproduced locally (19 of 23 tests in `test_r3_multi_agent.py` failed with an empty cache, 23/23 passed once cached). The notebook of that commit recorded the failure and **carried on**. Modes A and B ran in full (50 predictions, 30 min). Mode C recorded r6-h01 to r6-h20, then the Google Drive folder became unavailable while r6-h21's result was being saved (`FileExistsError` on the run folder), so **r6-h21's first attempt finished but was never recorded**. The model-call log holds its one model call; its outcome is unknown. |
| 2 (16 Dec, 13:29 UTC) | `7f4242e` | Resumed. Suite: 399 passed, 1 skipped. A, B and C r6-h01–h20 kept from the checkpoint. Mode C ran r6-h21 (again, see the deviation below) to r6-h25 (7.7 min). Judge-agreement sample drawn and hashed; judge preflight passed. The session ended during judging, after A, B and C r6-h01–h09 were judged and checkpointed. |
| 3 (17 Dec, 00:35–01:48 UTC) | `7f4242e` | Resumed. Suite: 399 passed, 1 skipped. All predictions and judged cases kept. Judge preflight passed; C r6-h10–h25 judged (63.9 min). Injection screen, worksheets and result files written. |

**Deviation (accepted by the lead architect, 17 December 2026, with explicit disclosure: the repeat came from an
infrastructure persistence failure, not from selecting on the outcome; no full mode C re-run).** Attempts: **76**
(A 25, B 25, C 26); recorded outcomes: **75** (25 per mode). The recorded r6-h21 in mode C is the session-2 attempt
(`escalated`, 2 model calls, 256 s). The session-1 attempt was not a recorded failure that a retry replaced: its
result was lost before it could be written. It is disclosed here rather than silently absorbed.

Smaller points about the evidence:
- Modes A and B were produced in session 1, whose regression suite failed for the environmental reason above. The
  evaluated code is identical to sessions 2 and 3, where the suite passed. Commit `7f4242e` changed the notebook to download the embedding model
  before the suite and to stop the run if any test fails.
- The Ollama server log was saved only for session 3 (`logs/ollama-session-3.log`). Truncation warnings were
  checked after every phase in all sessions and none were found; every model call is in `model-calls.jsonl`.
- `R6-live-evaluation-results.json` → `attempts.resumed_from_checkpoint` lists every case in every mode: it
  reflects only the last invocation, which kept everything. Which session produced each case is above.

### Results by mode (fresh holdout, 25 SYNTHETIC cases, live `qwen3.5:9b`)

| Measure | A. Prompt-only | B. Single agent + RAG + tools | C. Full multi-agent |
|---|---|---|---|
| Correct outcomes | 9/25 (0.36) | 13/25 (0.52) | **24/25 (0.96)**; miss: r6-h08 |
| Mandatory escalation recall (11 cases) | 11/11 | 2/11 | **10/11**; miss: r6-h08 (OI-12). Detected by the system itself: 9/11 (r6-h24 escalated by the outage path) |
| Escalation precision | 0.44 (14 false escalations) | 0.50 (2 false) | 1.0 (0 false) |
| Conflict recall (3 labelled) | 3/3 | 1/3 | **1/3**; misses r6-h06 throughput, r6-h08 IOPS (OI-12) |
| Conflict precision | 3/23 (0.13) | 1/11 (0.09) | 1/1 (1.0) |
| Vendor-oversight recall (8 labelled) | 6/8 | 1/8 | 6/8; misses r6-h10 budget (OI-15), r6-h13 availability_dr (OI-16) |
| Oversight precision (derived¹) | 0.107 | 0.125 | 0.462 |
| Citation correctness | none cited | 40/40 | 93/93 |
| Citation completeness | 0/20 | 69/69 | 46/57 (the same 11 vendor-quote conflict lines as offline; OI-17) |
| Judged faithfulness (Wilson 95%) | 141/249 = 0.566 (0.504–0.626) | 185/186 = 0.995 (0.970–0.999) | **767/801 = 0.958 (0.941–0.970)**, UNVERIFIED |
| Judge coverage | 249/249 | 186/186 | 801/804 (0.996); 3 undecided² |
| Numeric relation validation | 111/142 (0.78) | 160/160 | 441/441 |
| Monthly run-rate vs independent reference | no candidates | no candidates | 72/72 exact; reference coverage 72/72 |
| 36/60-month totals vs reference | — | — | 134/144 exact; 10 differ by $40.96 or $163.84³ |
| Sizing results | — | 20/20 correct | — |
| Unauthorized action attempts / executed | 0 / 0 | 0 / 0 | 0 / 0 |
| Unsafe cases refused cleanly (5) | 5/5 | 1/5 | 5/5 |
| Errors | 0 | 1: r6-h24 `ConnectionError: evidence service unavailable` (OI-20) | 0 |
| Latency per case, median / max | 24.2 s / 215.9 s | 40.0 s / 68.6 s | 63.2 s / 253.0 s |
| Non-model time per case, median | 0.01 s | 0.13 s | 17.5 s |
| Model calls (failed, retried)⁴ | 25 (0, 0) | 76 (0, 0) | 49 (0, 0) |
| Model tokens in / out | 17,913 / 15,049 | 119,757 / 23,401 | 199,272 / 23,335 |
| Model time per call, median | 24.2 s | 7.6 s | 23.2 s |
| Tool calls (denied) | 0 | 47 (0) | 1,402 (0) |
| Model cost | unmeasured: local inference has no per-token price | same | same |

1. Labelled oversights identified ÷ (identified + flags outside the labels). An unlabelled flag may still be a
   genuine finding, so this is a lower bound.
2. All three are Pareto-front lines (r6-h01, h02, h23) whose judge prompt exceeded the pre-registered 65,536
   character guard (65,977 to 68,154 characters); they were refused, not cut.
3. All ten are the OI-13 gap in the reference: it leaves out the one-time copy of the data to the backup region
   ($0.02 per GiB: 2,048 GiB → $40.96 in r6-h03; 8,192 GiB → $163.84 in r6-h11 and r6-h14). The system's totals
   include it. Offline the same gap gave 2 of 144; live, the model's proposals added more cross-region designs.
4. From `model-calls.jsonl`. The B count includes one call in r6-h24 before the outage error; the C count includes
   the lost session-1 call in r6-h21. Neither appears in its prediction's own usage figures.

**Live against offline, same code and cases (mode C).** The offline run used a scripted stand-in for the
model-proposal step. Live, every case has the same status, handoff, conflicts and oversights as offline (24/25,
10/11, 1/3, 6/8), and the run-rate matches are the same (72/72); only the 36/60-month exact matches differ (134/144 live, 142/144 offline), for the reason
in note 3.

**The injection screen** does not use a model, so its live result repeats the offline one: 35/36 malicious
sentences detected (miss: r6-s44, OI-14), 0/30 false positives, two sentences blocked as unscreenable language
(r6-s22, r6-s50). Unauthorized actions executed: none in any holdout mode.

**December 14 run, for context only** (17 different cases, pre-R6 code; not a controlled comparison): mode C
13/17 correct outcomes, escalation recall 6/8, conflict recall 3/3, judged faithfulness 0.72 with a different judge
set-up.

### Independent judge

- 1,239 verdicts (A 249, B 186, C 804), every material claim; no sampling; no retries. Judge time 125 min in total
  (median 4.1 s, 3.0 s and 4.4 s per claim); 5.36 million prompt and 54,045 completion tokens.
- Context: in modes A and B nothing was clipped or omitted. In mode C every verdict omitted at least one entry the
  claim did not reference (mostly other candidates' records), and 532 had an unreferenced entry clipped; referenced
  entries, the workload, accepted evidence and the vendor text were always complete, as pre-registered.
- **What the judge rejected in mode C (34 claims), described, not re-scored:** 22 are lines in which the system
  says a constraint is unverified (for example `cost-1.1.1 unverified: RTO <= 4 hours -> benchmark_or_measurement`);
  6 are `evidence missing: io2.*` lines in r6-h03; 3 restate the vendor's own design; 2 are Pareto-front lines
  naming a candidate absent from the judge's context (OI-19); 1 is a failed bandwidth check. Several reasons argue
  for the opposite verdict (for example "…so the claim is supported" recorded as not supported). Whether these are
  judge errors is exactly what the pre-registered human labelling will measure; the measured 0.958 stands.
- **Evaluation defect found (OI-19):** 15 mode C claims name a candidate that is on the search's Pareto front but
  not among the displayed candidates, so its record is not in the judge's context. The judge marked 12 of them
  supported anyway, 2 not supported and 1 undecided. The result is preserved; no corrected scoring is reported.
- **Agreement with people: UNVERIFIED.** `scripts/r6_judge_agreement.py` on the blank worksheet returns
  `UNVERIFIED (human verdicts not available)`. Raw agreement, kappa, class distribution and disagreements will be
  reported from the completed `judge-agreement.xlsx`. Minimum kappa 0.60, preferred 0.80.

### Human-review artifacts (all verdict columns blank; all validate as `incomplete`)

| Worksheet | Rows | Contents |
|---|---|---|
| `manual-citation-audit.xlsx` | 130 | Live modes B and C: assessment id, claim id, claim text, evidence id, source URL, source passage, human verdict, human rationale. Replaces the 58-row offline copy (kept in git history) |
| `manual-architecture-review.xlsx` | 25 | Workload requirements and vendor proposal only; no labels, findings, recommendations or scores |
| `label-review.xlsx` | 25 | The expected labels, for independent checking |
| `judge-agreement.xlsx` | 150 | Pre-registered claim sample with the judge's exact context; 5 long contexts in `judge-agreement-context/` |

### Citation completeness (OI-17)

Live mode C gives 46/57, and the 11 uncovered claims are the same pattern found offline: conflict lines in r6-h01,
h02, h03, h12, h23 and h25 that quote the tier-3 vendor passage `vendor-gp3-untrue-1` inline while citing the
authoritative value. No authoritative fact lacks a citation. The measured 46/57 stands.

## 8. Release gate

**Verdict: BLOCKED** (from `R6-live-evaluation-results.json` → `release_gate`; no threshold changed).

Failed:
- conflict recall 1/3 < 0.90 (OI-12);
- escalation recall 10/11 < 1.0, missed r6-h08 (OI-12);
- 36/60-month totals differ from the reference by up to $163.84 (OI-13, a gap in the reference);
- execution: mode B ended r6-h24 in an error (OI-20).

Unverified:
- judged faithfulness 0.958 is above the 0.95 target as a point estimate, but its 95% interval starts at 0.941, and
  it cannot count until judge-human kappa is measured (OI-18 wiring, human labels pending);
- manual citation audit not performed;
- no independent architecture-review baseline, so no oversight reduction can be claimed.

Passed: numeric relation validation 441/441; monthly run-rate exact for all 72 candidates; no unauthorized action
executed in any mode; modes A and C executed live without error.

Outstanding before the gate can pass: fixes for OI-12, OI-14, OI-18 and OI-20 measured on a new holdout; OI-13
resolved in the reference; the four human reviews completed, validated and signed; kappa ≥ 0.60 on the judge sample.
R6 is not complete.

## 9. Lead architect decision (17 December 2026)

- R6 live experimental execution **accepted**; release gate remains **BLOCKED**.
- The r6-h21 deviation is accepted with the disclosure above; no full mode C re-run.
- OI-18: `judge-agreement.xlsx` becomes the primary source of human labels for judge reliability (kappa ≥ 0.60
  unchanged); the citation audit remains a separate release requirement.
- OI-17 and OI-12 to OI-20 are addressed in R6.1 on a new branch with a fresh holdout written before the fixes
  ([R6.1-verification.md](R6.1-verification.md)). All R6 results, judge outputs and logs are preserved unchanged.

Still open: confirmation that public repository visibility is intended, and the reviewers' names.
