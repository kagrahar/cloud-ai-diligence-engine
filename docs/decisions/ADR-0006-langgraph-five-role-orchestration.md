# ADR-0006: LangGraph for Exactly Five Logical Agents

- Status: Accepted for M5
- Date: 2026-12-12

## Context

M5 requires one coordinated workflow across research, architecture, finance, review, and human oversight. A second independent orchestration framework would create duplicate state and retry semantics.

## Decision

Use LangGraph `StateGraph` as the M5 application workflow controller. Preserve exactly five logical role contracts: supervisor, evidence researcher, architecture specialist, financial analyst, and independent reviewer.

Use bounded concurrent profile preparation for fan-out and a fan-in batch before memo assembly. Persist action traces and case checkpoints in SQLite. Do not infer human approval.

## Consequences

- LangGraph controls the M5 graph sequence and conditional reviewer routing.
- CrewAI and MCP dependencies are not used to launch independent graphs or state managers.
- MCP-style evidence lookup is a typed scoped adapter backed by synthetic evidence IDs in M5.
