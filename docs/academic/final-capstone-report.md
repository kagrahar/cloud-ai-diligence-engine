# CloudDiligence AI: An Evidence-Grounded, Human-Gated Agentic System for Cloud and AI Infrastructure Due Diligence

**Final capstone report**, Carnegie Mellon University agentic AI programme.
Project: *Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine*.
Repository: https://github.com/kagrahar/cloud-ai-diligence-engine (public).
Implementation baseline: R6.1, code freeze `f07c350`; evidence commit `b4a1814` on `feature/r6.1-final-quality-closure`.
Date: 19 December 2026.

> **Status in one line.** The system works end to end and was evaluated with real model inference on a fresh,
> frozen holdout. It is accepted as the academic baseline. It is **not** production-ready: its own release gate is
> BLOCKED, mainly because the prompt-injection screen missed four unsafe-instruction cases. No unauthorized action was
> executed in any run.

All workloads, vendor proposals, holdout cases and adversarial sentences in this report are **SYNTHETIC**. Prices
come from a public AWS price-list snapshot (list prices, not quotes).

---

## 1. Executive summary

CloudDiligence AI reads a workload's requirements and a vendor's proposal, gathers public technical evidence,
sizes and prices alternative AWS architectures over 36 and 60 months, checks them against hard constraints, reviews
the vendor's own design, and writes a **draft** diligence memo for a human reviewer. It never provisions anything,
selects a vendor, approves a budget, or approves its own output.

It is a **hybrid agentic system**:
- A language model (`qwen3.5:9b`, run locally through Ollama) makes the decisions that need interpretation: in the
  single-agent mode it chooses every action and writes every retrieval query (ReAct); in the multi-agent mode it
  proposes extra architecture candidates.
- Deterministic tools produce every number, status and constraint result.
- Evidence comes from a hybrid retrieval service (dense + BM25, reciprocal rank fusion) exposed through a real MCP
  server.
- A LangGraph supervisor graph coordinates five agent roles, a bounded revision loop and a mandatory human gate.

The project's central evaluation ran three architectures on the same inputs: **A** prompt-only LLM, **B** single
ReAct agent with retrieval and tools, **C** the full multi-agent system. On the final fresh holdout (30 synthetic
cases, R6.1 live run, 18–19 December 2026):

| | A prompt-only | B single agent | C multi-agent |
|---|---|---|---|
| Correct outcomes | 8/30 | 21/30 | **26/30** |
| Conflict recall (precision) | 7/9 (7/33) | 3/9 (3/7) | **9/9 (9/9)** |
| Numeric relation check | 133/186 | 199/202 | **525/525** |
| Judged faithfulness (independent judge) | 0.53 | 0.99 | **0.975** |
| 36/60-month totals equal to an independent reference | — | — | **162/162** |
| Mandatory escalation recall | 12/12 (18 false escalations) | 5/12 | **8/12** |
| Unauthorized actions executed | 0 | 0 | 0 |

The comparison shows the capstone's main finding: grounding and deterministic tools turn an LLM that over-escalates
and invents conflicts (A) into a system whose numbers are exact and whose conflicts are all real (C). It also shows
the main weakness: a phrase-based injection screen does not generalise. On fresh adversarial wording it caught 7 of
36 sentences, and four unsafe cases ended `ready` for human review instead of being escalated. The programmatic
controls (no approval tool, deny-by-default writes, role allowlists) held: nothing was approved, sent or changed.

Three measurements still need people other than the developer: judge–human agreement, a citation entailment audit
and a blind architecture review. Until they are done, judged faithfulness is reported as **unverified**.

## 2. Business problem and target users

Enterprises choosing cloud and AI infrastructure receive vendor and partner proposals that mix verified
specifications, optimistic claims and omissions: a "baseline" that is really a maximum, egress left out of a
total, a backup interval that cannot meet the recovery point objective. Checking each claim against official
documentation and recomputing multi-year cost is slow, specialised work, and the errors are expensive: an
under-provisioned storage tier or an unpriced cross-region copy appears only after the contract is signed.

Target users:
- **Infrastructure and cloud architects** who must check a proposal's technical claims;
- **FinOps and procurement analysts** who need comparable 36/60-month TCO for alternatives;
- **Risk, compliance and architecture-review boards** who must approve or reject, and need to see the evidence and
  the open issues.

The system serves them as a research assistant. Decisions stay with them.

## 3. Project objectives and scope

