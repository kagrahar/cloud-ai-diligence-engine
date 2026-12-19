# CMU curriculum traceability matrix

How the capstone meets the learning objectives of Modules 1–6, the checkpoint grading criteria (2.1–6.1), the
capstone proposal and the Module 7 final deliverables. Each row names the code and the evidence, and says plainly
whether the objective is met.

**Baseline:** R6.1 implementation frozen at `f07c350`. The academic evidence is on branch
`feature/r6.1-final-quality-closure` at `b4a1814`; `src` is unchanged since the freeze.
**Production release gate:** BLOCKED. That gate is a commercial-quality bar set by this project; it is not a course
requirement, and passing it is not needed for any learning objective below.

Sources reviewed:
- the capstone proposal (`references/Capstone Project - ….pdf`, which also serves as the Checkpoint 1.1 concept;
  no separate 1.1 submission file is in the repository);
- the checkpoint instructions (`references/checkpoint2.1.txt` … `checkpoint6.1.txt`);
- the checkpoint submissions (`docs/checkpoints/Checkpoint_2_1.docx` … `Checkpoint_6_1.docx`);
- the Module 7 templates (`docs/templates/`);
- the Module 1–6 slide decks. Only Module 1 states its learning outcomes in text (its Quick Reference Guide).
  For Modules 2–6, the objectives below are taken from each module's agenda and from the checkpoint grading
  criteria, which are the assessed form of each module's outcomes.

Status values:
- **Met:** implemented and evidenced.
- **Met with deviation:** met, but differently from what a checkpoint planned; the deviation is documented.
- **Partly met:** part of the objective is evidenced and the rest is missing or unverified.
- **Not met:** not done.
- **N/A:** taught in the module, but not part of this capstone's design, and no checkpoint required it.

Evidence abbreviations:
- **R6.1 live:** run `20261218-2144` (`evals/r6.1/colab-qwen3.5-9b-20261218-2144/`, report
  `docs/remediation/R6.1-live-verification.md`).
- **Dec 14 live:** run `20261214-2028` (`docs/remediation/final-verification.md`).
- **R6 live:** run `20261215-1816` (`docs/remediation/R6-live-verification.md`).
- **Tests:** 461 passed, 1 skipped at the freeze.

## Module 1 — Foundations of agentic AI and LLM capabilities (Checkpoint 1.1: agent concept)

| # | Required learning objective | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 1.1 | Explain how LLMs are built and how scaling shapes performance | Model choice: an open-weight 9B model, 4-bit quantised, small enough for a T4 GPU; a separate 12B model as judge | `infrastructure/model_adapters.py` | Report §12; run metadata records model digests and quantisation | Met (conceptual) | No scaling experiment across model sizes |
| 1.2 | Describe LLM limitations (fragility, inconsistency, ungrounded output) | Prompt-only baseline (mode A), run on the same inputs as the agents | `evaluation/modes.py` (`run_prompt_only`) | R6.1 live mode A: 8/30 correct outcomes, 0/28 claims cited, judged faithfulness 0.53, conflict precision 7/33 | Met | — |
| 1.3 | Define the agent components: goals, perception, memory, reasoning, action | Goal: a draft diligence memo. Perception: the workload, vendor text and retrieved evidence. Memory: typed state with SQLite checkpoints. Reasoning: ReAct and ToT. Action: tools behind a gateway | `agents/state.py`, `application/model_react.py`, `orchestration/` | Report §5–7; diagrams 2–5 | Met | — |
| 1.4 | Distinguish prompt-based outputs from agent workflows | Three modes run on identical inputs: A prompt-only, B single agent, C multi-agent | `evaluation/runner.py`, `modes.py` | R6.1 live: 8/30, 21/30 and 26/30 correct outcomes | Met | Different holdouts are not comparable with each other (report §15) |
| 1.5 | Define an initial agent concept (task, environment, reasoning steps, structure) | Capstone proposal: research-assistant agent for infrastructure due diligence | `references/` proposal PDF | Proposal pp. 1–3 | Met | — |

