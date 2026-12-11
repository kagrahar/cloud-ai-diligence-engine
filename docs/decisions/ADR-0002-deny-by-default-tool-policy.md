# ADR-0002: Deny-by-Default Tool Policy

- Status: Accepted for M1
- Date: 2026-12-11

## Context

M1 must reject unapproved write tools and establish a safe foundation before agent workflows are added.

## Decision

Use a default-deny policy. M1 permits only the `evidence_lookup` and `case_read` read tools. It permits no write tools.

## Consequences

- No M1 code path can execute shell, cloud, provisioning, or unrestricted write operations.
- Policy approval must be explicit before M2 tool implementation.
