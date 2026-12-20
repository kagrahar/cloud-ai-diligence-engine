# Architecture

> Current architecture after remediation R1–R6.1 (R6.1 changed detection and extraction rules, not the structure).
> Ten implementation-backed diagrams are in [academic/architecture-diagrams.md](academic/architecture-diagrams.md).
> The original M1 section is kept unchanged below for history.

## A hybrid agentic system

CloudDiligence AI is a **hybrid agentic system**. It combines LLM-based decisions, deterministic specialist
components, evidence retrieval and graph-based orchestration. Each decision is assigned to the component that can
be checked: the language model chooses actions, queries and candidate ideas; deterministic tools produce every
number, status and constraint result; a human makes every approval.

```mermaid
flowchart TD
    UI[Streamlit UI / CLI] --> SUP
    subgraph Graph[LangGraph supervisor hub, SQLite checkpoints]
      SUP[Supervisor: plan, budgets, guardrail screen of vendor text] --> ER[Evidence Researcher]
      ER -->|MCP stdio| MCP[(MCP evidence server: hybrid dense + BM25 + RRF)]
      ER --> AS[Architecture Specialist: bounded ToT over price-list configurations]
      AS -. optional .-> LLMP[LLM proposals, tool-checked]
      AS --> FA1[Financial Analyst xN in parallel: sizing + 36/60-month TCO]
      FA1 --> REV[Independent Reviewer: recalculation, constraints, evidence support]
      REV -->|discrepancy, cap 2| AS
      REV --> GATE{Human gate}
    end
    GATE --> MEMO[Draft memo + release gate]
    GW[[Tool gateway: role allowlists, deny-by-default writes]] -.-> ER & AS & FA1 & REV
```

| Path | LLM decides | Deterministic components decide |
|---|---|---|
| Single agent (`r1-react`, evaluation mode B) | next action, retrieval queries, when to finish or escalate, the final rationale | sizing; typed-claim validation (requirement, verified specification, calculated result, assumption, unverified constraint); the summary text, rendered from validated claims with a fixed DRAFT notice |
| Five-agent graph (evaluation mode C) | optional extra architecture proposals | evidence applicability and conflicts, candidate enumeration and pruning, profile integrity, TCO, constraints, vendor-design review, review and revision, memo |
| Prompt-only baseline (evaluation mode A) | everything (used only as a comparison baseline) | nothing |

Untrusted content (vendor proposals, tier-3 passages) is screened by a structural instruction detector
(`safety/injection.py`); text that tries to override policy, bypass review, mark the assessment approved or final,
manipulate agents, alter budget or compliance requirements or trigger external actions is quarantined and the
case escalates. Tool permissions and the human approval boundary are enforced in code regardless of any text.

Implemented vs. future commercial capabilities are listed in the README.

---

# M1 Architecture (historical)

## Scope

M1 establishes the repository, typed domain contracts, durable SQLite-backed storage, deterministic scripted model, synthetic fixtures, policy gates, and test harness. It deliberately does not add LangGraph, retrieval, model orchestration, or financial calculations.

## Dependency direction

```mermaid
flowchart LR
    CLI --> Application
    CLI --> Infrastructure
    Application --> Domain
    Infrastructure --> Application
    Infrastructure --> Domain
    Safety --> Domain
```

The domain and application packages do not depend on Pydantic framework features beyond domain schema definitions; infrastructure adapters implement application protocols.

## M1 decisions

- Pydantic is used for runtime schema validation.
- SQLite stores state and evidence metadata without becoming the application workflow controller.
- The scripted model adapter is deterministic and offline.
- Tool authorization is deny-by-default; M1 approves evidence lookup and case reads only.
- Pricing fixtures are synthetic and are never represented as live rates.

## M1 boundary

No agent loop, cloud provider call, vector database, human approval workflow, or memo export exists yet.