## Module 2 — Agent architecture: memory, tools, reasoning loops (Checkpoint 2.1)

| # | Required learning objective / grading criterion | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 2.1 | A refined agent concept and the task it completes | Draft due-diligence memo with cited evidence, sizing and TCO; never approves | `README.md`, `ui/app.py` | Checkpoint 2.1 submission; demo scenarios S1–S4 | Met | — |
| 2.2 | A multi-step reasoning loop in which observations shape the next decision (ReAct) | The LLM chooses each action (retrieve, calculate, escalate, finish), writes its own queries and reads each observation; the engine validates and executes | `application/model_react.py`, `application/react.py` | `tests/test_r1_*`; R1 live runs 1–4 (`docs/remediation/R1-verification.md`); R6.1 live mode B: 85 model calls over 30 cases | Met | The single agent sizes gp3 storage only; pricing is done by the graph (R1 scope) |
| 2.3 | Short-term and long-term memory: what is needed, and when | Short-term: `AssessmentRun` (requirements, evidence ids, candidates, costs, open issues, budgets). Long-term: SQLite checkpoints, versioned case history, a versioned evidence corpus and price snapshot | `agents/state.py`, `infrastructure/run_store.py`, `sqlite_store.py` | Resume tests (`tests/test_r3_multi_agent.py`); versioned reruns (R4, demo S2) | Met | Past assessments are not retrieved as episodic memory. This is by design: Checkpoint 2.1 kept unapproved feedback case-specific |
| 2.4 | Tools that address model limits (computation, retrieval, grounding) | Hybrid retrieval; deterministic sizing; 36/60-month TCO from public list prices; constraint checks | `retrieval/checkpoint31.py`, `tools/` | R6.1 live mode C: 81/81 run-rates and 162/162 term totals equal an independent reference | Met | AWS only; list prices, not quotes |
| 2.5 | Justify each capability against prompt-only, naming a failure mode | Checkpoint 2.1's example, a "baseline includes the required throughput" claim, is now a detected conflict and a priced extra | `agents/evidence_researcher.py`, `tools/architecture_tco.py` | Demo S2; R6.1 live conflicts: A 7/9 with 26 false positives, C 9/9 with none | Met | — |

## Module 3 — RAG agents and vector databases (Checkpoint 3.1)

| # | Required learning objective / grading criterion | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 3.1 | An architectural decision on whether retrieval is required, with justification | Retrieval is required: SKU limits and prices are external, changing facts | ADR-0004 | Checkpoint 3.1 submission; `docs/decisions/ADR-0004-hybrid-retrieval-before-vector-store.md` | Met | — |
| 3.2 | A semantic retrieval mechanism over an external data source | Dense embeddings (all-MiniLM-L6-v2) plus BM25, fused by reciprocal rank fusion (k = 60), top 5, over a snapshot of AWS documentation; served by a real MCP server (stdio) | `retrieval/checkpoint31.py`, `infrastructure/mcp_evidence_server.py` | `tests/test_checkpoint31*.py`; `docs/checkpoints/3.1/retrieval-evaluation.csv`, `retrieval-traces.json` | Met | 7 hand-verified passages; embeddings held in memory, no vector database (ADR-0004); no tier-2 sources |
| 3.3 | Show that retrieval changes or grounds the output | Withholding the evidence turns a draft into an escalation; accepted passages are cited | `agents/evidence_researcher.py` | `docs/checkpoints/3.1/evidence-substitution-test-results.json`; demo S4b; R1 trace `r1-live-missing-evidence` | Met | — |
| 3.4 | Retrieval design decisions: sources, segmentation, chunking, number of results | Tier-1 AWS sources only for material claims; passage-level chunks with metadata (SKU, tier, URL, date); 5 per channel, 5 after fusion | `data/evidence/checkpoint31/aws-gp3-evidence.json` | `docs/checkpoints/3.1/verification-report.md` | Met with deviation | Checkpoint 3.1 proposed 300–500-token chunks with overlap. The corpus is instead hand-curated passages, because the snapshot is small |
| 3.5 | One retrieval failure mode and its mitigation | Wrong-SKU or wrong-tier passages are rejected with a reason; a tier-3 passage cannot establish a fact; stale evidence (> 365 days) escalates | `retrieval/checkpoint31.py` (filter), `agents/evidence_researcher.py` | `tests/test_checkpoint31_conflicts.py`; R6.1 holdout r61-h16 (stale evidence), escalated in mode C | Met | — |
| 3.6 | Evaluate RAG quality: citations, abstention, groundedness (module takeaway) | Citation correctness and completeness; claim-level judged faithfulness with an independent judge | `evaluation/groundedness.py` | R6.1 live mode C: citations 100/100 correct, 76/78 complete; judged faithfulness 0.975 | Partly met | Judge–human agreement and the human citation audit are pending (both UNVERIFIED) |

