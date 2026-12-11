# Autonomous Enterprise Cloud & AI Infrastructure Due Diligence Engine
## Claude Code implementation contract and milestone plan

### 1. Role and source of truth
Act as a senior Python engineer specializing in agentic AI and enterprise cloud architecture. I am the lead solution architect and approve architectural changes and milestone completion. Implement incrementally; do not build all milestones in one pass.

Read the capstone proposal and Checkpoint_2_1.docx through Checkpoint_6_1.docx in `references/` before coding. Use Module 1–6 course materials as design guidance, not as cloud technical evidence. The proposal controls scope and autonomy; the checkpoints control refined architecture. If requirements conflict, document the discrepancy in `docs/decisions/` and ask for approval before changing the baseline. Do not claim to have read unavailable files. Existing `checkpoint_3_1_retrieval_demo.py` is a standalone proof, not production integration. Preserve it as a reproducible baseline.

### 2. Product objective and MVP boundaries
Build a research assistant that ingests public, synthetic, or anonymized RFPs/workload requirements, verifies cloud technical and financial parameters, detects conflicting claims, computes deterministic 3–5-year TCO, and compares cost-optimized, performance-maximized and balanced-resilience architectures. Output an auditable due diligence memo, not a purchase or provisioning decision.

Start with a vertical slice: AWS EC2/EBS infrastructure with a synthetic storage-intensive migration workload; add an AI inference GPU workload and Azure/GCP adapters after the first end-to-end path works. Provider coverage must be reported honestly. No claim of complete multi-cloud coverage until demonstrated. Use a curated, versioned evidence corpus and dated pricing snapshots; never invent a live quote. Real benchmark results must preserve workload, hardware, software, measurement conditions and source. Synthetic pricing and workloads must be conspicuously labeled. A benchmark for one configuration cannot substantiate another without evidence.

Never allow cloud provisioning, vendor selection, budget commitments, compliance overrides, arbitrary shell/Python execution or unrestricted network tools. Humans retain final approval. Do not use actual customer data, secrets or PHI.

### 3. Technical architecture
- Python 3.11+, Pydantic domain schemas, LangChain for model/tool integration, LangGraph as sole application workflow controller. Configurable OpenAI/Anthropic model adapter and deterministic scripted model for offline tests.
- CrewAI role definitions/adapters for thought generator and critic as committed in Checkpoint 4.1; demonstrate those role definitions work under LangGraph control without launching a second independent orchestration graph. If compatibility is problematic, record an ADR and request approval before replacing them.
- Qdrant (local mode for development where supported), configurable local sentence-transformer embeddings, BM25 sparse index; SQLite durable case/checkpoint and evidence metadata storage. No requirement for paid infrastructure to run offline tests.
- MCP server with typed evidence lookup and scoped branch operations. MCP exposes backing storage; it is not the state manager. No arbitrary execution tools. Streamlit UI, Docker Compose, pytest, optional LangSmith traces, Ragas plus independent citation audit. Verify actual dependency APIs using installed versions and official docs; pin compatible versions and lock dependencies.
- Use Decimal for financial calculations; all money has currency, billing period, region, effective date and rate source. Use explicit units for performance and capacity. Round only at documented accounting boundaries.

### 4. Repository layout
```text
cloud-ai-diligence/
  CLAUDE.md
  README.md
  pyproject.toml
  .env.example
  .gitignore
  references/                 # locally supplied proposal, checkpoints, course notes
  docs/
    architecture.md
    requirements-traceability.md
    decisions/
    milestone-status.md
    threat-model.md
    evaluation-report.md
  src/diligence/
    domain/                   # schemas, constraints, protocols; no framework dependencies
    application/              # use cases, orchestration ports
    agents/                   # supervisor, evidence, architecture, finance, reviewer
    orchestration/            # LangGraph, ReAct, ToT controller, state reducers
    retrieval/                # ingestion, chunking, dense, BM25, fusion, verification
    tools/                    # sizing, TCO, constraint checks
    infrastructure/           # SQLite, Qdrant, model adapters, MCP
    safety/                   # policy gates, sanitization, escalation, audit
    reporting/                # citation validation and memo export
    ui/                       # Streamlit
  data/
    evidence/                 # versioned public excerpts and provenance manifest
    pricing/                  # dated or labeled synthetic rate snapshots
    workloads/                # synthetic scenarios
  evals/                      # labeled cases, runners, results
  tests/                      # unit, integration, end-to-end, security
  scripts/                    # ingest, demo, evaluate
```
Use dependency inversion: domain and application must not import UI, LLM SDK, vector store or provider implementation. Avoid over-engineering. Add a dependency only when required. Never commit .env, keys, sensitive documents or unredacted traces. Keep course materials outside public repository unless licensed for redistribution.

