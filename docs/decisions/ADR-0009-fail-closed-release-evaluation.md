# ADR-0009: Fail-Closed M8 Release Evaluation

- Status: Accepted for M8
- Date: 2026-12-13

## Context

M8 defines release targets for groundedness, conflict recall, TCO precision, unauthorized actions, and independent manual oversight. Synthetic status labels must not be presented as measured production or live-model results.

## Decision

Implement an offline 18-case labeled runner and a fail-closed release gate. Required targets that are unavailable remain explicit blockers. No 95%/90%/zero-variance claim is inferred from synthetic status matching.

## Consequences

- The offline runner is reproducible but not production evidence.
- The release gate blocks until groundedness, independent TCO, and manual baseline evidence are supplied.
- Live provider and Ragas integrations can later add metrics without overstating offline results.
