# M6 Threat Model

## Assets

- Evidence provenance and verification state
- Case state and branch-local findings
- TCO calculations and candidate assumptions
- Human approval records
- Audit logs

## Threats and mitigations

| Threat | Required mitigation | M6 implementation |
|---|---|---|
| Prompt injection | Distrust document instructions | Block known override patterns |
| Retrieval poisoning | Allowlist, verification, applicability | Source and evidence checks |
| Tool misuse | Per-role least privilege and deny-by-default | Role tool authorization |
| Stale evidence | Effective-date freshness check | Snapshot age validation |
| Cross-case leak | State and identity isolation | Case ID comparison |
| State corruption | Pydantic schemas and immutable approval version | Frozen models and version binding |
| Runaway cost | Retry/time/tool budgets | Retry escalation and existing execution limits |
| Reviewer bypass | Human gate and separate approval record | Mandatory waiting state; no inferred approval |
| Secret/PII disclosure | Redact before audit retention | Audit event redaction |
| Forged approval | Bind case, version, actor | Approval validation |

## Residual risk

M6 is deterministic offline coverage. It does not prove legal compliance, perform live source verification, or replace enterprise identity and secrets infrastructure.
