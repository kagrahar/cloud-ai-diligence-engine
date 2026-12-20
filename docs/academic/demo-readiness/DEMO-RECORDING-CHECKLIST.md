# Demo recording checklist

Tick each line on the day of recording.

## The day before

- [ ] `git status`: on `feature/academic-submission` (or the approved branch); no changes under `src/`, `data/`,
      `evals/`.
- [ ] Do one **narrated dry run** with the click-by-click script and a stopwatch; adjust the narration, not the
      app, if a segment overruns.
- [ ] Decide the port: stop the old app on 8501, or plan to use `-Port 8502`.

## 15 minutes before

- [ ] Close other heavy programs (the live S2 run is CPU-bound; 19–27 s measured).
- [ ] Turn off notifications (Windows Focus Assist) and hide the desktop and taskbar clutter.
- [ ] `.\demo\start_demo.ps1 -Reset` (or `-Reset -Port 8502`). Wait for:
  - every preflight row PASS, except LLM health WARN;
  - "S2 … PASS", "S3 … PASS", "S4b … PASS";
  - "URL: http://localhost:…".
- [ ] Open the URL in the recording browser, full screen (F11), zoom 100%, at 1920×1080.
- [ ] Sidebar collapsed (the `>>` at the top left). Top navigation shows **Presentation** selected.
- [ ] Click through sections 2, 3 and 4 once. Each shows its banner (PRE-EXECUTED, PRE-EXECUTED, RECORDED) and
      data, with no "Not prepared yet". Then return to section 1.
- [ ] Do **not** click "Run the S2 assessment now" before recording. If you did, reload the page (F5): section 1
      returns to its start state.
- [ ] Do not click "Attempt to approve" before recording (it records nothing, but keep the run clean).

## Recording (3:00)

- [ ] 0:00–0:55 Section 1: Run S2 live → conflicts → evidence and costs → DRAFT. If still running at 0:45, use
      **Fallback** and say "pre-executed".
- [ ] 0:55–1:35 Section 2: three alternatives, monthly and 36/60-month estimates, "estimates, not quotes".
- [ ] 1:35–2:10 Section 3: withheld evidence → ESCALATED → reasons → **Attempt to approve** → refused.
- [ ] 2:10–3:00 Section 4: say "RECORDED"; r61-h07 across A/B/C; the evaluation table; r61-h22 known failure;
      release gate BLOCKED.

## Say, and do not say

- Say: "live on this laptop" (section 1), "run earlier on this laptop" (sections 2–3), "recorded Colab run,
  replay" (section 4), "synthetic", "estimates of known components, not quotes", "draft for human review",
  "release gate blocked".
- Do not say: "AI agents reasoned" about sections 1–3 (rule-based agents, deterministic tools); "live LLM" about
  section 4; "production-ready"; that the demo scenarios are evaluation results.

## After recording

- [ ] Watch the recording at full screen: banners readable, numbers readable, no personal windows visible.
- [ ] Stop the app (Ctrl+C). Optionally `.\demo\start_demo.ps1 -Reset -CheckOnly` to leave a clean store.
