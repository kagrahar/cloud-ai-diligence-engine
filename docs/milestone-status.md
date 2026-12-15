# Milestone Status

> **SUPERSEDED — not valid evidence.** This file records the original M1–M8 milestone claims. An independent
> source-code review found that several were placeholders (hardcoded ReAct queries, synthetic ToT increments,
> role-description agents, a static dashboard, and an M8 runner that read the expected labels). The remediation
> record that replaces it is [remediation/remediation-tracker.md](remediation/remediation-tracker.md) (R1–R6).
> Kept unchanged below for history.

## M1 - Foundation and Synthetic Data

Status: Implemented; acceptance tests executed successfully.

### Completed

- Repository and package structure
- Pydantic domain schemas for workloads, evidence, claims, candidates, TCO, review decisions, human approval, and assessment state
- SQLite state and evidence metadata storage
- Application protocols for stores and model adapters
- Deterministic scripted model adapter
- Three synthetic workload fixtures:
  - storage-intensive AWS migration
  - GPU inference
  - regional/DR with conflicting requirements
- Conspicuously labeled synthetic AWS pricing fixture
- Deny-by-default M1 tool policy
- Architecture, requirements traceability, and ADR documents
- CLI fixture listing and offline smoke command
- pytest acceptance suite

### Changed files

Key paths: `CLAUDE.md`, `README.md`, `pyproject.toml`, `src/diligence/`, `data/pricing/`, `tests/`, `docs/`, `scripts/`, and `references/`.

### Commands and actual results

```text
pytest tests/test_m1_acceptance.py -q
8 passed in 2.00s
```

SQLite and Pydantic acceptance tests passed in the selected workspace `.venv`.

Final validation executed in this turn:

- Editable package install: passed
- CLI fixtures: passed, with 3 workload fixtures listed
- CLI smoke: passed, `M1 offline smoke: PASS`
- Full pytest suite: `8 passed in 1.37s`

### Acceptance criteria

- Fresh setup: passed via editable package install
- Invalid units: passed
- Negative rates: passed
- Missing hard constraints: passed
- Unapproved write tools: passed
- Synthetic workloads: passed
- Durable SQLite state/evidence: passed
- Offline smoke: passed

### Architectural decisions

- ADR-0001: Clean Architecture boundaries and typed Pydantic domain schemas
- ADR-0002: Deny-by-default tool policy

### Known limitations and risks

- Module 1–6 course materials were not found in the workspace and could not be inspected.
- The proposal PDF and checkpoint text files were available; the proposal was copied under `references/`.
- M1 does not implement LangGraph, LangChain, CrewAI, RAG, MCP, TCO calculations, or the UI.
- The synthetic AWS rates are not vendor evidence and must not be used for decisions.
- A live integration or benchmark claim has not been made.

### M2 readiness

M1 is complete: setup, smoke commands, and acceptance tests passed.

## M2 - Single-Agent ReAct, Memory, and Deterministic Tools

Status: Implemented on `feature/m2-react-tools`; acceptance tests and demo executed successfully.

### Completed

- GP3 capacity and storage sizing with exact additional IOPS/throughput units
- Typed synthetic TCO calculation for storage line items
- Missing-rate errors instead of zero substitution
- Independent `675.36` monthly and `8104.32` yearly decimal spreadsheet fixture
- Bounded ReAct observe/action/observation loop
- SQLite case state and concise action-trace persistence
- Durable budget pause and resume behavior
- Wall-clock and tool-call limits
- `diligence react` and `diligence resume` CLI commands
- M2 ADR and baseline evaluation artifacts

### Commands and actual results

```text
pytest tests/test_m2_acceptance.py -q
6 passed in 3.29s

pytest -q
14 passed in 3.23s

diligence.cli react --workload storage
status=ready
monthly_tco=675.36
yearly_tco=8104.32

diligence.cli react --max-tool-calls 1 --max-steps 1
status=paused

diligence.cli resume --case-id case-storage-aws-migration
status=ready
monthly_tco=675.36
yearly_tco=8104.32
```

### Acceptance criteria

- Reproducible single-agent CLI: passed
- Trace demonstrates observation changing the next action: passed
- State resume: passed
- Timeout: passed
- Decimal totals match the hand-built baseline: passed
- Missing rates remain unknown: passed

### Architectural decisions

- ADR-0003: bounded Python ReAct engine for M2 before LangGraph orchestration

### Known limitations

- TCO implementation is synthetic and covers only the M2 storage slice
- Compute, migration, operations, DR, reserved commitments, and licensing remain omissions in the result
- Regional/DR conflict handling and human escalation are not implemented in M2
- No retrieval, LangGraph, CrewAI, MCP, or live provider integration is included
- State persistence is per case, but a separate approved long-term evidence-memory implementation remains future work

