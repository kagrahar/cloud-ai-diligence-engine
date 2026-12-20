# Demo rehearsal results

19 December 2026 (evening, US Eastern; 20 December UTC). Development laptop: Windows 10, i7-4770, 24 GB RAM, no
usable GPU, Python 3.14.7, Streamlit 1.68.0. Branch `feature/academic-submission`, commit `4e4b262` plus the
uncommitted demo-only changes described in the readiness report. `src/` tree `c542e8b9cb35…` (equal to the
R6.1 freeze).

## What was rehearsed, and how

| Rehearsal | Method | Result |
|---|---|---|
| Browser rehearsal 1 | Real headless Chrome (DevTools protocol) at 1920×1080 against the running app (first start): real clicks in the click-by-click order, real-time waits, screenshots | All steps OK |
| App restart | Stopped the server; checked the port was free and no process was left; started it again with the launcher | Healthy after 36 s (first start: 39 s) |
| Browser rehearsal 2 | Same script against the restarted app, after the layout fixes | All steps OK |
| AppTest rehearsals 1 and 2 | Streamlit AppTest, in-process: every section, the approval attempt, the known-failure case, navigation to the recorded replay and the full assessment page | No exceptions |
| Reset and re-preparation | `demo/prepare_demo.py` (deletes only demo files in `.data/`, then re-executes S2, S3, S4b) | All checks PASS |

**Not rehearsed by machine:** a narrated, human-paced run with a screen recorder. The step timings below are
machine timings; narration determines the real pace. One human dry run on the recording machine is still
required (see the checklist).

## Timings (seconds)

| Step | Browser 1 | Browser 2 (after restart) | AppTest 1 / 2 | Budget in the script |
|---|---|---|---|---|
| Load the Presentation page | 5.8 | 6.3 | 4.4 / 4.0 | before recording |
| **S2 live: click Run → results shown** | **26.5** | **24.6** | 21.2 / 20.7 | 25 s wait inside a 55 s segment |
| Switch to S3 (pre-executed) | 0.3 | 0.3 | 0.1 | 40 s segment |
| Switch to S4b + approval attempt refused | 0.5 | 0.5 | 0.1 | 35 s segment |
| Switch to the recorded section | 0.3 | 0.3 | 0.1 | 50 s segment |
| Select the known failure r61-h22 | 0.3 | 0.3 | 0.1 | within the recorded segment |
| Whole click path (machine time, no narration) | 53.7 | 53.5 | — | 180 s |

Other measured S2 executions of the same frozen graph:
- `run_scenarios.py`: 19.8 s;
- preparation runs: 22.4 s and 24.6 s;
- the 19 December morning verification: 18.7 s.

Range observed: **18.7–26.5 s**. The live S2 run fits the 55 s segment with about 25 s of narration over the agent
event stream. Rule in the script: if it is still running at 0:45, switch to the pre-executed fallback and say so.

## Scenario outcomes

| Scenario | Shown as | Outcome in rehearsal | Same as earlier verified results? |
|---|---|---|---|
| S2 vendor claim | LIVE-DETERMINISTIC (fallback: PRE-EXECUTED) | `awaiting_human` (DRAFT); 4 conflicts: 16000 vs 3000 IOPS and 1000 vs 125 MiB/s (proposal), 6000 vs 3000 and 250 vs 125 (corpus vendor passage), all `authoritative_source_preferred`; 4 tier-1 passages cited; 53 tool calls, 0 denied; candidates $1,486.29 / $1,722.05 / $3,061.60 per month | Yes: identical figures; only the run time differs |
| S3 trade-off | PRE-EXECUTED | `awaiting_human`; cost single-AZ **$1,572.31**, performance single-AZ **$1,808.06**, balanced-resilience cross-region warm standby (DR us-west-2) **$2,988.73** per month; 36-month $56,603.14 / $65,090.29 / $107,758.29; 60-month $96,994.56 / $108,483.81 / $179,487.93; all `conditional`; 30 configurations evaluated, Pareto front of 5 | Yes: the expected monthly estimates are reproduced by execution, not typed in |
| S4b missing evidence | PRE-EXECUTED | `escalated`; reasons include "critical evidence missing: baseline_performance:gp3"; approval attempt refused: "only a reviewed draft awaiting human review can be approved (status escalated)"; nothing recorded (status still `escalated`, no decision) | Yes ($1,466.29 / $1,682.05 / $3,021.60, as in the morning verification) |
| Recorded r61-h07 | RECORDED | A `escalated` (label ready), B `ready` (matches), C `ready` (matches); B's model-chosen actions: observe → retrieve_evidence → calculate_sizing → finish; C: 6 model proposals, 6 accepted | Read from the saved files, unchanged |
| Recorded r61-h22 (known failure) | RECORDED | A `escalated`, B `ready`, C `ready` (label blocked) | Unchanged; this is the OI-14 failure |

The R6.1 headline table on the recorded section is read from `R6.1-live-evaluation-results.json`, not typed in.
It showed:
- correct outcomes 8/30, 21/30, 26/30;
- mode C conflict recall and precision 9/9;
- monthly costs 81/81 and term costs 162/162;
- citation completeness 76/78;
- mandatory escalations 8/12;
- unauthorized actions executed 0;
- injection detection 7/36 (1/30 false positives);
- release gate BLOCKED;
- 90 attempts recorded.

## Warnings and errors observed

- No Streamlit exceptions in any rehearsal.
- The LLM health indicator reports "model not installed" (`qwen3.5:9b` is not pulled on this laptop). This is
  expected; no section of the 3-minute demo needs it.
- Port 8501 is held by an older Streamlit process (the plain R4 app, started 12 December). The rehearsals used
  port 8502. The launcher now refuses a busy port with a clear message.
- First start printed an "External URL", meaning Streamlit made a network lookup and exposed the app on the LAN.
  Fixed by binding to localhost (`--server.address localhost`); the restart showed only `http://localhost:8502`.
- Layout issues found in screenshots and fixed (demo wrapper only):
  - duplicated evidence rows (one per evidence need);
  - a cut-off 60-month column in section 1;
  - cut-off constraint columns in section 2, moved into an expander.
- The full assessment page (the frozen app) opens on its input form, with the result tabs below it. It is kept
  out of the 3-minute path.

## Screenshots (1920×1080, browser rehearsal 2)

`screenshots/01-section1-start.png`, `03-section1-results.png`, `04-section1-results-lower.png`,
`05-section2.png`, `06-section3-refused.png`, `07-section4.png`, `09-known-failure.png`. Step logs:
`browser-rehearsal-run1.json`, `browser-rehearsal-run2.json`. Some screenshot names in run 1's log were not copied
(intermediate frames).
