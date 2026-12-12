# ADR-0007: Defense-in-Depth Safety Gates

- Status: Accepted for M6
- Date: 2026-12-12

## Context

M6 requires code-enforced safety gates for tool use, source validity, case isolation, human approval, and audit output.

## Decision

Implement deterministic guardrails in the safety package. Block prompt-injection patterns, redact secrets and PII in audit text, require allowlisted sources, enforce role tool permissions, escalate low verification/conflicts/compliance/missing parameters, and bind approvals to immutable case/version and actor.

## Consequences

- Agent-generated text cannot approve or release itself.
- Tool policy remains deny-by-default.
- Human approval is represented as a separate application decision, not proof of legal compliance.