M2 is complete: setup, smoke commands, acceptance tests, pause/resume, timeout, and TCO baseline passed.

## M3 - Hybrid RAG and Source Arbitration

Status: Implemented on `feature/m3-hybrid-rag`; offline acceptance tests and CLI demos executed successfully.

### Completed

- Pure-Python BM25 sparse retrieval
- TF-IDF dense-style cosine retrieval
- Reciprocal-rank fusion over top dense/BM25 results
- Exact SKU, region, freshness, and verification filtering
- Conservative conflict escalation
- Missing-evidence escalation
- Labeled synthetic evidence corpus
- `diligence retrieve` CLI demo
- M3 ADR and retrieval baseline artifact

### Commands and actual results

```text
pytest tests/test_m3_acceptance.py -q
5 passed

pytest -q
19 passed in 3.15s

diligence.cli retrieve --query "gp3 baseline IOPS throughput" --sku gp3 --region us-east-1
M3 synthetic hybrid retrieval demo
ev-gp3-synthetic: rrf=0.032787

wrong-SKU query
status=escalate reason=no applicable verified evidence
```

### Acceptance criteria

- Hybrid retrieval: passed on labeled corpus
- Retrieval influences output: passed
- Wrong-SKU rejection: passed
- Stale evidence rejection: passed
- Conflict escalation: passed
- Missing-evidence escalation: passed
- No live evidence claim: passed

### Architectural decisions

- ADR-0004: offline BM25 plus TF-IDF retrieval before Qdrant and embedding integration

### Known limitations

- No standalone `checkpoint_3_1_retrieval_demo.py` was found in the workspace
- No verified live AWS source excerpt or URL was supplied
- The corpus is synthetic and cannot substantiate live AWS technical claims
- TF-IDF is a semantic-style local dense approximation, not sentence-transformer embeddings
- Qdrant and production embedding integration remain for a later implementation boundary

M3 is complete: offline retrieval, wrong-SKU/stale/conflict/missing evidence behavior passed.

## M4 - Bounded Tree-of-Thought

Status: Implemented on `feature/m4-bounded-tot`; acceptance tests and CLI trace executed successfully.

### Completed

- Bounded depth 3 breadth-wise stratified beam search
- Three objective profiles at depth 1
- Up to three configurations at depth 2
- Up to three refinements at depth 3
- Maximum 30 non-root node evaluations
- Hard-constraint, pending-evidence, and low-score pruning
- Deterministic weighted critic
- Evidence, lower-TCO, stable-ID tie-break
- Pareto dominance detection
- Deadline and cost-budget incomplete states
- `diligence tot` CLI trace
- M4 ADR and baseline artifact

### Commands and actual results

```text
pytest tests/test_m4_acceptance.py -q
8 passed

pytest -q
27 passed in 8.87s

diligence.cli tot --max-depth 3 --max-nodes 30 --beam-width 2
status=incomplete stop_reason=node_limit
max_depth=3 non_root_evaluations=30
```

### Acceptance criteria

- Node/depth cap: passed
- Beam and profile breadth: passed
- Hard-constraint pruning: passed
- Tie-break: passed
- Pending evidence: passed
- Deadline/cost budget: passed
- Pareto/no-feasible behavior: passed

### Architectural decisions

- ADR-0005: bounded breadth-wise ToT with deterministic local critic

### Known limitations

- Pure-Python implementation precedes LangGraph orchestration
- No CrewAI role definitions or MCP branch-state adapter in M4
- Synthetic candidate metrics do not represent live architecture feasibility
- M4 node-limit run is correctly reported incomplete rather than complete

## M5 - Multi-Agent Orchestration

Status: Implemented on `feature/m5-multi-agent`; offline acceptance tests and CLI demos executed successfully.

### Completed

- Exactly five typed logical role contracts
- LangGraph `StateGraph` controller
- Supervisor, evidence, fan-out, fan-in, memo, reviewer, and human-gate sequence
- Three-profile bounded fan-out and single fan-in batch
- Independent reviewer with a two-revision cap
- Seeded discrepancy recovery and persistent discrepancy escalation
- Typed MCP-style evidence lookup adapter
- Duplicate-event idempotency
- SQLite case checkpoint and action-trace persistence
- M5 architecture diagram and ADR

### Commands and actual results

```text
pytest tests/test_m5_acceptance.py -q
8 passed

pytest -q
35 passed in 12.38s

diligence.cli multi-agent --case-id m5-demo
status=ready_for_human revisions=0
fanout=3 fanin=1

diligence.cli multi-agent --case-id m5-review --seed-error
status=ready_for_human revisions=1

diligence.cli multi-agent --case-id m5-escalate --seed-error --persistent-error
status=escalated revisions=2
```

### Acceptance criteria