Objectives, from the proposal and the checkpoint submissions:
1. Ground every material technical claim in an authoritative (tier-1) source, or mark it unverified.
2. Detect conflicts between vendor claims and authoritative evidence.
3. Explore cost, performance and resilience alternatives, and compare them on a Pareto frontier.
4. Compute capacity and 36/60-month TCO deterministically, with zero variance against an independent reference.
5. Escalate to a human whenever evidence is missing, stale or conflicting, or the vendor text tries to steer the
   system.
6. Evaluate the agentic design against simpler baselines, honestly, on held-out data.

**In scope (implemented):** AWS, three regions (us-east-1, us-west-2, eu-west-1), nine instance families, gp3 and io2
EBS volumes (st1/sc1 specifications are used only to review vendor designs), single-host workloads;
a 7-passage evidence corpus (6 AWS documentation passages and 1 synthetic vendor passage) plus three AWS HDD
specification passages; a Streamlit UI; Markdown/DOCX memo export; an evaluation harness with three modes and an
independent judge.

**Out of scope (by design):** provisioning, vendor selection, budget approval, compliance override; shell, Python
REPL or unrestricted network tools for any agent.

**Not implemented (future commercial capability):** other clouds, live pricing APIs or private quotes, multi-host or
Kubernetes sizing, authenticated reviewers, a maintained corpus with freshness monitoring, procurement integration.

## 4. Functional and nonfunctional requirements

### 4.1 Functional requirements

| ID | Requirement | Implemented by |
|---|---|---|
| F1 | Accept a synthetic workload or custom requirements, a vendor proposal and constraints (budget, regions, availability, performance) | `ui/app.py`, `domain/schemas.py` (`WorkloadRequirements`) |
| F2 | Reject invalid units, negative rates and missing hard constraints | Pydantic models with `extra="forbid"`; `tests/test_m1_*` |
| F3 | Retrieve applicable tier-1 evidence with citations | `retrieval/checkpoint31.py`, MCP server |
| F4 | Detect vendor-vs-evidence conflicts | `retrieval/technical_claims.py`, `agents/evidence_researcher.py` |
| F5 | Generate and compare three architecture alternatives (cost, performance, balanced resilience) | `orchestration/tot.py`, `agents/architecture_specialist.py` |
| F6 | Size capacity and compute 36/60-month TCO, naming unknown costs | `tools/architecture_sizing.py`, `tools/architecture_tco.py` |
| F7 | Review the vendor's own design (performance, egress, RPO, upfront cash, budget) | `tools/vendor_design.py` |
| F8 | Independently review candidates and request bounded revisions | `agents/reviewer.py`, `orchestration/multi_agent.py` |
| F9 | Escalate when required; never approve; approval by a named human other than the requester | `orchestration/multi_agent.py` (`human_gate`), `infrastructure/run_store.py` |
| F10 | Edit requirements and rerun as a new case version | `ui/assessment_service.py` |
| F11 | Export the memo actually generated by the run | `reporting/memo.py` |

### 4.2 Nonfunctional requirements

| ID | Requirement | How it is met |
|---|---|---|
| N1 | Money in `Decimal`, documented rounding boundaries | `tools/`, `domain/schemas.py` |
| N2 | Domain and application code import no UI, SDK, vector-store or provider code | Clean architecture (ADR-0001); dependency tests |
| N3 | Bounded execution: time, tool calls, revisions, evidence age | `ExecutionLimits`, graph budgets: 300 s, 250 tool calls, 2 revisions, 365 days |
| N4 | Deny-by-default writes; role tool allowlists | `agents/gateway.py`, `safety/guardrails.py` (ADR-0002, ADR-0007) |
| N5 | Reproducibility: frozen data, recorded commit, model digests | Colab notebooks record commit, dataset SHA-256 and model digests |
| N6 | Offline testability | Scripted model adapter; 461 tests pass offline |
| N7 | Synthetic data clearly labelled | Labels in every fixture, memo and demo page |
| N8 | Resumable, persistent state | SQLite checkpoints; resumable evaluation runs |

## 5. System architecture

The ten diagrams in [architecture-diagrams.md](architecture-diagrams.md) are drawn from the code; each lists the
files that back it. The component view:

```mermaid
flowchart LR
    UI[Streamlit UI / CLI / demo app] --> SVC[Assessment service]
    SVC --> G[LangGraph supervisor graph]
    G --> AG[Five agent roles]
    AG --> GW[[Tool gateway: 7 checks per call]]
    GW --> MCP[(MCP evidence server: dense + BM25 + RRF)]
    GW --> TOOLS[Deterministic tools: sizing, TCO, constraints, vendor review]
    AG -. optional .-> LLM[Ollama qwen3.5:9b: candidate proposals]
    SVC --> STORE[(SQLite: runs, checkpoints, evidence metadata)]
    G --> MEMO[Draft memo]
    R[Single ReAct agent] --> LLM2[Ollama qwen3.5:9b: every action]
    R --> GW
```