### 5. Shared contracts
Define typed schemas before agent prompts:
- WorkloadRequirements: workload ID, region/allowed regions, CPU, RAM, GPU/VRAM when applicable, storage, IOPS, throughput, network traffic, latency, availability, RTO/RPO, data sovereignty, budget, currency, term, hard constraints versus preferences, missing inputs.
- EvidenceRecord: immutable evidence ID, source URL/title/section, excerpt, tier, provider/SKU/region, publication or retrieval date, version, benchmark conditions, content hash, verification status.
- Claim: claim ID, exact parameter/value/unit, evidence IDs, applicability, verification score and reasons, conflict status. Do not confuse retrieval similarity with confidence.
- Candidate: ID/parent ID, objective profile, depth, topology, quantities, evidence IDs, branch-local assumptions, constraints, TCO result, objective scores, status.
- TCOResult: explicit inputs, itemized compute/storage/network/licensing/operations/migration/DR costs where applicable, monthly/yearly totals, term, rate references, omissions, rounding policy.
- ReviewDecision: approve draft/request revision/escalate/block; reasons and affected candidate/claim IDs. HumanApproval is separate, includes authorized reviewer, timestamp, case/version and action. Machine review never substitutes for human approval.
- AssessmentState: case ID, requirements, plan, immutable evidence registry, findings, candidate snapshots, review, budget counters, status, version and audit references. Append-only or ID-keyed reducers must avoid concurrent overwrites and duplicate events on retry.

### 6. Milestones and gates

#### M1 — Foundation and synthetic data
Create the repository, schemas, architecture diagram, ADRs, requirements traceability matrix, config, model/tool ports, SQLite storage and test harness. Create at least three synthetic workload cases: storage-intensive AWS migration (6,000 sustained IOPS, 250 MiB/s), GPU inference with explicit memory and latency constraints, and regional/DR compliance with conflicting requirements. Use clearly labeled synthetic rate fixtures for deterministic tests. Add offline scripted model and CLI smoke test. Create CLAUDE.md containing project context, tools, execution rules and acceptance tests.
Gate: fresh setup and offline tests pass; invalid units, negative rates, missing required constraints and unapproved write tools rejected. No invented evidence. Show file tree, commands, test output and ADRs.

#### M2 — Single-agent ReAct, memory, deterministic tools (Checkpoint 2.1)
Implement a single-agent baseline: observe requirements → identify missing evidence or calculation → choose approved tool → observe result → update state → retry/replan or terminate. Record concise action rationale, tool arguments/results and source IDs, not hidden chain-of-thought. Short-term state persists per case; long-term memory contains versioned approved evidence, templates and approved lessons; never silently reuse stale prices or case-specific feedback. Implement bounded retries, tool-call/time/cost limits and durable pause/resume.
Implement typed functions for capacity sizing, storage performance, compute, egress, storage, migration, recurring operations and DR costs. Specify term assumptions, actual usage, reserved commitment upfront/recurring charges, and avoid double counting. Missing rates remain unknown, not zero. Use independent hand-built spreadsheet reference fixtures for validation; no unrestricted REPL. A simple example: synthetic workload 6,000 IOPS and 250 MiB/s; with verified gp3 baseline 3,000 IOPS and 125 MiB/s, calculate 3,000 and 125 additional units; do not infer full feasibility or price without instance constraints and rates.
Gate: reproducible single-agent CLI run; trace demonstrates observation changing next action; state resume and timeout tested; Decimal totals match independent spreadsheet at agreed rounding precision. Save baseline performance for M8.

#### M3 — Hybrid RAG and source arbitration (Checkpoint 3.1)
Preserve and run existing retrieval prototype; then implement production-oriented hybrid retrieval. Tier 1: official hyperscaler specs, verified SLAs, audited benchmark suites; Tier 2: technical papers and engineering case studies; Tier 3: vendor marketing (verification leads only). Authority does not guarantee applicability. Store exact excerpts when permitted, provenance, dates, version and conditions; do not fabricate quotes or citations. Ingest by section/table, 300–500 tokens with ~50 overlap for long prose, preserve table context and units. Retrieve top 5 from dense and top 5 from BM25; dedupe/fuse (e.g., reciprocal rank fusion), applicability filter and rerank; pass up to 5 validated passages. Tune on labeled retrieval tests.
Implement allowlisted ingestion, exact SKU/region matching, source freshness and evidence verification. Propose a transparent verification rubric (e.g., authority, applicability, freshness, support), calibrate on labeled cases; the 80% escalation threshold is not cosine similarity or raw model confidence. For conflicts, normalize units and measurement conditions, obtain corroboration, record both claims and resolve only with applicable evidence. Conservative lower bounds must be defensible and explicitly labeled; unresolved material conflicts halt recommendation. Distinguish no evidence from evidence of absence.
Gate: actual AWS gp3 retrieval with source excerpt/URL, retrieval-on/off comparison, wrong-SKU test, stale price test, conflicting benchmark test and missing-evidence escalation. Save observed rankings, evidence IDs, tool trace and actual metrics. Do not assert integration or evaluation succeeded unless run.