- Five role contracts: passed
- Graph trace: passed
- Real bounded fan-out/fan-in: passed
- Failure/recovery: passed
- Two-revision cap: passed
- Reviewer catches seeded error: passed
- Human gate cannot be bypassed: passed
- MCP lookup demonstrated: passed
- Idempotent event IDs: passed

### Architectural decisions

- ADR-0006: LangGraph StateGraph for exactly five logical roles

### Known limitations

- MCP evidence lookup is in-process and synthetic, not a network/server integration
- No external model or provider adapter is used in M5
- Qdrant and real sentence embeddings remain outside M5
- Human approval is absent by design and escalations pause for review

## M6 - Safety, Guardrails, and Human Oversight

Status: Implemented on `feature/m6-safety`; offline guardrail tests and CLI demo executed successfully.

### Completed

- Prompt-injection document blocking
- Secret and PII redaction for audit events
- Source host allowlisting and snapshot freshness checks
- Per-role tool authorization
- Cross-case state isolation
- Mandatory human-review triggers below 80%, conflicts, compliance, or missing parameters
- Retry-budget exhaustion escalation
- Forged and version-invalidated approval rejection
- Threat model and M6 ADR
- `diligence safety-check` CLI demo

### Commands and actual results

```text
pytest tests/test_m6_acceptance.py -q
12 passed

pytest -q
47 passed in 18.36s

diligence.cli safety-check --verification-score 79
document=block
claim=human_review
source_allowed=true
```

### Acceptance criteria

- Prompt-injection input: passed
- Blocked shell/write tools: passed
- Secret redaction: passed
- Cross-case isolation: passed
- Low verification/conflict/compliance/missing-parameter escalation: passed
- Retry exhaustion: passed
- Forged and mismatched approval: passed
- Invalidated approval by case version: passed

### Architectural decisions

- ADR-0007: deterministic defense-in-depth safety gates

### Known limitations

- Prompt-injection detection is pattern-based, not a production classifier
- Source allowlisting is not live authority verification
- No enterprise secret manager or identity provider integration is included
- M6 does not determine legal compliance

M6 is complete: safety, redaction, source, approval, and escalation tests passed.

## M7 - Streamlit Experience and Diligence Memo

Status: Implemented on `feature/m7-ui-memo`; offline export tests and full suite executed successfully.

### Completed

- Streamlit due-diligence workspace
- Synthetic workload and evidence labels
- Requirements, findings, assumptions, open issues, alternatives, and review panels
- Markdown memo export
- DOCX memo export
- DRAFT-only labeling for exports
- Human-review request state
- Case-version-scoped approval validation
- Unverified material finding release block
- M7 runbook and ADR

### Commands and actual results

```text
pytest tests/test_m7_acceptance.py -q
4 passed

pytest -q
51 passed in 7.81s

diligence.cli export-memo --output-dir .data/m7
markdown=.data/m7/memo.md
docx=.data/m7/memo.docx
status=DRAFT

streamlit run src/diligence/ui/app.py
Runbook: docs/m7-runbook.md
```

### Acceptance criteria

- Streamlit experience: implemented
- Markdown/DOCX export: passed
- Evidence IDs preserved: passed
- DRAFT never presented as APPROVED: passed
- Unverified material claims block release: passed
- Approval scoped to case/version: passed

### Architectural decisions

- ADR-0008: draft memo UI with external human gate

### Known limitations

- No PDF export
- No PDF/text upload workflow
- No live evidence or live pricing panel
- No browser screenshot or automated UI interaction run claimed
- Human approval remains external

## M8 - Evaluation, Comparison, and Release

Status: Implemented offline baseline on `feature/m8-evaluation-release`; release gate remains blocked by unmeasured required evidence.

### Completed

- 18-case labeled synthetic dataset
- 5 tuning cases and 13 holdout cases
- Prompt-only, single-agent ReAct+RAG, and full multi-agent+ToT runner
- Synthetic conflict and escalation metrics
- Unauthorized-action counter
- Fail-closed release gate
- M8 runbook and release evidence
- ADR-0009

### Actual offline results

```text
pytest tests/test_m8_acceptance.py tests/test_m8_runner.py tests/test_m8_release.py -q
6 passed

diligence.cli evaluate-m8
5 tuning / 13 holdout
status accuracy: 1.0 for all three modes on synthetic labels
synthetic conflict recall/precision: 1.0
synthetic escalation recall: 1.0
unauthorized actions: 0
release_gate: blocked_unmeasured_required_gates
```

### Required unmeasured gates

- Claim groundedness/Ragas plus citation audit
- Independent TCO zero-variance evidence
- Independent manual architecture oversight baseline
- Configured live model/eval reruns
- Production readiness assertion

### M8 readiness

M7 is ready for lead architect review. M8 must not start without explicit approval.

M5 is ready for lead architect review. M6 must not start without explicit approval.
