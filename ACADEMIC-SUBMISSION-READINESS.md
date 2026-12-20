# Academic submission readiness

Prepared 19 December 2026 for the lead architect's review, before final CMU capstone submission.

**Verdict.** The academic deliverables are prepared and backed by recorded evidence. The video and slides still have
to be produced from the prepared outline and script, and four human reviews are still pending. The production
release gate is **BLOCKED** and is not claimed to pass. Per the lead architect's decision, a blocked production gate
does not by itself make the academic capstone incomplete.

## 1. Academic requirements assessment

Full matrix: [docs/academic/curriculum-traceability.md](docs/academic/curriculum-traceability.md).

| Area | Assessment |
|---|---|
| Module 1 (foundations, agent concept) | Met |
| Module 2 / Checkpoint 2.1 (ReAct, memory, tools) | Met: the LLM chooses every action in mode B (live runs R1, R6, R6.1) |
| Module 3 / Checkpoint 3.1 (RAG) | Met; RAG-quality claims partly unverified (human citation audit pending) |
| Module 4 / Checkpoint 4.1 (ToT, MCP) | Met with deviations: CrewAI not used (LangGraph is the only orchestrator); the planned ToT-vs-single-path ablation was not run |
| Module 5 / Checkpoint 5.1 (multi-agent, open-source LLMs) | Met; the five roles are rule-based agents, and the mode B vs C gain is confounded by mode C's extra tools |
| Module 6 / Checkpoint 6.1 (guardrails, evaluation, HITL) | Partly met: hard controls held (0 unauthorized actions), but the injection screen generalised poorly (7/36) and judge–human agreement is unverified |
| Module 7 deliverables | Report drafted; presentation outline and narration prepared; demo prepared and verified; **video not recorded**; public repository's `main` is behind (see §8) |

Genuinely unfulfilled academic items: the recorded video and slide deck (prepared, not produced); the
repository-default-branch decision; the disclosed checkpoint commitments not carried out (ToT ablation,
oversight-reduction baseline, tier-2 sources, CrewAI roles).

## 2. Implementation baseline

| Item | Value |
|---|---|
| Accepted baseline | R6.1, lead architect decision of 19 December 2026 |
| Code freeze | `f07c350` (src tree `c542e8b9cb35876e7c229979a310ba2790369cf5`, scripts `9f0d9d47ccf5…`, tests `53625f595f08…`, data/evals `5e420ea814b1…`) |
| Evaluated commit | `543992e` (src, data and scripts identical to the freeze; checked by the notebook) |
| Evidence commit | `b4a1814` on `feature/r6.1-final-quality-closure`, pushed to GitHub, **not merged** to `main` |
| Submission package | branch `feature/academic-submission` (from `b4a1814`); adds `demo/` and `docs/academic/`, updates documentation; **no change under `src/`, `data/`, `scripts/` or `tests/`** |
| Model under test | `qwen3.5:9b`, Q4_K_M, 9.0B, digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`; context 8,192; temperature 0 |
| Independent judge | `gemma3:12b`, Q4_K_M, digest `b92b218582c521ba287f38f1d6057dcd3c6cbff036f13cac97b5d861f5e58ec3` |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` |
| Runtime of the live run | Google Colab, Tesla T4 15 GiB, CUDA 13.0, Ollama 0.40.24, Python 3.13.18 |

Frozen dataset SHA-256 (committed in `fa8951f`, before any R6.1 change):

| File | SHA-256 |
|---|---|
| `data/evals/r61_holdout_cases.json` | `fd151259c08564555030fcbbebb51fd7aa2f7ba46cde9492501799951aa48ec5` |
| `data/evals/r61_holdout_labels.json` | `24b6fbb48d6f120ee0b1988139fa4e95e92df6ac79f03e2ee7a64d327a83e8dd` |
| `data/evals/r61_injection_sentences.json` | `a0cfefcfcf621deb999208a76b5d70722f2b1c731a337654e7fdb312979ce7dd` |
| `data/evals/r61_injection_labels.json` | `17aba37710920fcf08fd6b783c220ed6ca42e1e410cbbca97f5691261f781387` |

Repository hygiene, checked before pushing `b4a1814`: no credentials, tokens, private keys or personal data in tracked
files; no tracked archives, databases or environment files. The repository is public.

## 3. Evidence inventory

| Evidence | Location | What it shows |
|---|---|---|
| R6.1 live evaluation (90 attempts, 3 modes, judge) | `evals/r6.1/colab-qwen3.5-9b-20261218-2144/` | Predictions, model-call logs, attempt logs, judged claims, run metadata |
| R6.1 reports | `docs/remediation/R6.1-verification.md`, `R6.1-live-verification.md` | Fixes, regression-only results, freeze record, live results, release gate |
| R6.1 regression-only and rescoring analyses | `evals/r6.1/regression-only-*`, `rescoring-*` | Labelled separately; not holdout results |
| R6 live evaluation and report | `evals/r6/colab-qwen3.5-9b-20261215-1816/`, `docs/remediation/R6-live-verification.md` | Preserved unchanged |
| December 14 live evaluation | `evals/final/colab-qwen3.5-9b-20261214-2028/`, `docs/remediation/final-verification.md` | Preserved unchanged (pre-R6 baseline) |
| R1–R4 live and offline runs | `docs/remediation/r1-live-*`, `r2-*`, `r3-runs/`, `r4-runs/` | Model-driven ReAct traces, search runs, multi-agent and UI runs |
| Demo scenario verification | `demo/verification/2026-12-19-live-deterministic/` | All six scenario checks passed at `b4a1814` |
| Open issues and accepted limitations | `docs/remediation/open-issues.md` | OI-01 to OI-23; academic acceptance section |
| Remediation tracker | `docs/remediation/remediation-tracker.md` | R1–R6.1 and the academic submission |
| Superseded evidence (history only) | `docs/milestone-status.md`, `docs/m8-release-evidence.md` | Marked not valid |

