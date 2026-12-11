# ADR-0001: Clean Architecture and Typed Domain Schemas

- Status: Accepted for M1
- Date: 2026-12-11

## Context

The system must support future agent, retrieval, provider, UI, and storage implementations without cross-layer coupling.

## Decision

Use domain/application/infrastructure package boundaries. Define Pydantic runtime schemas in the domain layer. Implement storage and model adapters in infrastructure behind application protocols.

## Consequences

- M1 domain contracts can be validated independently of external systems.
- SQLite and model implementations can be replaced without changing domain types.
- Pydantic imports remain localized to schema definitions and schema-aware infrastructure serialization.