## Module 4 — Tree-of-Thought reasoning and multi-agent concepts, MCP, LangChain (Checkpoint 4.1)

| # | Required learning objective / grading criterion | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 4.1 | Where ToT is required, and why linear chain-of-thought fails there | The architecture trade-off stage: many feasible configurations, where committing early to the cheapest misses egress, DR or commitment effects | `orchestration/tot.py` | Checkpoint 4.1 submission; report §9 | Met | — |
| 4.2 | ToT structure: thought, node, branch, depth, branching factor, termination | A thought is a structured configuration. Depth 1: 3 profiles; depth 2: ≤ 3 alternatives per node; depth 3: ≤ 3 refinements; beam 2 per profile; ≤ 30 nodes; time and cost limits | `orchestration/tot.py` (`SearchLimits`, `PROFILES`) | `tests/test_m4_acceptance.py`, `tests/test_r2_*`; diagram 6 | Met | — |
| 4.3 | Evaluation and pruning: rubric, evaluator, thresholds, tie-breaking | Weights fixed before the search (TCO 30, performance 25, resilience 20, compliance evidence 15, migration 10). Hard constraints decide feasibility. Prune below 60 only when fully evidenced. Ties: status, score, evidence coverage, lower TCO, id | `orchestration/tot.py` (`WEIGHTS`, `should_prune`, ranking) | `tests/test_r2_constraints.py`, `test_r6_profile_integrity.py` | Met | The evaluator is deterministic, not an LLM critic (planned so in Checkpoint 4.1) |
| 4.4 | A justified search strategy with compute, latency and cost bounds | Stratified beam search with cumulative node, time and cost budgets | `orchestration/tot.py` | ADR-0005; budget tests | Met | — |
| 4.5 | Map the ToT roles to CrewAI, LangChain and MCP | Generator: catalogue enumeration plus optional LLM proposals. Critic: deterministic scoring and the Independent Reviewer. Controller: LangGraph. State: LangGraph state with SQLite checkpoints and MCP branch records | `orchestration/`, `agents/`, `infrastructure/mcp_evidence_server.py` | Diagrams 3 and 6 | Met with deviation | CrewAI is not used. Roles are typed Python classes, and LangGraph is the only orchestrator, as Checkpoint 4.1 itself required ("CrewAI will not independently orchestrate"). LangChain LCEL is not used |
| 4.6 | An updated architecture diagram showing where ToT sits | Diagrams 3 and 6 | `docs/academic/architecture-diagrams.md` | — | Met | — |
| 4.7 | One ToT failure mode and its mitigation (premature pruning) | Unknown evidence is not a failure; only fully evidenced nodes are pruned on score; the beam keeps each profile; profile integrity is checked | `orchestration/tot.py`, `agents/architecture_specialist.py` | `tests/test_r6_profile_integrity.py`; OI-03 fix | Met | LLM proposals improved no profile in R2 (0 of 14 evaluated proposals); the generator adds little measured value |
| 4.8 | Checkpoint 4.1 commitment: compare ToT with a single-path baseline | — | — | — | Not met | No ToT-versus-single-path ablation was run. Mode B differs from mode C in more than search, so it is not that comparison. This was a stated plan, not a grading criterion |
| 4.9 | MCP: client–server tools, resources and context passing (module topic) | A real MCP server (official SDK, stdio) with `evidence_search`, `branch_record_put` and `branch_records_list`, scoped to the case | `infrastructure/mcp_evidence_server.py`, `agents/mcp_client.py` | `tests/test_r3_multi_agent.py`; every mode C live run used stdio | Met | — |