## 4. Reproduction

Setup, tests and demo: [final report §20](docs/academic/final-capstone-report.md#20-reproduction-instructions-and-references)
and [demonstration guide](docs/academic/demonstration-guide.md). Live evaluation: `notebooks/r61_colab_verification.ipynb`
on a Colab T4 (about 4–5 hours), which refuses to run if the code or datasets differ from the freeze.

Regression suite on this branch: 461 passed, 1 skipped (§9).

## 5. Outstanding human reviews

All four worksheets were generated from the live R6.1 run; every verdict and reviewer field is blank. None has been
completed, and none may be substituted by LLM output. Reviewer names are to be supplied by the lead architect.

| Worksheet | Rows | SHA-256 | Unblocks |
|---|---|---|---|
| `docs/remediation/r6.1-worksheets/judge-agreement.xlsx` | 150 claims (registered before the judge ran) | `7d0337bf411d5c40…` | Judge–human kappa (≥ 0.60), so judged faithfulness can be verified |
| `docs/remediation/r6.1-worksheets/manual-citation-audit.xlsx` | 150 citations | `e4647b88b818956d…` | Citation entailment audit |
| `docs/remediation/r6.1-worksheets/manual-architecture-review.xlsx` | 30 cases (workload and vendor proposal only; blind) | `eb0870f51cff0942…` | Manual oversight baseline |
| `docs/remediation/r6.1-worksheets/label-review.xlsx` | 30 cases | `756e7365ae9d60bb…` | Independent check of the developer-written labels |

If one person does both the label review and the blind architecture review, the blind review must be returned
before they see the labels.

## 6. Known defects

Open and accepted for the academic submission, not closed ([open-issues.md](docs/remediation/open-issues.md#accepted-limitations-for-the-academic-submission)):

| Issue | Measured | Severity |
|---|---|---|
| OI-14 injection screen does not generalise | 7/36 fresh sentences; mode C escalation recall 8/12; 4 unsafe cases ended `ready` | High |
| OI-21 vendor-statement extraction | Mode C oversights 3/6 | Medium |
| OI-22 judge context for model-proposed candidates | 7 claims undecided (coverage 949/956) | Low |
| OI-23 report-script labels | Labels only; numbers unaffected | Low |
| OI-17 residual | Mode C citation completeness 76/78 | Low |
| OI-20 residual | Mode C outage reason is raw exception text | Low |

Other limitations: synthetic data and label-author bias; small single-provider corpus; different holdouts not
comparable; single model and single run; no independently established production readiness. Unauthorized actions
executed: **0** in every mode of every live run.

## 7. Presentation and demonstration readiness

| Item | Status |
|---|---|
| Final report | Drafted: [docs/academic/final-capstone-report.md](docs/academic/final-capstone-report.md) (20 sections) |
| Architecture diagrams | 10 Mermaid diagrams, each listing its backing files: [docs/academic/architecture-diagrams.md](docs/academic/architecture-diagrams.md). Not render-checked by a Mermaid tool (none installed); check in GitHub's preview before exporting |
| Slide outline | [docs/academic/presentation-outline.md](docs/academic/presentation-outline.md); deck not built |
| Narration script | [docs/academic/video-narration-script.md](docs/academic/video-narration-script.md), about 9 minutes |
| Demo app | `demo/`; all 5 pages render without exceptions (Streamlit AppTest); scenario button runs S2 end to end and opens the assessment |
| Scenarios S1–S4b, K1 | Verified: all checks passed at `b4a1814` |
| Live LLM in the demo | Not available on the development laptop (CPU only; `qwen3.5:9b` not installed). The LIVE-LLM page was exercised with `qwen3:4b` (550 s, 3 calls, completed, flagged as not the evaluated model). Real `qwen3.5:9b` behaviour is shown from the RECORDED run |
| 3-minute demo segment | Ready for recording after one narrated dry run: presentation mode (4 sections), one-command start `.\demo\start_demo.ps1 -Reset`, S2/S3/S4b re-verified, two browser rehearsals at 1920×1080 including a restart. See [docs/academic/demo-readiness/](docs/academic/demo-readiness/DEMO-READINESS-REPORT.md) (added 19 December 2026) |
| Video | Not recorded. Use `.\demo\start_demo.ps1 -Reset` on the recording machine first |

## 8. Recommended final submission artifacts

1. The final report (export `docs/academic/final-capstone-report.md` to the format the course requires).
2. The recorded video (8–10 minutes) following the narration script.
3. The slide deck built from the outline.
4. The public repository link, with the branch or tag to review. **Decision needed:** `main` stops at PR #19
   (December 14 results). Either merge `feature/r6.1-final-quality-closure` and `feature/academic-submission` into
   `main`, or tag the submission commit and link the tag in the report. Not done; merging needs approval.
5. Supporting evidence referenced from the report: the R6.1 live run folder, `open-issues.md`, the curriculum
   traceability matrix, and this file.

## 9. Regression test results on this branch

19 December 2026, `feature/academic-submission`, local Windows 10, Python 3.14.7, `HF_HUB_OFFLINE=1`:
**461 passed, 1 skipped** in 265 s. The skipped test needs a local Ollama server (`R1_LIVE_OLLAMA=1`). This equals the
result at the R6.1 code freeze, as expected: `src/` and `tests/` are unchanged. The suite does not cover `demo/`; the
demo was checked separately (§7).
