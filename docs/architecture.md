# M1 Architecture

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