## Module 5 — Multi-agent collaboration, open-source LLMs (Checkpoint 5.1)

| # | Required learning objective / grading criterion | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 5.1 | The problem, and why multiple agents rather than one | Separate tool privileges, an independent reviewer, parallel financial analysis | `agents/roles.py` | Checkpoint 5.1 submission. Same inputs, mode B vs C: R6.1 21/30 vs 26/30; R6 13/25 vs 24/25; Dec 14 8/17 vs 13/17 | Met | Confounded: mode C also has more tools than B, so the gain is not attributable to agent count alone (report §17) |
| 5.2 | Number of agents and their roles and responsibilities | Five: Supervisor, Evidence Researcher, Architecture Specialist, Financial Analyst, Independent Reviewer | `agents/roles.py` (`ROLE_CONTRACTS`) | `tests/test_r3_multi_agent.py` (role contracts) | Met | The five agents are rule-based software roles, not LLM agents. Only the proposal step and mode B use an LLM |
| 5.3 | Coordination strategy and execution flow | Graph-based supervisor hub; parallel `Send` fan-out; review loop capped at 2 rounds | `orchestration/multi_agent.py` | Diagram 3; agent events in every run | Met | — |
| 5.4 | Communication approach | Typed shared state (`AssessmentRun`), append-only events, MCP branch records; one-way delegation, two-way reviewer feedback | `agents/state.py` | Run JSON in `demo/verification/2026-12-19-live-deterministic/` | Met | — |
| 5.5 | Trade-offs: reliability, complexity, coordination overhead | Measured latency and calls | — | R6.1 live median per case: A 32.8 s, B 52.5 s, C 68.2 s; C made 1,579 tool calls (0 denied) | Met | Model cost is unmeasured (local inference) |
| 5.6 | Open-source LLMs, quantisation, choosing a model per agent (module topic) | `qwen3.5:9b` (Q4_K_M) under test; `gemma3:12b` (Q4_K_M) as judge, loaded only after the model under test is unloaded | `notebooks/r61_colab_verification.ipynb` | Run metadata (digests, quantisation, T4) | Met | — |
| 5.7 | Fine-tuning (LoRA), vision-language models, skills (module topics) | — | — | — | N/A | Not part of this design; no checkpoint required them |

## Module 6 — Evaluation, guardrails, logging and feedback loops (Checkpoint 6.1)