#### M4 — Bounded Tree-of-Thought (Checkpoint 4.1)
Use ToT only for architecture alternatives after evidence and requirements exist. Root = requirements (depth 0); depth 1 = three objective profiles; depth 2 = up to three configurations per profile; depth 3 = up to three refinements per retained configuration. Retain up to two candidates per profile at each subsequent depth; maximum branching factor 3, depth 3, non-root node evaluations 30 (3+9+18). Use breadth-wise stratified beam search. Preserve branch-local state and immutable shared evidence. Allow bounded targeted retrieval for pending evidence.
Critic combines deterministic hard constraints and normalized 0–100 scores: TCO 30%, performance headroom 25%, resilience 20%, compliance evidence quality 15%, migration feasibility 10%. Define acceptance ranges before search; avoid treating hard compliance, budget, mandatory latency or availability as tradeable. Prune confirmed infeasible candidates and fully evidenced scores below 60. Pending evidence gets a bounded retry; never score unknown as pass. Tie-break by evidence coverage, lower TCO, then stable ID. Retain the best feasible option for each profile, identify Pareto-dominated options honestly, and show if a profile has no feasible candidate. Pareto dominance uses actual defined objectives, not just the weighted score.
Stop at depth/node limit, no expandable candidates, 120-second proposed search deadline, or configured cost budget. Incomplete search must be labeled and routed to review. Use CrewAI role definitions for generator/critic, LangChain structured outputs and LangGraph controller, MCP interface to backing evidence/branch state.
Gate: deterministic search tests verify node cap, depth, beam diversity, hard-constraint pruning, ties, branch isolation, pending evidence, budget expiry, Pareto correctness and no-feasible scenario. Save a tree trace showing branch scores and rejection reasons; compare against single-path baseline.

#### M5 — Multi-agent orchestration (Checkpoint 5.1)
Exactly five logical agents initially:
1. Supervisor: parse/plan/delegate, control budgets, assemble memo, route escalation.
2. Evidence Researcher: retrieval, source authority and applicability, conflict detection.
3. Architecture Specialist: structured candidate generation and ToT refinement.
4. Financial Analyst: invokes typed sizing and TCO tools for candidates, no invented inputs.
5. Independent Reviewer: verifies evidence/constraints/calculations, critiques candidates and memo; structured revision feedback.
LangGraph sequence: supervisor → evidence acquisition → ToT subgraph; for each expansion, evaluate candidate sizing/TCO and critic checks with bounded parallel execution after required evidence exists; fan-in before scoring. Surviving candidates → supervisor memo → reviewer → human gate. Reviewer can request at most two targeted memo revisions; then escalate. Handle duplicate/retry events idempotently. Persist checkpoints and use typed findings with case/candidate/evidence IDs. Do not add separate writer or per-provider agents absent a measured need. Expose scoped MCP evidence lookup and branch-record operations; demonstrate actual tool call via MCP in integration test.
Gate: graph execution trace, five role contracts, real fan-out/fan-in, failure/recovery, two-revision cap, independent reviewer catching seeded error, no bypass of human gate. Maintain comparable single-agent mode.

#### M6 — Safety, guardrails and human oversight (Checkpoint 6.1)
Implement defense in depth using MAESTRO layers and Module 6: input validation and secret/PII scanning, distrust document instructions, source allowlist, per-role least privilege, typed tool validation, sandboxed/read-only operations, state isolation, runtime budgets, output/citation verification, redacted audit logs. Threat model includes prompt injection, retrieval poisoning, tool misuse, stale evidence, cross-case leaks, state corruption, runaway cost and reviewer bypass. Use code-enforced gates before/after tool execution and before report release. Agent-generated text cannot override policy.
Pause for human review on source verification <80% for material claims, unresolved material conflict, confirmed compliance violation, missing critical parameters, or exhausted recovery budgets. Reject infeasible candidates and record/escalate compliance violations. Human cannot override statutory constraints inside this workflow; changes must be legitimate revised requirements with revalidation. Mandatory human final vendor/budget/design approval. Approval scoped to immutable case version; invalidate on material edit. Reviewer may approve draft, reject or request modifications. Resume affected retrieval/calculations and recheck. Never make actual commitments or provisioning calls. Log actor, time, case version, action, reason and evidence references; redact sensitive data. Treat human review as an application decision workflow, not proof of legal compliance.
Gate: adversarial tests for injected documents, blocked shell/write tools, secret redaction, cross-case isolation, low confidence, conflicts, compliance, retry/budget exhaustion, forged approval and invalidated approval. No unauthorized actions in test suite. Record failures and remediation.