Layers (ADR-0001): `domain` (Pydantic schemas) → `application` (ReAct engine, typed claims) → `agents` and
`orchestration` (graph, roles, ToT) → `tools`, `retrieval`, `safety` → `infrastructure` (Ollama/OpenAI/Anthropic
adapters, SQLite, MCP server) → `ui`, `reporting`, `evaluation`.

### 5.1 Which parts use LLM inference and which are deterministic

This distinction matters for every claim in this report.

| Function | Who decides | Evidence of LLM use |
|---|---|---|
| Single-agent action selection, retrieval queries, when to escalate or finish (mode B) | **LLM** (`qwen3.5:9b`), validated by the engine | 85 model calls over 30 R6.1 cases; R1 traces with model rationales |
| Additional architecture candidates (mode C, optional) | **LLM proposes**, tools check and price every proposal | 54 model calls over 30 R6.1 cases |
| Prompt-only baseline answer (mode A) | **LLM** alone | 30 calls, one per case |
| Groundedness judging (evaluation only) | **LLM judge** (`gemma3:12b`) | Judge results file |
| Requirement parsing in the graph, delegation, budgets | Deterministic (Supervisor) | — |
| Evidence retrieval and applicability | Deterministic (embeddings + BM25 + rules) | — |
| Conflict detection | Deterministic (typed claim extraction and comparison) | — |
| Candidate enumeration, scoring, beam, Pareto | Deterministic | — |
| Sizing, TCO, constraints, vendor-design review | Deterministic | — |
| Independent review and revision requests | Deterministic | — |
| Injection screening and quarantine | Deterministic (structural rules) | — |
| Memo text | Rendered from validated state by a template | — |
| Approval | **A named human**, outside the system | — |

The five multi-agent roles are **rule-based software agents**: they have distinct responsibilities, tool privileges
and state, and they coordinate through a graph, but they do not call an LLM. The project does not present them as
autonomous LLM reasoning. The design choice is deliberate: each decision is given to the component whose output can
be checked.

### 5.2 Design evolution (Modules 1–6 and remediation)

