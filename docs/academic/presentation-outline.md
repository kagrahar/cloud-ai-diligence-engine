# Presentation outline (10 minutes, technical audience)

Follows the Module 7.1 presentation template (opening, why it matters, architecture, key decisions, evaluation,
repository, closing reflection) and adds the demonstration. Check the final CMU submission instructions for the
exact length and format before recording. Timings add up to about 9.5 minutes. The narration for each slide is in
[video-narration-script.md](video-narration-script.md).

Principle for every slide: show the comparative evaluation; never claim production readiness. The release gate
is BLOCKED.

| # | Slide | Content (on the slide) | Source of every figure | Time |
|---|---|---|---|---|
| 1 | **Title** | "CloudDiligence AI: evidence-grounded, human-gated due diligence for cloud and AI infrastructure". Name, programme, date. Repository link. | — | 0:15 |
| 2 | **The problem** | Vendor proposals mix verified specs, optimistic claims and omissions. Three examples: a "baseline" that is a maximum; egress left out of a total; 6-hour snapshots against a 1-hour RPO. Users: architects, FinOps, review boards. | Holdout scenarios (synthetic) | 0:45 |
| 3 | **What the system does, and does not** | Input → evidence → alternatives → TCO → review → **draft** memo → human. Hard stops: no provisioning, vendor selection, budget approval, self-approval. | README, proposal | 0:30 |
| 4 | **Architecture: a hybrid agentic system** | Component diagram (architecture-diagrams.md, diagram 2). Table: what the LLM decides vs what deterministic tools decide (report §5.1). | Code | 1:00 |
| 5 | **Course concepts in the build** | ReAct (M2) → hybrid RAG over MCP (M3) → bounded ToT (M4) → five-role LangGraph (M5) → guardrails, human gate, LLM-as-judge (M6). One line each, with the file. | curriculum-traceability.md | 0:45 |
| 6 | **Key design decisions** | 1. Numbers only from tools. 2. Typed claims, summary rendered from state. 3. Untrusted vendor text is data. 4. Deny-by-default tools. 5. Fresh holdout frozen before each fix. | ADR-0001…0009 | 0:45 |
| 7 | **Demo (recorded screen)** | Preflight → S1 assessment (trace, citations, 3 alternatives, TCO, Pareto) → S2 conflict → S4a/S4b escalation → edit and rerun → RECORDED replay. Banner visible on every page. | demo/verification/2026-12-19-live-deterministic | 3:00 |
| 8 | **Evaluation design** | Same 30 synthetic inputs in three modes: A prompt-only, B single ReAct agent, C multi-agent. Labels hidden from prediction. Independent reference TCO; independent judge (`gemma3:12b`). | report §13 | 0:30 |
| 9 | **Results: the comparison** | Table: correct 8/30 · 21/30 · 26/30; conflict precision 7/33 · 3/7 · 9/9; numeric relation 133/186 · 199/202 · 525/525; term totals C 162/162; unauthorized actions 0 · 0 · 0. | R6.1-live-evaluation-results.json | 0:45 |
| 10 | **What failed, and what we learned** | Injection screen 7/36 on fresh wording; escalation recall 8/12; four unsafe cases ended `ready` (no action executed). Judge unverified; human reviews pending. Different holdouts are not comparable. | open-issues.md | 0:45 |
| 11 | **Repository and reproduction** | Branches, frozen commit, notebook, demo commands, evidence folders. | ACADEMIC-SUBMISSION-READINESS.md | 0:15 |
| 12 | **Closing reflection and next steps** | Put each decision where it can be checked. Next: intent-based injection classification, typed vendor claims, human reviews, ToT ablation. Research prototype, not a product. | report §18–19 | 0:30 |

## Slide-building notes

- Use the Mermaid diagrams in [architecture-diagrams.md](architecture-diagrams.md) (render them in any Mermaid
  viewer, or GitHub's Markdown preview, and export as images).
- Put "SYNTHETIC data" in the footer of every results and demo slide.
- On slide 9, show all three columns; do not show mode C alone.
- On slide 10, use the exact numbers; do not round 7/36 to a percentage without the fraction.
- Do not show the December 14 or R6 numbers next to R6.1 as an improvement trend: they are different holdouts.
  If asked, explain why (report §15).
