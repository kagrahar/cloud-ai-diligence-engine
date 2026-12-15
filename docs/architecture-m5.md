# M5 Multi-Agent Workflow

> **Superseded.** This M5 diagram described placeholder fan-out with synthetic candidate identifiers. The functional design (R3) is in [architecture.md](architecture.md) and [remediation/R3-verification.md](remediation/R3-verification.md). Kept for history.

```mermaid
flowchart TD
    S[Supervisor] --> E[Evidence Researcher]
    E --> F[Architecture Fan-out]
    F --> C1[Cost Candidate]
    F --> C2[Performance Candidate]
    F --> C3[Balanced-Resilience Candidate]
    C1 --> FI[Fan-in]
    C2 --> FI
    C3 --> FI
    FI --> FIN[Financial Analyst]
    FIN --> M[Supervisor Memo Draft]
    M --> R[Independent Reviewer]
    R -->|Approve| H[Human Gate]
    R -->|Revision 1-2| M
    R -->|Revision Exhausted| X[Escalate]
```

The graph is controlled by LangGraph. SQLite persists checkpoints and action traces. MCP evidence lookup is scoped and read-only. No human decision is synthesized by the graph.