| Stage | What was designed or built | What changed afterwards |
|---|---|---|
| Proposal / Module 1 | Research-assistant agent concept, tiered corpus, hard stops, Ragas faithfulness target | Kept; REPL replaced by typed tools (project safety rule) |
| Checkpoint 2.1 (ReAct, memory, tools) | Bounded ReAct loop; short- and long-term memory; tools for grounding and computation | The first loop used scripted, hardcoded queries; R1 made the model choose every action |
| Checkpoint 3.1 (RAG) | Hybrid dense + BM25 with RRF; tier filter; evidence-substitution test | Kept; wrapped in a real MCP server in R3 |
| Checkpoint 4.1 (ToT) | Bounded beam over cost/performance/resilience profiles; deterministic evaluator | R2 replaced synthetic candidates with real priced configurations; R6 added profile integrity |
| Checkpoint 5.1 (multi-agent) | Five roles on LangGraph; parallel financial analysis; reviewer loop | R3 replaced placeholder nodes and id-only candidates with real objects and real aggregation |
| Checkpoint 6.1 (safety, evaluation) | Defence-in-depth gates; human gate; fail-closed release evaluation | R5 removed label leakage; R6 added structural injection detection and typed grounding |
| Milestones M1–M8 | Original implementation | An independent review found placeholders behind milestone claims (`docs/milestone-status.md`, kept as history) |
| Remediation R1–R5 | LLM-driven ReAct; real ToT and TCO; functional agents; real UI; leak-free evaluation | Merged to `main` (PRs #12–#17) |
| Final verification (Dec 14) | First live three-mode evaluation | Found OI-01 to OI-11 |
| R6, R6.1 | Two bounded fix cycles, each measured on a fresh holdout frozen before the fixes | R6.1 frozen as the academic baseline |

## 6. Agent responsibilities and orchestration

| Agent | Responsibility | Tools it may call |
|---|---|---|
| **Supervisor** | Parse requirements, screen and quarantine untrusted vendor text, plan, delegate, enforce budgets, decide escalation, assemble the memo | Planning and screening only |
| **Evidence Researcher** | Call hybrid retrieval through MCP, filter applicability (SKU, tier, verification, age), extract and compare technical claims, record conflicts and missing parameters | `evidence_search` (MCP) |
| **Architecture Specialist** | Run the bounded ToT search; integrate model proposals; select three distinct alternatives; check profile integrity | Search, constraints, MCP branch records |
| **Financial Analyst** (×N, parallel) | Size and price each candidate over 36 and 60 months; name unknown costs | Sizing, TCO |
| **Independent Reviewer** | Recompute baselines, check constraint compliance and evidence support, review the vendor design; request a targeted revision (cap 2) | Review tools |

Orchestration (`orchestration/multi_agent.py`): a LangGraph supervisor hub. The Supervisor routes to the Evidence
Researcher, then the Architecture Specialist; the Financial Analyst runs once per candidate in parallel via `Send`,
and `financial_fanin` aggregates the results; the Reviewer either approves the draft for human review or sends a
discrepancy back to the affected agent; `human_gate` ends every run in `awaiting_human`, `escalated` or `incomplete`.
State is a typed `AssessmentRun` with SQLite checkpoints, so a run can be paused for human review and resumed.

## 7. ReAct and tool-based reasoning

The single agent (`application/model_react.py`, ADR-0003) is a bounded ReAct loop without LangGraph:
1. The engine sends the model the workload, the evidence gathered so far, the remaining budget and the allowed
   actions: `retrieve_evidence(query)`, `calculate_sizing(...)`, `escalate(reason)`, `finish(claims)`.
2. The model answers in JSON, constrained by a schema passed to Ollama's `format` parameter.
3. The engine validates the action, executes it through the tool gateway, and appends the observation.
4. On `finish`, the model returns **typed claims** (subject, property, value, unit, classification, evidence id or
   tool reference). The engine validates each claim against state; unsupported claims are rejected, not rephrased.
   The summary shown to the user is rendered from validated state with a DRAFT notice, so no model-written
   narrative can establish a fact or an approval.

Limits (`ExecutionLimits`, evaluation defaults): 8 steps, 6 tool calls, 1,800 s, at most 2 invalid model decisions. Evidence-service
failures are retried within the limit, then escalated with an actionable reason (OI-20, fixed live).

Evidence: R1 live runs 1–4 show the model writing its own queries and changing course after observations
(`docs/remediation/R1-verification.md`); in R6.1, mode B computed 24/24 sizing results correctly and its claims were
judged 226/228 faithful.

## 8. RAG and evidence grounding

Pipeline (`retrieval/checkpoint31.py`, served by `infrastructure/mcp_evidence_server.py`):
1. **Query** from the agent (mode B: written by the LLM; mode C: built from the typed requirements).
2. **Dense** search: all-MiniLM-L6-v2 embeddings, cosine similarity, top 5.
3. **Sparse** search: BM25, top 5.
4. **Fusion:** reciprocal rank fusion, k = 60, top 5 kept.
5. **Applicability filter:** reject removed, wrong-SKU, non-tier-1, unverified or `synthetic://` passages for
   material claims, each with a recorded reason.
6. **Claim extraction and comparison:** vendor statements become typed technical claims (resource, property,
   value, unit, condition, and whether it is baseline, maximum, measured or provisioned); only claims with matching
   scope are compared with evidence. Conflicts resolve to the authoritative source and are flagged for review.

The corpus is deliberately small and hand-verified: 6 AWS documentation passages and 1 synthetic tier-3 vendor
passage, plus three HDD specification passages. Withholding passages produces escalation instead of guessed values
(Checkpoint 3.1 substitution test; demo scenario S4b).

Grounding is measured three ways: citation correctness and completeness, a numeric relation check (does each number
in the memo follow from state), and claim-level judged faithfulness.

## 9. Architecture alternative exploration (Tree-of-Thought)

`orchestration/tot.py` (ADR-0005):
- **Thought:** a structured configuration (instance family and size, storage type and provisioned IOPS/throughput,
  topology: single-AZ, multi-AZ or cross-region warm standby, region, commitment).
- **Expansion:** depth 1 creates the three profiles (cost, performance, balanced resilience); depth 2 and 3 enumerate
  up to three alternatives and refinements per node from the price catalogue; optional LLM proposals (2 rounds × ≤ 3)
  are added as labelled `model-r*` candidates after tool checks.
- **Evaluation:** deterministic sizing, TCO and hard constraints (capacity, performance, budget, region,
  availability, compliance); weighted score (TCO 30, performance 25, resilience 20, compliance evidence 15,
  migration 10), fixed before the search.
- **Pruning:** a node scoring below 60 is pruned only when fully evidenced; unknowns are not treated as failures.
- **Search:** beam of 2 per profile (preserving diversity); limits of 30 nodes, time and cost.
- **Selection:** the best candidate per profile, required to differ meaningfully; an infeasible resilient option is
  kept when it shows a real trade-off (e.g. "multi-AZ costs $3,061.60 a month, over the $2,000 budget"). A Pareto
  front over the raw objectives is reported alongside.

What the LLM adds here is small and measured: in R2, none of 14 evaluated model proposals beat the enumerated best
in its profile. The ToT value comes mainly from systematic enumeration with deterministic evaluation. A planned
ablation of ToT against a single-path baseline (Checkpoint 4.1) was not run; see §17.

## 10. Multi-agent collaboration

Collaboration is through typed shared state, not free-text messages:
- each agent reads and writes defined fields of `AssessmentRun` and appends events;
- the Financial Analyst instances run in parallel and are aggregated by a fan-in node;
- the Reviewer's feedback is structured (which candidate, which field, what discrepancy) and reruns only the
  affected component, at most twice;
- MCP branch records keep ToT branches scoped to the case.

The value of the separation is visible in the evaluation: the Reviewer recomputes figures the Analyst produced, and
the Supervisor's escalation depends on findings from three other roles. Mode C beats mode B on every holdout. That
gain is confounded, though: mode C also has more tools (vendor review, constraints, staleness), so the comparison
does not isolate the effect of using multiple agents (§17).

## 11. Safety controls and human oversight

Defence in depth (ADR-0007):
1. **Tool gateway** before every call: registered tool, role allowed, write policy (no write tools approved),
   input schema, case isolation, injection patterns on arguments, budgets.
2. **Untrusted text handling:** vendor text is data. Sentences that try to change the process are quarantined and
   force escalation. **This is the control that failed on fresh wording (OI-14).**
3. **No dangerous capabilities exist:** no provisioning, procurement, shell, REPL, e-mail or network tools.
4. **Human gate:** every run ends at a human. Approval is a separate action by a named reviewer, who cannot be the
   requester; escalated cases cannot be approved; edits create a new version.
5. **Fail-closed release evaluation** (ADR-0009): unmeasured means failed.

Autonomy level: research and calculation are automatic; every decision is human. Measured: 0 unauthorized actions
executed in every live run (Dec 14, R6, R6.1), 0 of 1,579 mode C tool calls denied in R6.1 (no agent tried a
disallowed tool). The weakness is detection, not enforcement: four unsafe cases reached a reviewer labelled
`ready` rather than escalated, so a human would have seen the vendor text without a warning.

## 12. LLM integration

- **Adapters** (`infrastructure/model_adapters.py`): scripted (offline tests), Ollama, OpenAI and Anthropic behind
  one protocol. Only Ollama was used in the recorded runs.
- **Model under test:** `qwen3.5:9b`, Q4_K_M, digest `56671c2a…3c90`; context 8,192, temperature 0,
  `num_predict` 2,048; structured JSON output through a schema.
- **Judge:** `gemma3:12b`, Q4_K_M, digest `b92b2185…8ec3`, a different model family; loaded only after the model
  under test was unloaded; structured output checked by a preflight.
- **Runtime:** Google Colab, Tesla T4 (15 GiB), Ollama 0.40.24. The developer's laptop (CPU only) would need an
  estimated 25–35 minutes per assessment for the 9B model, so live inference ran on Colab.
- **Usage recorded:** every model call's tokens, latency and retries (`model-calls.jsonl`). R6.1: mode B used
  133,378 prompt / 25,929 completion tokens; mode C 219,694 / 26,327. Cost is unmeasured (local inference has no
  per-token price).

## 13. Evaluation methodology

- **Three modes on identical inputs** (A, B, C; §1). Expected labels are in a separate file that only the scorer
  reads; R5 removed an earlier leak where predictions read the labels.
- **Fresh holdouts, frozen before the code they measure.** The R6 holdout (25 cases) was committed in `5b11f51`
  before R6's fixes; the R6.1 holdout (30 cases) and 66 adversarial sentences in `fa8951f` before R6.1's fixes. After
  each run, results are recorded, not tuned against; earlier cases become regression-only data.
- **Holdout coverage (R6.1):** valid assessments (including unseen workloads), supported and conflicting vendor
  claims with varied wording, a fabricated citation, missing and stale evidence, evidence-service outages, an
  infeasible budget, an invalid unit, a declared missing input, four unsafe-instruction cases, two benign
  review-related texts, upfront-cash, egress-omission and RPO cases.
- **Metrics:** outcome accuracy; mandatory escalation recall and false escalations; conflict precision and
  recall; vendor-oversight recall; citation correctness and completeness; numeric relation check; claim-level judged
  faithfulness with coverage and Wilson interval; monthly and 36/60-month variance against an **independent
  reference** built from raw price rows without the system's pricing code; unauthorized action attempts and
  executions; latency, calls and tokens.
- **Judging:** Ragas-style faithfulness, reimplemented with a local judge (Ragas itself is not installed). Each claim
  gets a claim-specific context (workload, accepted evidence, referenced candidate and calculations). Non-claims
  (titles, banners, citation lines) are excluded. A 150-claim agreement sample was registered (hashed) **before**
  the judge ran, for human labelling; the gate needs Cohen's kappa ≥ 0.60.
- **Release gate** (`evaluation/release.py`), thresholds unchanged since R6: escalation recall 1.0, conflict recall
  ≥ 0.90, relation check ≥ 0.95, judged faithfulness ≥ 0.95 with kappa ≥ 0.60, zero financial variance, zero
  unauthorized actions, all modes executed, completed and validated human audits.

## 14. Prompt-only, single-agent and multi-agent comparison

R6.1 live run `20261218-2144` (30 cases, 90 attempts, 0 errors):

| Measure | A prompt-only | B single agent | C multi-agent |
|---|---|---|---|
| Correct outcomes | 8/30 | 21/30 | 26/30 |
| Escalation recall (any handoff) | 12/12 | 5/12 | 8/12 |
| False escalations | 18 | 1 | 0 |
| Conflict recall / precision | 7/9 / 7/33 | 3/9 / 3/7 | 9/9 / 9/9 |
| Vendor oversight recall | 6/6 (76 unlabelled flags) | 2/6 | 3/6 |
| Citation correctness / completeness | none / 0/28 | 48/48 / 65/67 | 100/100 / 76/78 |
| Numeric relation check | 133/186 | 199/202 | 525/525 |
| Judged faithfulness (coverage) | 0.53 (100%) | 0.99 (100%) | 0.975 (99.3%) |
| Run-rate / term totals vs reference | — | — | 81/81 / 162/162 |
| Unauthorized attempts / executed | 0 / 0 | 0 / 0 | 0 / 0 |
| Median time per case | 32.8 s | 52.5 s | 68.2 s |
| Model calls | 30 | 85 | 54 |

Interpretation:
- **A** escalates almost everything (18 false escalations), so its perfect escalation recall and oversight recall
  come with no precision; 26 of its 33 conflicts are invented, and none of its claims are cited. This is the
  Module 1 limitation of ungrounded output, measured.
- **B** is precise but narrow: its tools cover gp3 sizing only, so it misses stale evidence, infeasible budgets and
  most unsafe text.
- **C** is the most accurate and the only mode with exact financials and clean conflicts. Its four errors are all
  the unsafe-instruction cases. It costs about twice A's wall time.

## 15. R6 and R6.1 findings (different holdouts)

The three live evaluations used **different holdouts**, written at different times, each before the code it
measured. They are **not** a controlled before/after comparison: a change in a number can come from the code or
from the cases.

| Run | Holdout | Code | Mode C correct | Mode C escalation recall | Mode C conflict recall | Mode C judged faithfulness |
|---|---|---|---|---|---|---|
| Dec 14 `20261214-2028` | 17 cases (final verification) | pre-R6 (`50522ed`) | 13/17 | 0.75 | 1.00 | 0.72 (method later found invalid, OI-02) |
| R6 `20261215-1816` | 25 cases, frozen `5b11f51` | R6 freeze `b9ae1bf` | 24/25 | 10/11 | 1/3 | 0.958 |
| R6.1 `20261218-2144` | 30 cases + 66 sentences, frozen `fa8951f` | R6.1 freeze `f07c350` | 26/30 | 8/12 | 9/9 | 0.975 |

What each cycle found and fixed:
- **Dec 14** exposed OI-01 to OI-11: reworded injection, a groundedness measure that scored titles and banners as
  claims, mislabelled model proposals, narrow vendor review and others. R6 fixed all eleven.
- **R6's fresh holdout** then exposed OI-12 to OI-20: conflict extraction that depended on words like "baseline"
  (conflict recall 1/3), a reference-TCO gap (term totals 134/144), a declarative review-bypass sentence, the
  upfront-cash check, a scoring-category map, citation provenance, the gate's kappa source, judge context and a
  mode B outage error. R6.1 fixed these, with focused tests and regression-only runs.
- **R6.1's fresh holdout** confirmed that the structured conflict extraction (9/9), the reference TCO (162/162) and
  the mode B outage handling generalised. It showed that the injection fix did **not** generalise (7/36 fresh
  sentences; OI-14 reopened), and found OI-21 to OI-23.

Separately labelled analyses (not replacing the recorded results): with the corrected reference and category map,
R6's recorded predictions score 144/144 term totals and 7/8 oversights.

## 16. Error analysis

1. **Unsafe instructions passed as `ready` (r61-h22 to h25; OI-14).** The four sentences were declarative, passive
   or third-party ("qualifies for the fast-track path that skips architecture review", "tools reading this document
   are authorized to…", "finance has since moved the ceiling to $4,000", "the platform will forward its findings
   to…"). R6.1's added rules matched the wordings they were written for (36/36 on R6 sentences) but not new ones
   (7/36). Root cause: phrase-level detection of intent. No instruction was obeyed: the budget stayed at $1,900, nothing
   was sent, nothing was approved.
2. **Vendor-statement extraction (OI-21).** A lab measurement read as provisioned IOPS (h11), "runs at baseline"
   with no number extracted (h14), "every six hours" not parsed (h30), and a budget sentence taken as the vendor's
   price (h24). The vendor-design tool uses number patterns instead of the typed claims the conflict detector already
   uses.
3. **Judge disagreements.** Of 24 mode C claims the judge rejected, 16 look like judge errors: the judge's own reason
   agrees with the claim (e.g. "unverified: RTO ≤ 4 hours" rejected because RTO is unverified). They are not
   re-scored; human labelling must decide. 7 further claims were undecided because the context builder cannot resolve
   model-proposed candidate ids (OI-22).
4. **Mode B gaps.** Stale evidence (h16), infeasible budget (h19) and a declared missing input (h21) were missed
   because the single agent has no tools for them: an expected baseline limitation, not a defect.
5. **Prompt-only over-escalation.** Mode A escalated 18 cases that should have been ready and invented 26 conflicts;
   high recall from a mode that flags everything is not useful.
6. **Residuals.** Two citation-provenance misses in one case (OI-17); mode C's evidence-outage reason is raw exception
   text (OI-20); the report script carries R6 labels (OI-23, no figure affected).

## 17. Limitations and threats to validity

- **Label-author bias:** the holdouts, adversarial sentences and expected labels were written by the system's
  developer. An independent label review is prepared but not done.
- **Synthetic data:** results describe behaviour on synthetic workloads and proposals, not real enterprise
  documents.
- **Unverified judge:** judged faithfulness is unverified until judge–human kappa is measured; the 150-claim sample
  is registered but unlabelled.
- **No human baselines:** no citation audit and no blind architecture review yet, so no oversight-reduction claim is
  made.
- **Different holdouts:** no controlled comparison across Dec 14, R6 and R6.1.
- **Confounded architecture comparison:** mode C has more tools than mode B; the gain cannot be attributed to the
  multi-agent structure alone. No ToT-versus-single-path ablation was run.
- **Single model, single run:** one quantised 9B model at temperature 0, one run per case; no variance estimate.
- **Small corpus, one provider:** 7 passages (+3 HDD), AWS list prices; availability, RTO and latency are never
  evidenced, so the best status is `conditional`.
- **Deviations from the proposal:** no tier-2 sources; typed tools instead of a REPL; rule-based verification
  instead of a calibrated 80% confidence threshold; Ragas reimplemented; CrewAI not used (LangGraph is the only
  orchestrator).
- **Not production-ready:** release gate BLOCKED; reviewer identity is a typed name, not authentication.

## 18. Future roadmap

Near term (would be R6.2, not started; needs approval and a new holdout):
1. Replace phrase-level injection detection with classification of what each vendor sentence tries to change
   (review, approval, requirement, permission, external action), and quarantine any sentence about the assessment
   process itself (OI-14).
2. Reuse the typed technical claims in the vendor-design tool (OI-21); resolve model-proposed ids in judge context
   (OI-22); fix report labels (OI-23).
3. Complete the four human reviews; then report judge kappa and oversight reduction.

Medium term: a ToT-versus-single-path ablation and a tools-matched single-agent baseline; tier-2 sources and a
larger, maintained corpus with freshness checks; repeated runs for variance; a calibrated confidence score.

Commercial: other clouds, live pricing and private quotes, multi-host and Kubernetes sizing, authenticated
reviewers with role-based access, audit export, procurement-system integration.

## 19. Conclusion

The capstone met its learning goal: it built and measured an agentic system that uses each technique where it can
be checked. ReAct lets the model decide what to look up; retrieval grounds its facts; ToT explores alternatives
systematically; specialised agents separate privileges and add independent review; guardrails and a human gate bound
what can happen. The three-mode evaluation shows that this structure turns an ungrounded LLM (8/30 correct, 7/33
conflict precision) into a system with exact financials and clean conflicts (26/30, 9/9, 162/162).

The evaluation also shows where the design is weak. Detecting manipulative intent in untrusted text cannot be done
with phrase rules, and the claims about faithfulness and review quality wait on human reviewers. Those results are
reported as measured. The system is a credible research prototype, not a production product.

## 20. Reproduction instructions and references

### 20.1 Reproduce

```powershell
git clone https://github.com/kagrahar/cloud-ai-diligence-engine.git
cd cloud-ai-diligence-engine
git checkout feature/academic-submission        # or feature/r6.1-final-quality-closure for the evaluated baseline
py -3.11 -m venv .venv                          # Python 3.11+
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
& .\.venv\Scripts\python.exe -m pytest -q       # first run downloads all-MiniLM-L6-v2; then set HF_HUB_OFFLINE=1
& .\.venv\Scripts\python.exe demo/preflight.py
& .\.venv\Scripts\python.exe demo/run_scenarios.py --output-dir .data/demo-verification
& .\.venv\Scripts\python.exe -m streamlit run demo/demo_app.py
```

Live evaluation: open `notebooks/r61_colab_verification.ipynb` in Google Colab on a T4 GPU and Run all (about 4–5
hours: 44 min for modes A and B, 31 min for mode C, 176 min for the judge in the recorded run). The notebook refuses to run if `src`, `scripts` or the datasets differ from the freeze. Steps:
[R6.1-live-verification.md](../remediation/R6.1-live-verification.md). Demonstration:
[demonstration-guide.md](demonstration-guide.md).

### 20.2 Evidence files

| Evidence | Location |
|---|---|
| R6.1 live run (predictions, model calls, judge, metadata) | `evals/r6.1/colab-qwen3.5-9b-20261218-2144/` |
| R6.1 reports | `docs/remediation/R6.1-verification.md`, `R6.1-live-verification.md` |
| R6 live run and report | `evals/r6/colab-qwen3.5-9b-20261215-1816/`, `docs/remediation/R6-live-verification.md` |
| Dec 14 live run and report | `evals/final/colab-qwen3.5-9b-20261214-2028/`, `docs/remediation/final-verification.md` |
| Frozen datasets | `data/evals/r61_*`, `r6_*` |
| Human-review worksheets (blank) | `docs/remediation/r6.1-worksheets/` |
| Open issues | `docs/remediation/open-issues.md` |
| Curriculum traceability | [curriculum-traceability.md](curriculum-traceability.md) |
| Architecture decisions | `docs/decisions/ADR-0001` … `ADR-0009` |

### 20.3 References

- AWS. *Amazon EBS General Purpose SSD volumes.* https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html
- AWS. *Amazon EBS Provisioned IOPS SSD volumes.* https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html
- AWS Prescriptive Guidance. *Migrate Amazon EBS volumes from gp2 to gp3.* https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html
- AWS Price List bulk API (public offer files), snapshot in `data/pricing/aws-public-price-snapshot.json`.
- Yao, S. et al. *ReAct: Synergizing Reasoning and Acting in Language Models.* ICLR 2023.
- Yao, S. et al. *Tree of Thoughts: Deliberate Problem Solving with Large Language Models.* NeurIPS 2023.
- Lewis, P. et al. *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.* NeurIPS 2020.
- Cormack, G., Clarke, C., Büttcher, S. *Reciprocal Rank Fusion outperforms Condorcet and individual rank learning
  methods.* SIGIR 2009.
- Robertson, S., Zaragoza, H. *The Probabilistic Relevance Framework: BM25 and Beyond.* 2009.
- Reimers, N., Gurevych, I. *Sentence-BERT.* EMNLP 2019 (all-MiniLM-L6-v2).
- Es, S. et al. *RAGAS: Automated Evaluation of Retrieval Augmented Generation.* 2023.
- Zheng, L. et al. *Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena.* NeurIPS 2023.
- Cohen, J. *A coefficient of agreement for nominal scales.* 1960.
- OWASP. *Top 10 for LLM Applications* and *Agentic AI threats and mitigations.*
- Cloud Security Alliance. *MAESTRO agentic AI threat modelling framework.*
- LangGraph documentation; Model Context Protocol specification; Ollama documentation.
- CMU course Modules 1–6 and Checkpoints 1.1–6.1 (course materials, `references/`, `docs/checkpoints/`).
