# Demo readiness report

For the lead architect's review. Prepared 19 December 2026 for the 3-minute application demonstration within the
10-minute CMU capstone presentation (presenter: Kiran Agrahara).

## Status: READY for recording, after one narrated dry run on the recording machine

The machine-checkable criteria are met:
- all scenarios execute successfully, live and pre-executed;
- the recorded R6.1 evidence is complete and replays correctly;
- the full 3-minute click path was rehearsed twice in a real browser at 1920×1080, including an app restart,
  with no errors;
- the regression suite is unchanged: 461 passed, 1 skipped.

What is not machine-checkable is a narrated, human-paced take with a screen recorder. That dry run is the one
remaining manual task. The production release gate stays **BLOCKED**; nothing here changes it.

## 1. Baseline verified

| Item | Value |
|---|---|
| Branch / commit | `feature/academic-submission` at `4e4b262` (the same commit `main` merged in PR #20), plus the demo-only changes below, committed locally on this branch |
| Frozen application | `src/` tree `c542e8b9cb35876e7c229979a310ba2790369cf5` = R6.1 freeze `f07c350`; no uncommitted changes in `src/`, `data/`, `evals/`, `scripts/`, `tests/`, `notebooks/` |
| Datasets | The four R6.1 files match their frozen SHA-256 (`fd151259…`, `24b6fbb4…`, `a0cfefcf…`, `17aba377…`) |
| Recorded evidence | `evals/r6.1/colab-qwen3.5-9b-20261218-2144/` tracked (29 files) and unchanged |
| Untracked, not touched | `docs/submission/` (your presentation, report, diagram and screenshot files) |

Missing dependencies or assets: none. `qwen3.5:9b` is not installed locally. That is expected: the demo's
LLM content is the RECORDED Colab run.

## 2. What changed (demo wrapper, launcher and documentation only)

| File | Change |
|---|---|
| `demo/views/presentation.py` (new) | Presentation mode with four sections: S2 live (fallback: pre-executed); S3 and S4b pre-executed, with timestamp and provenance; recorded R6.1 replay of r61-h07, the known failure r61-h22 and the headline table read from the result file. It arranges columns from the frozen UI's own view functions and computes nothing of its own. The approval attempt calls the frozen approval function |
| `demo/demo_app.py` | Presentation as the default page; top navigation; collapsed sidebar; CloudDiligence AI branding; coloured mode banners (LIVE-DETERMINISTIC, PRE-EXECUTED, LIVE-LLM, RECORDED); the LLM health shown in the banner; the live assessment page labels pre-executed cases as PRE-EXECUTED |
| `demo/demo_common.py` | Preflight adds knowledge-base integrity and a real MCP stdio `evidence_search` check; adds a safe demo-state reset, the prepared-run manifest, and a reader for headline figures from the result file |
| `demo/prepare_demo.py` (new) | Reset plus pre-execution of S2, S3, S4b through the frozen graph; writes a provenance manifest; deletes only demo files in `.data/` |
| `demo/start_demo.py`, `start_demo.ps1`, `start_demo.cmd` (new) | One-command start: offline variables, busy-port check, preflight, preparation, Streamlit on localhost with readable theme settings |
| `demo/verification/2026-12-19-demo-readiness/` (new) | Verification record for S2, S3, S4b (run JSON, memos, summary) |
| `demo/README.md`, `docs/academic/demonstration-guide.md`, `docs/academic/video-narration-script.md` | Updated for presentation mode and the 3-minute demo |
| `docs/academic/demo-readiness/` (new) | This report, the setup guide, the recording checklist, the click-by-click script, rehearsal results, 7 screenshots and 2 step logs |

Not changed:
- agent logic, prompts, retrieval, guardrails, approval controls, cost calculations, evaluation scoring,
  datasets, labels, results or thresholds;
- the frozen assessment page `src/diligence/ui/app.py`, which is used as-is.

## 3. Startup command

```powershell
.\demo\start_demo.ps1 -Reset            # add -Port 8502 while the old app holds 8501
```

Measured: healthy in 36–39 s with a prepared store, plus about 65 s with `-Reset`. Tested twice, including a stop
and restart; the port was freed cleanly and no processes were left behind.

## 4. Scenario execution times and outcomes

| Demo | Mode | Time measured | Outcome |
|---|---|---|---|
| 1. S2 vendor claim | LIVE-DETERMINISTIC | 18.7–26.5 s per run (browser click to results: 26.5 s and 24.6 s) | `awaiting_human`; 16000→3000 IOPS and 1000→125 MiB/s conflicts resolved to AWS evidence; 4 tier-1 citations; $1,486.29 / $1,722.05 / $3,061.60 per month |
| 2. S3 trade-off | PRE-EXECUTED | 21.7–25.1 s when executed | $1,572.31 / $1,808.06 / $2,988.73 per month (cross-region warm standby), with 36/60-month totals. The expected values are reproduced by execution, not hardcoded |
| 3. S4b escalation | PRE-EXECUTED | 17.5–21.9 s when executed | `escalated` ("critical evidence missing: baseline_performance:gp3"); approval refused by the frozen control; nothing recorded |
| 4. Recorded evaluation | RECORDED | 0.3 s to display | r61-h07: A escalated (wrong), B and C ready (correct), with model-chosen actions and 6 model-proposed candidates; r61-h22 known failure |

Whether S2 completes within the recording window: yes. The worst run measured was 26.5 s, inside a 55 s segment
with about 25 s of narration over the agent stream, and there is a one-click pre-executed fallback.

## 5. Regression results (after the demo changes)

- Full suite: **461 passed, 1 skipped** in 259 s. The skipped test needs a local Ollama server.
- Preflight: all PASS except LLM health (WARN).
- `run_scenarios.py --only S2 S3 S4b`: all checks PASS.
- AppTest rehearsal: no exceptions. Browser rehearsals 1 and 2 (the second after a restart): all steps OK.
- Recorded Runs page: opens from section 4 with the selected case.

## 6. Academic accuracy (demo and narration against the R6.1 record)

| Claim | Where it appears | Matches the record |
|---|---|---|
| 90 live attempts recorded | Section 4 heading (from the result file) | Yes |
| Correct outcomes 8/30, 21/30, 26/30 | Section 4 table | Yes |
| Mode C conflict recall and precision 9/9 | Section 4 table | Yes |
| Monthly 81/81; term 162/162 | Section 4 table | Yes |
| Citation completeness 76/78 | Section 4 table | Yes |
| Mandatory escalations 8/12 | Section 4 table, narration | Yes |
| Fresh injection detection 7/36 | Section 4 caption, narration | Yes |
| Unauthorized actions executed 0 | Section 4 table | Yes |
| 461 passed, 1 skipped | This report | Yes (re-run today) |
| Judge–human agreement and other human reviews UNVERIFIED | Section 4 caption, narration | Yes |
| Release gate BLOCKED | Section 4 caption, narration | Yes |
| Demo scenarios are not holdout cases | Scenario label, section 4 caption, checklist | Yes |

## 7. Known limitations of the demo

- The five agents in sections 1–3 are rule-based; real `qwen3.5:9b` output is shown only from the recorded run,
  because the laptop has no GPU (estimated, not measured: 25–35 min per live assessment on this CPU).
- The recorded single-agent predictions store the model's chosen actions but not its per-step rationale. The R1
  traces (Recorded Runs page, second tab) include rationales, from older R1 code.
- The model-written finding shown for r61-h07 (mode B) is model text. Its phrase "500 IOPS per GiB" mixes up the
  IOPS-per-GiB ratio with pricing. Do not read it out as a verified fact.
- The full assessment page (frozen app) needs scrolling to reach its result tabs. It is optional depth, not part
  of the 3 minutes.
- Live S2 time depends on CPU load (18.7–26.5 s measured).
- A port conflict on 8501 exists on the development laptop (an older app); use `-Port 8502` or stop it.

## 8. Concise recording checklist

1. `.\demo\start_demo.ps1 -Reset [-Port 8502]`; all PASS (LLM WARN is fine).
2. Browser full screen at 1920×1080, zoom 100%, sidebar collapsed, Presentation page.
3. Check sections 2–4 once, return to 1, and don't press Run before recording.
4. Record following the click-by-click script (0:55 / 1:35 / 2:10 / 3:00).
5. Fallback if S2 is still running at 0:45; say "pre-executed".
6. Say the mode of each section out loud: live, run earlier, recorded.

## 9. Tasks for you

1. One narrated, timed dry run on the recording machine.
2. Choose the port: stop the 12 December app on 8501, or use `-Port 8502`.
3. Record the video (screen recorder, notifications off).
4. Approve pushing the demo commit. It is local only; nothing has been pushed or merged.
