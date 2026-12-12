# ADR-0005: Bounded Breadth-wise Tree-of-Thought Search

- Status: Accepted for M4
- Date: 2026-12-12

## Context

Architecture alternatives require multiple objective profiles and bounded refinements. A linear chain may commit too early, while unrestricted branching may exceed cost and latency limits.

## Decision

Use deterministic breadth-wise stratified beam search. Depth 0 contains requirements; depth 1 contains three objective profiles; depth 2 contains up to three configurations per profile; depth 3 contains up to three refinements per retained configuration. Retain up to two candidates per profile.

Apply hard-constraint pruning before weighted scoring. Use the 30% TCO, 25% performance, 20% resilience, 15% compliance evidence, and 10% migration weighting defined by the implementation contract. Unknown evidence is pending and never scored as pass.

## Consequences

- Search is bounded by depth, node count, cost units, and wall-clock deadline.
- CrewAI, LangGraph, LangChain, and MCP integration are deferred to their own milestone boundaries.
- Branch traces are reproducible and auditable in M4's pure-Python implementation.
