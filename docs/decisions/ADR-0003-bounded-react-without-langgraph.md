# ADR-0003: Bounded ReAct Loop for M2

- Status: Accepted for M2
- Date: 2026-12-11

## Context

Checkpoint 2.1 requires an observable ReAct baseline with memory, typed tools, bounded retries, and durable pause/resume. M2 precedes the milestone that introduces LangGraph and multi-agent orchestration.

## Decision

Implement a deterministic, typed Python ReAct engine for M2. Persist case state and concise action traces in SQLite. Expose only allowlisted sizing and synthetic TCO tools. Use step, tool-call, and wall-clock limits.

## Consequences

- M2 provides a reproducible single-agent baseline without introducing framework orchestration prematurely.
- LangGraph remains the sole application workflow controller only in later milestones, as required by the implementation contract.
- Synthetic TCO results are labeled and never treated as live pricing.