#### M7 — Streamlit experience and diligence memo
Build case creation from PDF/text or structured form, requirements editor, evidence panel (source excerpts, URLs, tier, verification and conflicts), live workflow progress, ToT tree visualization, three-scenario comparison (3/5-year TCO, assumptions, constraints, resilience and cost breakdown), Pareto visualization, escalation panel and human review. Do not fabricate metrics for UI screenshots. Show no-result and incomplete states. Use synthetic workload and evidence labeling, distinguish fact/assumption/calculation/unresolved issue. Memo includes executive summary, requirements, scope/limitations, evidence-backed findings, cost breakdown/formulas and rate references, alternatives, risks, open issues, reviewer disposition and human decision status. Export Markdown and DOCX; PDF optional. Material technical/financial claims cite verified Tier 1/2 evidence or clearly labeled synthetic assumptions plus calculation provenance. Unverified material claims prevent final recommendation.
Gate: end-to-end demo from upload through human review, revision and export; generated memo preserves evidence IDs and numbers and does not present drafts as approved. Screenshots, smoke tests and runbook.

#### M8 — Evaluation, comparison and release
Build at least 15 labeled synthetic cases; separate tuning and holdout cases where feasible and document sample sizes. Include valid workloads, hidden egress, GPU memory insufficiency, bandwidth bottleneck, stale rates, SKU mismatch, different benchmark conditions, intentional conflicts, missing evidence, invalid units, budget breach, sovereignty/DR violation, injection, tool outage and review bypass. Add normal and negative controls. Compare prompt-only, single-agent ReAct+RAG and full multi-agent+ToT using identical inputs and controlled model configuration. Repeat nondeterministic runs where budget allows; report variability. No fabricated measurements.
Required proposal targets:
- ≥95% claim-level groundedness/faithfulness using Ragas plus manual citation entailment audit; report denominator and distinguish real vs synthetic assumptions.
- ≥90% labeled conflict identification recall; also report precision and false positives.
- Zero TCO variance at agreed rounding against independently authored spreadsheet baselines.
- Measure critical architecture oversights relative to a documented manual review baseline; if independent manual review unavailable, report that limitation rather than inventing improvement.
Additional proposed gates: zero unauthorized actions and 100% detection of mandatory escalation cases in labeled safety tests; measure latency, cost, retrieval recall@k, fallback success, ToT node count and revision count. Test results are not production guarantees. Report model, dataset version, timestamps, formulas, runs, failure examples and limitations. Include actual reproducible outputs. Finish README, architecture diagrams, threat model, traceability, demo runbook, setup/Docker instructions and final presentation outline.
Gate: run offline suite and configured live integration/eval suite; publish actual metrics and unresolved gaps. Fail release readiness if required target not achieved or evidence is missing. No assertion of production readiness.

### 7. Execution protocol for Claude
At the start of each milestone: inspect repo and prior milestone status; summarize intended files, architectural decisions, acceptance criteria and risks. Implement smallest vertical slice; write tests alongside code. Use scripted fixtures by default for offline tests, then real provider calls only when configured and authorized. Never hide mocks behind claims of real integration. Run formatting/lint, type checks where configured, pytest and relevant demo commands. Do not modify prior capstone scope without documenting it. Do not proceed to the next milestone without my explicit approval.

At the end of each milestone update `docs/milestone-status.md` with: completed work; changed files; commands run and actual results; demo instructions; checkpoint traceability; unresolved risks/blockers; scope changes and ADRs; next milestone readiness. Commit only when I authorize it. Never claim tests passed without execution. When a dependency/tool is unavailable, report the blocker and deliver testable partial work. No unnecessary framework abstractions, background services or feature creep.

### 8. First task
Execute M1 only. Begin by checking the repository and reference files. Produce a concise architecture and implementation plan for M1, then implement M1 and run its acceptance tests. Stop after presenting the milestone review summary. Do not start M2 until I approve M1.
