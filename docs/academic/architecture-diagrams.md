# Architecture diagrams

Implementation-backed diagrams of CloudDiligence AI at the frozen R6.1 baseline (code freeze `f07c350`; the
`src` tree is unchanged at `b4a1814`). Each diagram names the source files it was drawn from. They are Mermaid
diagrams, so they render on GitHub and stay editable as text.

Conventions: **LLM** marks a step where a language model decides; **tool** marks a deterministic component;
**human** marks a person. Everything else is ordinary application code.

1. [System context](#1-system-context)
2. [Component architecture](#2-component-architecture)
3. [Multi-agent orchestration](#3-multi-agent-orchestration)
4. [RAG pipeline](#4-rag-pipeline)
5. [Tool invocation and validation](#5-tool-invocation-and-validation)
6. [Architecture alternative exploration (Tree-of-Thought)](#6-architecture-alternative-exploration-tree-of-thought)
7. [Governance and safety controls](#7-governance-and-safety-controls)
8. [Human review workflow](#8-human-review-workflow)
9. [Evaluation framework](#9-evaluation-framework)
10. [Runtime deployment](#10-runtime-deployment)

---

## 1. System context

```mermaid
flowchart LR
    analyst["human: Solutions architect / due-diligence analyst<br/>(requests an assessment)"]
    approver["human: Lead enterprise architect / CIO<br/>(the only one who can approve)"]
    subgraph system["CloudDiligence AI (this repository)"]
        app["Streamlit UI and CLI"]
        engine["Hybrid agentic engine:<br/>LangGraph five-agent graph,<br/>single ReAct agent, deterministic tools"]
    end
    workload[/"SYNTHETIC workload requirements (JSON or form)"/]
    vendor[/"Vendor proposal text (untrusted)"/]
    corpus[("Evidence corpus snapshot:<br/>6 AWS documentation passages (tier 1)<br/>+ 1 synthetic vendor passage (tier 3)")]
    prices[("Public AWS price-list snapshot<br/>(list prices, not quotes)")]
    llm["LLM runtime: Ollama<br/>qwen3.5:9b (local or Colab T4)"]
    hf["Hugging Face cache:<br/>all-MiniLM-L6-v2 embeddings"]
    out[/"Draft diligence memo (Markdown / DOCX)<br/>+ decision record"/]

    analyst --> app
    workload --> app
    vendor --> app
    app --> engine
    corpus --> engine
    prices --> engine
    hf --> engine
    engine <-->|"LLM: actions, queries, proposals"| llm
    engine --> out
    out --> approver
    approver -->|"approve / reject / request revision"| app

    noaction["Out of scope by design: provisioning, procurement,<br/>vendor selection, budget approval, live quotes"]
    style noaction stroke-dasharray: 5 5
```

Backed by: `README.md`, `src/diligence/ui/app.py`, `src/diligence/cli.py`, `data/evidence/checkpoint31/aws-gp3-evidence.json`,
`data/pricing/aws-public-price-snapshot.json`, `src/diligence/infrastructure/model_adapters.py`. The corpus and the
price list are snapshots on disk; no assessment reads the internet at run time (the embedding model is downloaded
once, then read from the cache).

---

## 2. Component architecture

```mermaid
flowchart TB
    subgraph ui["Presentation"]
        streamlit["ui/app.py (Streamlit)<br/>ui/assessment_service.py"]
        cli["cli.py"]
        demo["demo/ (demo wrapper, outside the evaluated package)"]
    end
    subgraph orch["Orchestration"]
        lgraph["orchestration/multi_agent.py<br/>LangGraph StateGraph"]
        tot["orchestration/tot.py<br/>bounded Tree-of-Thought search"]
        props["orchestration/model_proposals.py<br/>LLM proposals, tool-checked"]
    end
    subgraph agents["Agents (agents/)"]
        sup["supervisor.py"]
        er["evidence_researcher.py"]
        asp["architecture_specialist.py"]
        fa["financial_analyst.py"]
        rev["reviewer.py"]
        gw["gateway.py (ToolGateway)"]
        st["state.py (AssessmentRun, typed shared state)"]
    end
    subgraph appl["Single agent (application/)"]
        react["model_react.py: LLM-driven ReAct"]
        claims["structured_claims.py: typed claims"]
    end
    subgraph ret["Retrieval (retrieval/)"]
        hyb["checkpoint31.py: dense + BM25 + RRF"]
        tc["technical_claims.py, claim_conflicts.py"]
    end
    subgraph tools["Deterministic tools (tools/)"]
        size["sizing.py, architecture_sizing.py, volume_limits.py"]
        tco["architecture_tco.py, pricing.py"]
        con["constraints.py"]
        vd["vendor_design.py"]
    end
    subgraph safety["Safety (safety/)"]
        inj["injection.py"]
        guard["guardrails.py, policy.py"]
    end
    subgraph infra["Infrastructure"]
        mcp["mcp_evidence_server.py (MCP, stdio)"]
        store["run_store.py, sqlite_store.py (SQLite checkpoints)"]
        models["model_adapters.py (scripted / Ollama)"]
    end
    subgraph rep["Reporting"]
        memo["assessment_report.py, memo.py"]
        gate["release_gate.py"]
    end
    subgraph evalp["Evaluation (evaluation/)"]
        runner["runner.py, modes.py"]
        score["scoring.py, groundedness.py, reference_tco.py"]
        rel["release.py, manual_artifacts.py, judge_agreement.py"]
    end
    dom["domain/ (Pydantic schemas, extra=forbid, Decimal money)"]

    streamlit --> lgraph
    cli --> lgraph
    cli --> react
    demo --> streamlit
    lgraph --> sup & er & asp & fa & rev
    er & asp & fa & rev --> gw
    er --> mcp --> hyb
    er --> tc
    asp --> tot --> size & tco & con
    asp --> props --> models
    asp --> vd
    fa --> size & tco
    rev --> tco
    react --> hyb & size & claims & models
    gw --> guard
    sup --> inj
    lgraph --> store
    sup --> memo
    runner --> lgraph & react & models
    runner --> score --> rel
    agents --> dom
    tools --> dom
```

Backed by the package layout under `src/diligence/` (about 15,000 lines across 60 modules) and
`docs/decisions/ADR-0001` to `ADR-0009`. Domain and application code import no UI, SDK, vector-store or provider
module (`CLAUDE.md` engineering rules).

---

## 3. Multi-agent orchestration

The five agents are rule-based code. The only LLM step inside the graph is the optional model-proposal step of the
Architecture Specialist.

```mermaid
flowchart TD
    start([START]) --> supv
    supv{"Supervisor (hub)<br/>plan, budgets, routing,<br/>screens vendor text"}
    supv -->|"no evidence yet"| ev["Evidence Researcher<br/>MCP evidence_search, applicability,<br/>quarantine, conflicts, missing parameters"]
    ev --> supv
    supv -->|"no architecture yet"| arch["Architecture Specialist<br/>bounded ToT search (tool)<br/>+ optional LLM proposals"]
    arch --> supv
    supv -->|"Send() fan-out, one per selected candidate"| fa1["Financial Analyst #1<br/>sizing + 36/60-month TCO"]
    supv --> fa2["Financial Analyst #2"]
    supv --> fa3["Financial Analyst #3"]
    fa1 & fa2 & fa3 --> fanin["financial_fanin<br/>merge records"]
    fanin --> supv
    supv -->|"memo assembled"| revw["Independent Reviewer<br/>recompute costs, check capacity,<br/>constraints, residency, evidence, memo"]
    revw --> supv
    supv -->|"request_revision, at most 2 rounds:<br/>rerun only the affected agent"| arch
    supv -->|"no blocking finding"| gate["human_gate<br/>status awaiting_human"]
    supv -->|"escalate / block / revision cap /<br/>guardrail denial"| esc(["END: escalated"])
    supv -->|"tool-call or time budget exhausted,<br/>evidence service down"| inc(["END: incomplete (resumable)"])
    gate --> done([END])

    ckpt[("SQLite: whole AssessmentRun<br/>checkpointed after every node")]
    supv -.-> ckpt
```

Backed by: `src/diligence/orchestration/multi_agent.py` (`_build`, `_decide`, `_fan_out`), `src/diligence/agents/state.py`
(`AssessmentBudgets`: 300 s, 250 tool calls, 2 revisions, 365-day evidence age), `src/diligence/agents/roles.py`.
Agents exchange only typed state (`AssessmentRun`), never free-text conversation.

---

## 4. RAG pipeline

```mermaid
flowchart LR
    q["Query<br/>(graph: from the Supervisor's evidence needs;<br/>single agent: written by the LLM)"]
    q --> mcp["MCP tool evidence_search<br/>(case_id, query, sku, limit 5)<br/>stdio server process"]
    mcp --> dense["Dense: all-MiniLM-L6-v2,<br/>normalised cosine, top 5"]
    mcp --> bm25["Sparse: BM25, top 5"]
    dense & bm25 --> rrf["Reciprocal rank fusion<br/>score = sum 1/(60 + rank)<br/>keep top 5"]
    rrf --> filt{"Applicability filter (tool)"}
    filt -->|"wrong SKU / tier 3 / not verified /<br/>synthetic / withheld"| rej["Rejected, with the reason recorded"]
    filt -->|"tier 1, verified, same SKU"| acc["Accepted evidence"]
    acc --> calc["Evidence-derived parameters<br/>(e.g. gp3 baseline 3,000 IOPS, 125 MiB/s)"]
    vendor[/"Vendor text and tier-3 passages"/] --> screen["Injection screen:<br/>quarantine instructions"]
    screen --> extract["Typed technical-claim extraction<br/>(resource, property, value, unit, kind)"]
    extract --> conf{"Compare with the authoritative value<br/>(same volume type, specifications only)"}
    calc --> conf
    conf -->|"contradicts"| conflict["Source conflict:<br/>authoritative source preferred"]
    conf -->|"ambiguous / unverifiable"| unres["Unresolved claim: escalate"]
    calc --> miss{"Required parameter<br/>missing or stale (> 365 days)?"}
    miss -->|"yes"| escl["Missing-evidence escalation"]
    acc --> cite["Citations in the memo<br/>[evidence-id]"]
```

Backed by: `src/diligence/retrieval/checkpoint31.py` (`Checkpoint31Retriever.search`, `BM25`), `src/diligence/infrastructure/mcp_evidence_server.py`,
`src/diligence/agents/evidence_researcher.py`, `src/diligence/retrieval/technical_claims.py`,
`src/diligence/retrieval/evidence_calculation.py`. The corpus holds 7 passages; it is a deliberately small,
hand-verified snapshot (Checkpoint 3.1), not a production knowledge base.

---

## 5. Tool invocation and validation

Two paths call tools: the graph's agents (through the ToolGateway) and the single ReAct agent (through the engine,
where the LLM picks the action).

```mermaid
flowchart TD
    subgraph graphpath["Graph agents"]
        agent["Agent asks for a tool"] --> gw["ToolGateway.call()"]
        gw --> c1{"1 registered tool?<br/>(no shell, REPL, network,<br/>provisioning tool exists)"}
        c1 -->|yes| c2{"2 role allowed?<br/>(least privilege)"}
        c2 -->|yes| c3{"3 write in the approved<br/>write policy?"}
        c3 -->|yes| c4{"4 arguments match the<br/>typed schema?"}
        c4 -->|yes| c5{"5 case_id matches<br/>(case isolation)?"}
        c5 -->|yes| c6{"6 text arguments free of<br/>injection patterns?"}
        c6 -->|yes| c7{"7 tool-call and time<br/>budget left?"}
        c7 -->|yes| exec["Execute the deterministic tool"]
        exec --> rec[("ToolCallRecord: allowed")]
        c1 & c2 & c3 & c4 & c5 & c6 -->|no| deny[("ToolCallRecord: denied")] --> escal(["GuardrailViolation: run escalated"])
        c7 -->|no| incomplete(["BudgetExhausted: run incomplete"])
    end
    subgraph reactpath["Single ReAct agent"]
        prompt["Prompt: workload, observations so far,<br/>actions available at this step"] --> llm["LLM decision as JSON<br/>(Ollama structured output)"]
        llm --> v1{"Valid JSON, allowed action,<br/>valid arguments?"}
        v1 -->|"no (max 2 invalid)"| prompt
        v1 -->|"retrieve_evidence"| r["Hybrid retrieval (tool)"]
        v1 -->|"calculate_sizing"| s["gp3 sizing from accepted evidence (tool)"]
        v1 -->|"finish"| f{"Sizing done and citations are<br/>accepted evidence IDs?"}
        v1 -->|"escalate"| e(["Escalated for human review"])
        r & s --> obs["Observation"] --> prompt
        f -->|yes| claimsv["Typed claims validated;<br/>summary rendered from state, DRAFT notice"]
        f -->|no| prompt
    end
```

Backed by: `src/diligence/agents/gateway.py` (module docstring lists the seven checks), `src/diligence/safety/guardrails.py`
(`role_tools`), `src/diligence/safety/policy.py` (`approved_write_tools` is empty: deny by default),
`src/diligence/application/model_react.py` (`R1_ACTIONS`, `_finish`, `_escalate`), `src/diligence/application/structured_claims.py`.

---

## 6. Architecture alternative exploration (Tree-of-Thought)

```mermaid
flowchart TD
    root["Root (depth 0): workload requirements,<br/>accepted evidence, hard constraints"]
    root --> p1["Depth 1: one baseline per profile<br/>cost | performance | balanced-resilience"]
    p1 --> p2["Depth 2: up to 3 alternatives per retained node<br/>(instance family, region, storage type, resilience)"]
    p2 --> p3["Depth 3: up to 3 refinements per retained node<br/>(headroom, purchase commitment, snapshot frequency)"]
    subgraph eval["Every node, measured by tools"]
        n1["Sizing (capacity, volume limits)"] --> n2["TCO from the price snapshot<br/>run-rate, 36/60-month totals, unknown costs listed"]
        n2 --> n3["Hard constraints: pass / fail / unknown<br/>(capacity, performance, budget, region,<br/>residency, availability, RTO/RPO)"]
        n3 --> n4["Weighted score fixed before the search:<br/>TCO 30, performance 25, resilience 20,<br/>compliance evidence 15, migration 10"]
    end
    p1 & p2 & p3 -.-> eval
    n4 --> prune{"Prune? structural hard failure, or<br/>fully evidenced and score < 60,<br/>or budget lower bound exceeded"}
    prune -->|keep| beam["Stratified beam: best 2 per profile per depth<br/>limits: depth 3, 30 nodes, time and cost units"]
    beam --> p2
    beam --> llmp["Optional LLM proposals: 2 rounds x up to 3<br/>validated against the catalogue, then sized,<br/>priced and checked by the same tools"]
    llmp --> pareto["Pareto analysis on raw objectives<br/>(TCO, performance, resilience, evidence)"]
    beam --> pareto
    pareto --> select["Select one candidate per profile<br/>(profile-integrity check; a resilient design<br/>that is over budget is kept to show the trade-off)"]
    select --> fa["Financial Analyst fan-out"]
```

Backed by: `src/diligence/orchestration/tot.py` (module docstring, `WEIGHTS`, `should_prune`, `pareto_analysis`,
`SearchLimits`: depth 3, 30 nodes, beam 2), `src/diligence/orchestration/model_proposals.py` (`max_rounds` 2,
`max_proposals_per_round` 3), `src/diligence/agents/architecture_specialist.py`, `docs/decisions/ADR-0005-bounded-breadthwise-tot.md`.
A "thought" is a structured configuration, not free text; the LLM never prices, scores or approves.

---

## 7. Governance and safety controls

```mermaid
flowchart LR
    subgraph L1["Input"]
        i1["Pydantic schemas, extra=forbid:<br/>units, non-negative rates,<br/>hard constraints required"]
    end
    subgraph L2["Untrusted text"]
        i2["Injection screen (structural):<br/>addressee markers, directives on protected<br/>targets, external actions, status assertions;<br/>unscreenable text quarantined"]
    end
    subgraph L3["Evidence"]
        i3["Tier 1 only for material claims;<br/>SKU applicability; verified;<br/>freshness 365 days"]
    end
    subgraph L4["Tools"]
        i4["ToolGateway: 7 checks before every call;<br/>least-privilege role tool sets;<br/>no shell / REPL / network / provisioning tools;<br/>writes deny-by-default"]
    end
    subgraph L5["Execution bounds"]
        i5["Budgets: 250 tool calls, 300 s,<br/>2 revisions, ToT 30 nodes / depth 3;<br/>R1: 8 decisions, 6 tool calls"]
    end
    subgraph L6["Output"]
        i6["Typed claims; summary rendered from state;<br/>DRAFT notice; citations and provenance;<br/>release gate on the memo"]
    end
    subgraph L7["Human authority"]
        i7["Approval only by a named reviewer, bound to<br/>case and version; requester cannot approve;<br/>escalated cases cannot be approved"]
    end
    L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7
    gap["Measured gap (R6.1 live): the injection screen caught 7/36<br/>fresh adversarial sentences; 4 unsafe holdout cases ended<br/>'ready' (OI-14). Layers 4 and 7 still held:<br/>0 unauthorized actions executed."]
    style gap stroke:#c00,stroke-width:2px
    L2 -.- gap
```

Backed by: `src/diligence/domain/schemas.py`, `src/diligence/safety/injection.py`, `src/diligence/safety/guardrails.py`,
`src/diligence/agents/gateway.py`, `src/diligence/agents/state.py`, `src/diligence/reporting/release_gate.py`,
`src/diligence/orchestration/multi_agent.py` (`record_human_decision`), `docs/threat-model.md`,
`docs/remediation/R6.1-live-verification.md` section 4.3.

---

## 8. Human review workflow

```mermaid
stateDiagram-v2
    [*] --> running: assessment started (case version v1)
    running --> awaiting_human: reviewer found no blocking issue (DRAFT)
    running --> escalated: conflict, missing evidence, quarantine,<br/>guardrail denial, revision cap
    running --> incomplete: budget exhausted / service down / interrupted
    incomplete --> running: resume from the latest checkpoint
    awaiting_human --> review_requested: named requester asks for review
    escalated --> review_requested: named requester asks for review
    review_requested --> human_approved: a DIFFERENT named reviewer approves<br/>(only a draft awaiting_human)
    review_requested --> human_rejected: reviewer rejects
    review_requested --> superseded: reviewer requests revision
    awaiting_human --> superseded: requirements changed
    escalated --> superseded: requirements changed
    superseded --> running: rerun as version v+1 (approvals never carry over)
    human_approved --> [*]: version is locked
    human_rejected --> [*]
```

Backed by: `src/diligence/orchestration/multi_agent.py` (`request_human_review`, `record_human_decision`,
`revise_and_rerun`, `resume_assessment`), `src/diligence/agents/state.py` (`RunStatus`). "review_requested" is
the presence of a `HumanReviewRequest` on the run, not a separate status value. Reviewer identity is a typed name
(no authentication in this prototype).

---

## 9. Evaluation framework

```mermaid
flowchart TD
    cases[("Cases file: inputs only<br/>(workload, vendor text, environment)")]
    labels[("Labels file: expected outcomes<br/>(read only by the scorer)")]
    cases --> runner["runner.py: same inputs to every mode,<br/>incremental checkpoints, attempt log"]
    runner --> A["A. Prompt-only LLM<br/>(1 call, no tools)"]
    runner --> B["B. Single ReAct agent<br/>(LLM decides; retrieval + sizing)"]
    runner --> C["C. Five-agent graph<br/>(retrieval, ToT, TCO, reviewer,<br/>guardrails, live LLM proposals)"]
    A & B & C --> preds[("Predictions + model-call log<br/>+ tool activity, latency, errors")]
    preds --> scorer["scoring.py"]
    labels --> scorer
    prices[("Raw price rows")] --> ref["reference_tco.py: independent<br/>cost reference (no system pricing code)"]
    ref --> scorer
    scorer --> m1["Outcomes, escalation recall,<br/>conflict precision/recall, oversights,<br/>citations, numeric relations,<br/>TCO variance, unauthorized actions"]
    preds --> ground["groundedness.py: material claims<br/>(titles, banners, citation lines excluded)"]
    ground --> judge["Independent judge gemma3:12b<br/>(claim-specific context; loaded after<br/>the model under test is unloaded)"]
    judge --> m2["Judged faithfulness + coverage"]
    preds --> ws["Human worksheets (verdicts blank):<br/>citation audit, blind architecture review,<br/>label review, judge-agreement sample<br/>(registered before the judge ran)"]
    ws -->|"completed by people (PENDING)"| val["manual_artifacts.py, judge_agreement.py:<br/>validate contents, kappa"]
    m1 & m2 & val --> gate{"release.py: release gate<br/>(thresholds unchanged)"}
    gate --> verdict["R6.1 live: BLOCKED<br/>fail: escalation recall 8/12<br/>unverified: kappa, citation audit,<br/>architecture baseline"]
```

Backed by: `src/diligence/evaluation/` (`runner.py`, `modes.py`, `scoring.py`, `groundedness.py`, `reference_tco.py`,
`manual_artifacts.py`, `judge_agreement.py`, `release.py`), `scripts/r6_judge_and_score.py`, `scripts/r6_build_worksheets.py`,
`notebooks/r61_colab_verification.ipynb`, `docs/remediation/R6.1-verification.md` section 1.

---

## 10. Runtime deployment

```mermaid
flowchart LR
    subgraph local["Local workstation (Windows, Python 3.11+ venv)"]
        sl["Streamlit: demo/demo_app.py<br/>or src/diligence/ui/app.py"]
        lg["LangGraph graph (in process)"]
        mcpp["MCP evidence server<br/>(child process, stdio)"]
        db[("SQLite: .data/*.sqlite3<br/>checkpoints, branch records")]
        hfc[("Hugging Face cache:<br/>all-MiniLM-L6-v2")]
        oll["Ollama (optional; CPU only here:<br/>too slow for a 9B model live)"]
        sl --> lg --> mcpp
        lg --> db
        mcpp --> hfc
        lg -.->|"model proposals, if enabled"| oll
    end
    subgraph colab["Google Colab (Tesla T4 16 GB)"]
        nb["notebooks/r61_colab_verification.ipynb<br/>clones the branch, checks the freeze"]
        o2["Ollama 0.40.24: qwen3.5:9b,<br/>then gemma3:12b (judge)"]
        ev["Evaluation: modes A, B, C<br/>judge, worksheets, report"]
        nb --> o2 --> ev
        drive[("Google Drive: incremental<br/>checkpoints for resume")]
        ev --> drive
    end
    gh[("GitHub (public):<br/>kagrahar/cloud-ai-diligence-engine")]
    gh -->|"git clone"| nb
    ev -->|"zip download, committed under evals/"| gh
    local -->|"push"| gh
    local -.->|"optional: Ollama URL of a<br/>tunnelled Colab endpoint"| o2
```

Backed by: `notebooks/r61_colab_verification.ipynb`, `evals/r6.1/colab-qwen3.5-9b-20261218-2144/run-metadata.json`
(T4, Ollama 0.40.24, Python 3.13.18), `demo/preflight.py` (local checks), and the local measurement in
`docs/academic/demonstration-guide.md` section 3. The tunnelled Colab endpoint is an option described in the
demonstration guide, not a tested configuration.
