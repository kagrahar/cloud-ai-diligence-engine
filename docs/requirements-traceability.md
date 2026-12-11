# Requirements Traceability

| Requirement | Source | M1 implementation | Verification |
|---|---|---|---|
| Typed workload requirements | Implementation plan section 5 | `WorkloadRequirements` and `MeasuredValue` | Unit and missing constraint tests |
| Typed evidence and claims | Implementation plan section 5 | `EvidenceRecord`, `Claim` | Evidence round-trip test |
| Typed candidates/TCO/review/approval | Implementation plan section 5 | Domain schemas | Pydantic validation tests |
| Durable case state | M1/M2 foundation | SQLite store | State round-trip test |
| Offline scripted model | M1 acceptance | Scripted model adapter | CLI smoke test |
| Three synthetic workloads | M1 acceptance | Infrastructure fixtures | Fixture test |
| Synthetic priced data | M1 acceptance | JSON pricing fixture | Fixture labeling and test review |
| Deny unapproved writes | M1 safety gate | Tool policy | Policy test |
| Architecture and ADR evidence | M1 acceptance | Architecture doc and ADRs | Repository review |

## Known source gaps

- Module 1–6 course materials were not present in the inspected workspace.
- The proposal and checkpoint text files were copied from the parent workspace into `references/`; the proposal PDF is retained there.
