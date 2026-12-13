# Requirements Traceability

| Requirement | Source | M1 implementation | Verification |
|---|---|---|---|
| Typed workload requirements | Implementation plan section 5 | `WorkloadRequirements` and `MeasuredValue` | Unit and missing constraint tests |
| Typed evidence and claims | Implementation plan section 5 | `EvidenceRecord`, `Claim` | Evidence round-trip test |
| Typed candidates/TCO/review/approval | Implementation plan section 5 | Domain schemas | Pydantic validation tests |
| Durable case state | M1/M2 foundation | SQLite store | State round-trip test |
| ReAct observe-act-observe loop | M2, Checkpoint 2.1 | `ReActEngine` | Trace action sequence test |
| GP3 sizing and storage TCO | M2 | Typed sizing/TCO tools | Independent decimal reference test |
| Bounded retries and timeout | M2 | Execution limits | Budget and timeout tests |
| Durable pause/resume | M2 | SQLite state/action traces | Pause/resume CLI verification |
| Hybrid retrieval | M3, Checkpoint 3.1 | BM25 + TF-IDF cosine + RRF | Retrieval ranking test |
| Exact SKU/region filtering | M3 | Retriever applicability filter | Wrong-SKU test |
| Source freshness | M3 | Effective-date cutoff | Stale evidence test |
| Conflict/missing evidence escalation | M3 | Arbitration rules | Conflict and missing tests |
| Bounded breadth-wise ToT | M4, Checkpoint 4.1 | Stratified beam search | Node/depth/hard-pruning tests |
| Weighted critic and Pareto analysis | M4 | Deterministic score and dominance rules | Tie/Pareto/no-feasible tests |
| Search timeout/cost bounds | M4 | Execution limits and incomplete status | Deadline/cost tests |
| Exactly five logical agents | M5, Checkpoint 5.1 | Typed role contracts | Role contract test |
| LangGraph fan-out/fan-in | M5 | `StateGraph` orchestration | Graph trace and fanout/fanin tests |
| Independent review revision cap | M5 | Reviewer loop | Revision and escalation tests |
| Mandatory human gate | M5 | Human-gate terminal state | Human bypass test |
| MCP evidence lookup | M5 | Scoped typed evidence adapter | MCP lookup test |
| Prompt-injection and secret redaction | M6, Checkpoint 6.1 | Safety guardrails | Adversarial input tests |
| Streamlit case and human-review experience | M7 | Draft memo UI | Browser runbook and export tests |
| Markdown and DOCX export | M7 | Reporting exporters | Markdown/DOCX tests |
| Draft-only release and scoped approval | M7 | Release gate | Evidence and case-version tests |
| 18 labeled M8 cases with tuning/holdout split | M8 | Synthetic JSON dataset | Dataset integrity tests |
| Prompt/single-agent/multi-agent comparison | M8 | Deterministic evaluation runner | Runner and release tests |
| Fail-closed release gate | M8 | Required-target blocker | Release gate test |
| Source allowlist and stale evidence | M6 | Source and snapshot validators | Source/staleness tests |
| Per-role least privilege | M6 | Role tool allowlist | Role authorization test |
| Human escalation and forged approval | M6 | Guardrail decisions and approval binding | Escalation/approval tests |
| Cross-case isolation | M6 | Case ID identity check | Isolation test |
| Offline scripted model | M1 acceptance | Scripted model adapter | CLI smoke test |
| Three synthetic workloads | M1 acceptance | Infrastructure fixtures | Fixture test |
| Synthetic priced data | M1 acceptance | JSON pricing fixture | Fixture labeling and test review |
| Deny unapproved writes | M1 safety gate | Tool policy | Policy test |
| Architecture and ADR evidence | M1 acceptance | Architecture doc and ADRs | Repository review |

## Known source gaps

- Module 1–6 course materials were not present in the inspected workspace.
- The proposal and checkpoint text files were copied from the parent workspace into `references/`; the proposal PDF is retained there.