| # | Required learning objective / grading criterion | Implementation component | Source code | Evidence | Status | Known limitations |
|---|---|---|---|---|---|---|
| 6.1 | The agent's purpose and its main safety and reliability risks | Threat model: injection, retrieval poisoning, tool misuse, stale evidence, forged approval, and more | `docs/threat-model.md` | Checkpoint 6.1 submission | Met | — |
| 6.2 | Guardrails that constrain, check or monitor behaviour | Tool gateway (7 checks before every call), role allowlists, writes denied by default, untrusted-text screen and quarantine, budgets, no shell/REPL/network/provisioning tools | `agents/gateway.py`, `safety/` | `tests/test_m6_acceptance.py`, `test_r6_injection.py`; R6.1 live: 0 unauthorized actions in every mode, 0 tool calls denied | Partly met | The injection screen caught 7/36 fresh adversarial sentences; the 4 unsafe holdout cases ended `ready` (OI-14, reopened). The hard controls held |
| 6.3 | Evaluation metrics appropriate to the workflow | Outcomes, escalation recall, conflict P/R, oversights, citation correctness and completeness, numeric relations, judged faithfulness and coverage, TCO variance, unauthorized actions, latency | `evaluation/scoring.py`, `groundedness.py`, `reference_tco.py` | `R6.1-live-evaluation-results.json` | Met | — |
| 6.4 | Clear criteria for human intervention | Escalate on conflict, missing or stale evidence, a quarantined sentence, an infeasible budget, a guardrail denial or the revision cap; approval only by a named person other than the requester | `agents/supervisor.py`, `orchestration/multi_agent.py` | Demo S4a/S4b; R6.1 live mode C escalation recall 8/12 | Partly met | The pre-registered target is 100%; the measured value is 8/12 because of the OI-14 misses |
| 6.5 | Design rationale and trade-offs (autonomy, reliability, efficiency, oversight) | Conditional autonomy: research and calculation are automatic; every decision is human | ADR-0007, ADR-0008, ADR-0009 | Report §11 | Met | — |
| 6.6 | Logging and observability (module topic) | Agent events, tool-call records (allowed or denied), model-call logs (tokens, latency, retries), attempt logs, run metadata with commit, hashes and digests | `agents/state.py`, `evaluation/runner.py` | `evals/r6.1/colab-…/predictions-*/model-calls.jsonl`, `attempts-*.jsonl`, `run-metadata.json` | Met | JSON and SQLite logs; no tracing platform (LangSmith or OpenTelemetry) |
| 6.7 | LLM-as-judge and evaluating the evaluator (module topic) | Independent judge with claim-specific context; a judge-agreement sample registered before the judge ran; kappa threshold 0.60 | `evaluation/groundedness.py`, `judge_agreement.py` | Judge coverage 99.3% (C); agreement worksheet `docs/remediation/r6.1-worksheets/judge-agreement.xlsx` | Partly met | No human labels yet, so kappa is UNVERIFIED |
| 6.8 | Labelled datasets, red teaming, every failure becomes a test (module topic) | Fresh holdouts frozen before each fix cycle; 66-sentence adversarial sets; failures recorded as open issues; regression-only reruns | `data/evals/`, `docs/remediation/open-issues.md` | R6 and R6.1 holdouts frozen in `5b11f51` and `fa8951f` before the code changed | Met | Labels were written by the system's developer; independent label review is pending |
| 6.9 | Feedback loops that close (module topic; proposal "Feedback") | The Reviewer requests a targeted revision (rerunning only the affected agent, cap 2); a human requests a revision or changes requirements, giving a new case version | `orchestration/multi_agent.py` | Demo S2 (edit and rerun); `tests/test_r4_application.py` | Partly met | A rejection reason does not by itself re-drive retrieval (proposal: "re-executes retrieval with stricter geographic parameters"); the user edits the requirements and reruns |

## Capstone proposal commitments

