# R6 live verification

**Status, 15 December 2026: the live run has NOT been executed.** The branch is pushed, the Colab notebook is
prepared and checked offline, and the human-review worksheets that do not depend on the run are ready. The run
itself needs a Google Colab T4 session, which this environment cannot start, so it must be run by the lead
architect (or someone they choose) with the steps in [section 6](#6-reproduction-instructions). No live result
appears in this document. Results will be added only from the run's own files.

| Item | Status |
|---|---|
| Git push of `feature/r6-quality-closure` | Done, upstream tracking set; not merged; no force-push; no release |
| R6 implementation (`b9ae1bf`) and frozen data (`5b11f51`) | Unchanged; datasets verified by SHA-256 |
| Evaluation-capture changes needed for the live run | Done and tested offline (section 3); no application, label or scoring change |
| Live evaluation (75 attempts: 25 cases × 3 modes, `qwen3.5:9b`) | **Not executed**: Colab run pending |
| Independent judge (`gemma3:12b`) | **Not run**: runs in the same notebook after the predictions |
| Judge-human agreement (kappa) | **UNVERIFIED**: no human verdicts exist |
| Manual citation audit | Generated from the live modes B and C by the notebook; the offline copy is not the audit artifact |
| Manual architecture review (blind) | Ready: `manual-architecture-review.xlsx` (inputs only) |
| Independent label review | Ready: `label-review.xlsx` |
| Judge-agreement claim labelling | Drawn by the notebook before the judge runs (pre-registered, section 4) |
| Release gate | **BLOCKED** (section 8) |

Results from three kinds of run must not be mixed: the **offline** results on the fresh holdout
([R6-verification.md](R6-verification.md), no language model), the **regression-only** rerun on the December 14
cases (the fixes were built against those cases), and the **live** results this run will produce. The December 14
live figures are a different holdout on different code: they are shown beside the live results for context and
are not a controlled before/after comparison.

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
| Console output of every step | `logs/*.log`; Ollama server log per session |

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

### Run attempts

| Run (`RUN_ID`) | Commit | Outcome |
|---|---|---|
| `20261215-1816`, session 1 | `c07d4c8` | Steps 1–4 passed: commit confirmed, datasets matched the frozen hashes, Drive folder created. **Stopped at step 7, the regression suite**: test modules force Hugging Face offline mode, and a fresh Colab machine has no cached copy of the retriever's embedding model (`all-MiniLM-L6-v2`), so the retrieval tests failed (`OSError: We couldn't connect to 'https://huggingface.co' … couldn't find them in the cached files`). Reproduced locally with an empty cache: 19 of 23 tests in `test_r3_multi_agent.py` failed, and all 23 passed once the model was cached. **No evaluation case ran; no model-under-test or judge output exists for this run.** |

Fix (notebook only; no `src/`, `data/` or `scripts/` change): step 7 now downloads the embedding model first and
records its revision (`1110a243…` locally), and **stops the run if any test fails**. Before, the step recorded the
failure and carried on. Step 4 now records the commit per session, and refuses to resume a run if evaluated code or
data changed since an earlier session. Resuming `20261215-1816` on the fixed commit is therefore allowed, and
session 1's failure stays in that run's `run-metadata.json` and `logs/pytest.log`.

**No live results yet.** When it has, this section will report, per mode and from the
run's files only:
- correct outcomes;
- conflict precision and recall;
- mandatory escalation recall;
- vendor-oversight recall and the derived precision (definition stated);
- citation correctness and completeness;
- judged faithfulness with its Wilson interval;
- judge coverage and undecided verdicts;
- numeric relation validation;
- monthly and 36/60-month financial comparisons and reference coverage;
- unauthorized action attempts and executions;
- model latency and non-model (tool and orchestration) latency;
- model calls, tokens, retries and errors;
- the injection screen;
- the release gate.

The December 14 figures will be shown beside these, labelled as a different holdout on different code.

### Citation completeness (investigated before the live run; OI-17)

The offline figure of 46/57 is a pattern in the metric, not missing citations of authoritative facts. All 11
uncovered claims are conflict lines that quote the synthetic tier-3 vendor passage by its evidence ID, for example
`evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; authoritative value 3000 IOPS
[aws-gp3-iops-1]`. The authoritative value is cited each time. The metric counts the vendor's number as needing a
citation, and the system deliberately does not cite the untrusted passage as a source. The measured 46/57 stands;
the post-hoc reading (57/57 if an inline attribution counts) is reported separately in OI-17 and not as a result.
The live run will show whether the same pattern holds.

## 8. Release gate

**Verdict: BLOCKED.** It remains blocked at least until:
- all three modes have executed live on the fresh holdout without errors (not yet run);
- judged faithfulness has been measured with coverage ≥ 95% (not yet run) and has reached ≥ 0.95;
- judge-human agreement has been measured at kappa ≥ 0.60 from completed human labels (none exist; OI-18);
- the manual citation audit and the blind architecture review are completed, validated and signed;
- the conflict recall (≥ 0.90) and escalation recall (1.0) targets are met. Offline, the fresh holdout gave 1/3 and
  10/11; OI-12 is the known cause and is deliberately unfixed;
- the 36/60-month totals match the reference exactly. Offline, 142/144 matched; OI-13 is in the reference;
- the high-severity open defects (OI-12, OI-14, OI-18) are resolved.

No threshold has been lowered. R6 is not complete.

## 9. Decisions requested

1. Confirm that public repository visibility is intended.
2. Run the Colab notebook (section 6), or name who will.
3. OI-18: take the gate's kappa from the pre-registered judge-agreement worksheet instead of the citation audit
   (recommended).
4. OI-17: choose option (a) or (b), for R6.1.
5. Name the reviewers: citation audit, blind architecture review, judge-agreement labelling and label review. If one
   person does both the label review and the blind architecture review, they must complete and return the blind
   review before they see the labels.