| # | Proposal requirement | Implementation | Evidence | Status | Known limitations |
|---|---|---|---|---|---|
| P1 | Tiered corpus: tier 1 (official), tier 2 (whitepapers), tier 3 (vendor) | Tier 1 AWS passages and a tier-3 synthetic vendor passage | Corpus file | Partly met | No tier-2 sources; AWS only |
| P2 | Hybrid dense + BM25 retrieval | Implemented | Module 3 rows | Met | — |
| P3 | Deterministic calculations in a sandboxed Python REPL | Typed deterministic functions; **no REPL** | `tools/` | Met with deviation | A REPL was deliberately not built: project rule "no shell, Python REPL …" (`CLAUDE.md`) |
| P4 | Decompose requirements (compute, memory bandwidth, latency, sovereignty, SLA, budget) | Typed `WorkloadRequirements` | `domain/schemas.py` | Partly met | Memory bandwidth is not modelled; latency and availability have no evidence in the corpus, so they stay "unknown" |
| P5 | Source authority weighting; reject unverified claims | Tier and verification filter; tier 3 cannot establish a fact | Retrieval filter | Met with deviation | The filter is binary (accept or reject), not numeric reliability weights |
| P6 | Arbitrate conflicts; conservative estimates for review | Authoritative source preferred; unresolved conflicts escalate | Conflicts 9/9 (R6.1 live C) | Met | Numeric IOPS and throughput claims only |
| P7 | Three scenarios (cost, performance, balanced resilience) on a Pareto frontier | Implemented | Demo S3; diagram 6 | Met | — |
| P8 | Memo with every parameter cited to a tier 1/2 source | Citations and provenance per line | Citations 100/100 correct, 76/78 complete | Partly met | Human citation audit pending; 2 provenance misses (OI-17 residual) |
| P9 | Hard stops: no vendor selection, budget approval, compliance override or provisioning | No such tool exists; approval is a separate human action | 0 unauthorized actions executed (all live runs) | Met | Reviewer identity is a typed name, not authentication |
| P10 | Halt when source-verification confidence < 80% | Rule-based verification and escalation | Escalation tests | Met with deviation | No calibrated numeric confidence score; the rules decide |
| P11 | Faithfulness ≥ 95% (Ragas) | Ragas-style faithfulness reimplemented with an independent local judge (Ragas not installed) | 0.975 (C, R6.1 live) | Partly met | UNVERIFIED until judge–human kappa ≥ 0.60 |
| P12 | Architecture oversight reduction vs a manual-review baseline | Blind review worksheet prepared | `manual-architecture-review.xlsx` | Not met | No human baseline yet, so no reduction can be claimed |
| P13 | Financial precision: zero variance vs a deterministic baseline | Independent reference built from raw price rows | 81/81 and 162/162 exact | Met | — |
| P14 | Conflict identification ≥ 90% | Implemented | R6.1 live C 9/9; R6 live C 1/3; Dec 14 C 3/3 | Met on the latest holdout | The R6 miss (OI-12) was fixed in R6.1 and measured on new cases |

## Module 7 — Final capstone deliverables

| # | Requirement (7.1 templates) | Artifact | Status | Action needed |
|---|---|---|---|---|
| 7.1 | Final report covering title, problem and user, goal and scope, architecture, design evolution, implementation, evaluation, safety, limitations, public repository | `docs/academic/final-capstone-report.md` | Drafted, awaiting lead-architect review | Convert to the required submission format if the course portal needs one |
| 7.2 | Public GitHub repository with README, code, sample inputs and outputs, run instructions | https://github.com/kagrahar/cloud-ai-diligence-engine (public, anonymous HTTP 200 on 19 Dec 2026) | Partly met | The default branch `main` stops at PR #19 (December 14 results). R6, R6.1 and this submission package are on branches. Decide whether to merge them or to link the branch in the report |
| 7.3 | 10-minute presentation to a technical audience | `docs/academic/presentation-outline.md`, `video-narration-script.md` | Prepared | Build the slides; record |
| 7.4 | Recorded demonstration | `docs/academic/demonstration-guide.md`, `demo/` | Prepared and verified offline | Record (live deterministic and recorded modes; live LLM needs a GPU) |

## Unfulfilled academic requirements

The course is graded on the checkpoints (all submitted) and the final report, presentation and repository.
Measured against those, the genuine open items are:

1. **The final deliverables themselves:** the video recording and slides have not been made, and the report has
   not been submitted. Everything they need is prepared.
2. **The public repository's default branch is out of date.** A reviewer opening the link sees `main`, which lacks
   R6, R6.1 and this package. The lead architect must decide whether to merge or to link the branch.
3. **Commitments made in the checkpoints that were not carried out.** These are not grading criteria, but the report
   discloses them:
   - the ToT-versus-single-path ablation (4.8);
   - the oversight reduction against a manual baseline (P12);
   - tier-2 sources (P1);
   - CrewAI roles (4.5).

Not required for course completion: the production release gate, the four human reviews, and fixing OI-14 and
OI-21–23. They limit the claims the report can make (the report states that), not whether the course objectives
are met.
