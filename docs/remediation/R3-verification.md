# R3 - Functional Multi-Agent Orchestration: Validation and Verification

Status: **IMPLEMENTED AND VERIFIED OFFLINE (deterministic agents, real MCP, real retrieval). READY FOR
LEAD ARCHITECT REVIEW.** R3 is not declared complete by this report; completion is the lead
architect's decision (section 9).

Branch: `feature/r3-multi-agent` (from `main` at `387cb5d`, which contains R2 via PR #14).
R2 approval: the user's instruction "proceed with next milestone" after the R2 merge was taken as
approval of R2.

## 1. Validation of the pre-R3 implementation

| Component | What it did before R3 | Verdict |
|---|---|---|
| `agents/roles.py` | Five dataclasses holding a name and a one-line description | Placeholder: no behaviour |
| `agents/mcp_evidence.py` | Ordinary Python function returning the constant `ev-gp3-synthetic` (or "escalate" for io2) | Not MCP, not retrieval |
| `orchestration/multi_agent.py` | LangGraph chain whose nodes appended fixed event strings | Placeholder graph |
| Architecture fan-out | Built ID strings `candidate-<case>-<profile>` in a thread pool | No candidates |
| Fan-in | Set `fanin_count = 1` | Bookkeeping only |
| Reviewer | Requested a revision only when `seed_error=True`; never inspected anything | Not a review |
| Human gate | Set `status = "ready_for_human"` | No persistence or decision handling |
| Guardrails | `M6Guardrails` existed but no tool call went through it | Not enforced at runtime |

## 2. What was implemented

| Area | Implementation |
|---|---|
| Typed shared state | `agents/state.py`: `AssessmentRequest`, `ExecutionPlan`, `EvidenceFinding` (passages, applicability, conflicts, missing parameters), `ArchitectureFinding` (real `ArchitectureCandidate` objects), `FinancialRecord`, `ReviewOutcome`, `MemoDraft`, events, tool-call audit, all in one frozen `AssessmentRun` |
| Runtime guardrails | `agents/gateway.py` `ToolGateway`: every tool call checked before execution (registered tool, role permission, approved write policy, typed arguments, case isolation, injection screen, tool and time budgets) and recorded allowed or denied |
| MCP | `infrastructure/mcp_evidence_server.py`: FastMCP server (official `mcp` 1.30 SDK) with `evidence_search` (Checkpoint 3.1 hybrid retriever), `branch_record_put`, `branch_records_list`, bound to one case. `agents/mcp_client.py`: synchronous client over stdio (separate process) or in-memory streams |
| Supervisor | `agents/supervisor.py`: plans evidence needs from the workload's fields, delegates, enforces budgets, applies targeted revisions (cap 2), decides escalation, assembles the memo from state |
| Evidence Researcher | `agents/evidence_researcher.py`: queries through MCP, applicability checks (retriever acceptance, need relevance, allowlist, freshness), quarantine of injected text, missing parameters, numeric conflict detection against authoritative values |
| Architecture Specialist | `agents/architecture_specialist.py`: R2 search on accepted evidence only, optional model proposals, branch records via MCP, one selected candidate per profile |
| Financial Analyst | `agents/financial_analyst.py`: per candidate (parallel), capacity recheck and 36/60-month TCO |
| Independent Reviewer | `agents/reviewer.py`: own rate lookups and arithmetic, capacity, constraint, residency, evidence-support, branch-record and memo checks |
| Graph | `orchestration/multi_agent.py`: supervisor-hub LangGraph with `Send` fan-out, reducer fan-in, targeted revision loop, human gate; `run_assessment`, `resume_assessment`, `record_human_decision`, `revise_and_rerun` |
| Checkpoints | `infrastructure/run_store.py`: full `AssessmentRun` snapshot after every step (SQLite) |
| CLI | `multi-agent`, `multi-agent-resume`, `multi-agent-revise`, `multi-agent-decide` |

### Placeholders replaced

- Candidate ID strings -> real `ArchitectureCandidate` objects from the search, with configurations, costs
  and constraint results.
- `fanin_count` -> a reducer that collects the parallel financial records and merges them into state.
- Seeded-error reviewer -> eight independent checks over the actual outputs (section 3.4).
- Fake MCP function -> MCP server and client; the evidence comes from the hybrid retriever.
- Role descriptions -> `RoleContract`s whose tool sets are the ones the gateway enforces.

## 3. Design

### 3.1 Topology

```
START -> supervisor -> evidence_researcher -> supervisor -> architecture_specialist -> supervisor
      -> financial_analyst x N (LangGraph Send, parallel) -> financial_fanin -> supervisor (memo)
      -> independent_reviewer -> supervisor -> [targeted revision, at most 2]
      -> human_gate (awaiting_human) | END (escalated / incomplete)
```

After every step control returns to the supervisor, which reads the shared state and picks the next
step: whatever output is missing, or what the reviewer asked to redo. Because routing depends only on
the state, the same graph resumes an interrupted run from its checkpoint.

### 3.2 Least privilege (enforced by the gateway)

| Role | Tools |
|---|---|
| supervisor | `case_read`, `checkpoint_write` |
| evidence_researcher | `evidence_search` (MCP), `evidence_lookup`, `case_read` |
| architecture_specialist | `tot_search`, `model_proposals`, `branch_record_put` (MCP, write), `case_read` |
| financial_analyst | `capacity_check`, `tco_calculate`, `sizing`, `tco`, `case_read` |
| independent_reviewer | `rate_lookup`, `branch_records_list` (MCP), `review_read`, `case_read` |

Write tools run only if listed in `R3_WRITE_POLICY.approved_write_tools`. No role has shell, REPL,
network or provisioning tools.

### 3.3 Evidence handling

Evidence needs come from the plan: the workload's storage type (baseline performance, volume limits),
io2 limits (the search can move to io2), availability, RTO, latency when stated, GPU memory when GPUs
are required. Query text is a template filled from those fields; nothing is per-workload.

- **Applicable** only if all four hold: the retriever accepted the passage (right SKU, Tier 1, verified,
  not synthetic), the text addresses the need, the source is allowlisted, and it is no older than
  365 days at `as_of`.
- **Quarantined:** passages matching an instruction-injection pattern are quarantined, never cited.
- **Conflicts:** numeric baseline or maximum IOPS/throughput claims, from vendor-proposal sentences and
  from non-authoritative retrieved passages, are compared with values derived from accepted passages.
  - If an authoritative value exists, the conflict is resolved in its favour and reported in the memo.
  - If none exists, the conflict is unresolved and escalates.

### 3.4 Independent review

| Check | Independent from the analyst because |
|---|---|
| independent_line_recalculation | The reviewer looks rates up itself (`rate_lookup`) and recomputes primary compute, storage, gp3 IOPS/throughput above baseline, snapshot baseline and tiered egress with its own arithmetic |
| run_rate_and_term_arithmetic | It re-adds the run-rate and every term total from the line items. With storage growth, term totals are left to the line check |
| capacity | Provisioned against required for viable candidates; the analyst's recalculated capacity against the search's |
| constraint_consistency | Status re-derived from constraint results; allowed region; residency; budget result re-evaluated on the financial record |
| evidence_support | Every evidence ID a candidate cites must be one the Evidence Researcher accepted |
| branch_records | Reads the records back through MCP and compares them with the candidates |
| memo | Draft label, citations accepted, every candidate present, run-rate figures equal the financial records, every conflict listed, leading candidate viable |
| conflict_handling | Unresolved conflicts cannot be fixed by a rerun and escalate |

Decision:
- **approve_draft:** no findings; the draft goes to the human gate.
- **request_revision:** fixable findings only. The supervisor clears exactly the targeted output:
  - financial: the affected candidates only;
  - architecture: the search and everything after it;
  - evidence: everything after it;
  - memo: the memo only.
- **escalate:** any finding that needs a person.

After two revisions, remaining findings escalate.

### 3.5 Escalation, human gate, versions

The supervisor escalates instead of sending a draft for approval when any of these holds:
- the workload declares missing inputs;
- critical evidence for its own storage type is missing;
- a conflict is unresolved;
- no selected candidate is viable;
- the search stopped on a budget;
- the reviewer escalates, or the revision cap is reached.

Human decisions are checked against the case version and the acting reviewer:
- Only `awaiting_human` runs can be approved; escalated runs can only be rejected or sent for revision.
- Changed requirements create a new case version. The previous version is superseded, and its
  approvals don't carry over.
- An approved version cannot be changed.

## 4. Dependencies

`mcp>=1.20,<2` added to `pyproject.toml`; 1.30.0 installed. Its dependencies include `cryptography`,
`PyJWT`, `sse-starlette`, `pydantic-settings`, `python-dotenv`, `httpx-sse` and `pywin32`.

## 5. Test results

`pytest`: **224 passed, 1 skipped** (the skip is the opt-in live Ollama test). The 8 placeholder tests in
`tests/test_m5_acceptance.py` were removed with the placeholder code they tested.

`tests/test_r3_multi_agent.py` has 23 tests. They run the real graph with real retrieval, a real MCP
server and the verified price snapshot. Expectations come from the inputs: which evidence was removed,
which fault was injected. They don't come from recorded traces.

| Area | Tests |
|---|---|
| Graph, typed state, fan-out/fan-in | Five role contracts match the enforced permissions. A clean run reaches the human gate with all five agents, real candidates, one financial record per candidate and an approved review. The state round-trips through the checkpoint. Every tool call passed the gateway, and MCP tools were called by the right roles |
| Reviewer and revisions | A calculation error is caught and only that candidate's financials are rerun. A persistent error escalates after 2 revisions (3 reviews). Unaccepted evidence sends the search back |
| Evidence | A vendor claim conflicts with authoritative evidence (16,000 vs 3,000 IOPS) and appears in the memo. Missing baseline evidence escalates, and the performance cost stays unknown. Injected instructions are quarantined. The regional-dr declared missing input escalates. The unseen workload has no viable candidate and escalates |
| Guardrails | Denials before execution: unauthorized role, unregistered tool, cross-case, invalid arguments. Write needs the approved policy. Tool-call budget enforced. A run with a tiny budget stops `incomplete` |
| MCP | stdio server (separate process): hybrid retrieval, branch records, cross-case refusal. A full assessment over stdio. The in-memory server refuses other cases |
| Persistence and human gate | An interrupted run resumes without repeating evidence retrieval or the search. Approval requires the matching actor and case version. Escalated runs cannot be approved. Changed requirements run as v2 and supersede v1 |

## 6. Execution evidence

Command: `python scripts/r3_scenarios.py --output-dir docs/remediation/r3-runs`

Setup:
- MCP over stdio: a separate server process per run.
- Verified public price snapshot; evidence corpus `data/evidence/checkpoint31/aws-gp3-evidence.json`;
  `as_of` 2026-12-14.
- No model: all five agents are deterministic in these runs (section 8).

Each scenario writes `<name>.txt` (events, escalations, reviews) and `<name>.memo.md`; `summary.json`
covers all scenarios.

| Scenario | Result | Evidence of behaviour |
|---|---|---|
| 01 storage (synthetic, no declared missing input) | awaiting_human, then human_approved (01b) | cost-1.1.1 conditional at 1,486.29/month with commitment dependency; performance and balanced candidates infeasible on budget; reviewer approved; 49 tool calls |
| 02 vendor claim conflict | awaiting_human | Vendor claims 16,000 IOPS / 1,000 MiB/s baseline: conflicts against 3,000 / 125 [aws-gp3-iops-1, aws-gp3-throughput-1], plus the corpus's Tier-3 vendor passage; all listed in the memo |
| 03 gpu alternatives | awaiting_human | Three candidates compared: cost 3,246.27, performance 3,735.20 (both conditional), balanced 15,949.33 (infeasible) |
| 04 storage fixture | escalated | Declared missing input `approved_evidence_snapshot` |
| 05 regional-dr | escalated | Declared missing input `region conflict owner`; all candidates in eu-west-1 |
| 06 unseen log archive | escalated | No viable candidate ($400 budget) |
| 07a / 07b modified workload | v1 awaiting_human -> v2 escalated | 8,000 IOPS / 400 MiB/s re-assessed as v2. No selected configuration fits $1,500 any more (cost candidate 1,841.60/month on demand) |
| 08 calculation error (TEST-ONLY fault) | awaiting_human after 1 revision | Reviewer: run-rate 1,586.29 differs from line items 1,486.29. Only cost-1.1.1's financials rerun |
| 09 persistent error (TEST-ONLY fault) | escalated | Three reviews, all request_revision; revision cap (2) reached |
| 10a / 10b interrupt and resume (TEST-ONLY fault) | incomplete -> awaiting_human | Resumed from the checkpoint: evidence and search not repeated, 25 further tool calls |

Wall time per scenario: 14–23 s on the development PC, including about 10 s to start the stdio MCP
server and load the embedding model.

## 7. Outstanding limitations

- **No LLM inside the R3 agents by default.** The five agents are deterministic. The model participates
  only through the optional R2 proposal step (`multi-agent --model-proposals`), which hasn't been run
  live inside R3 yet. Model-driven planning and query formulation exist only in the R1 single agent.
  This is a decision for the architect (section 9).
- **Evidence corpus is small (7 passages).** Availability, RTO and latency are never evidenced, so the
  best status remains `conditional`, and these show up as missing parameters every run.
- **Conflict detection is narrow.** It covers numeric baseline and maximum IOPS/throughput claims only.
  Other vendor statements (price, SLA, features) are not compared.
- **Reviewer independence is partial.** It shares the evidence-derived gp3 baseline
  (`derive_volume_limits`) with the analyst, and doesn't recompute DR lines, change-driven lines or
  growth-adjusted term totals.
- **Weak human identity.** A human decision is a reviewer name plus the case version; there's no
  authentication (R4 UI).
- **Interrupted-run resume is partial.** Test-only faults aren't persisted, and runs that stopped on an
  exhausted budget need a larger budget to continue.
- **Single-agent comparison mode** is the R1 `r1-react` command. It hasn't been re-verified against R3
  outputs (that's R5).
- **Old documentation.** `docs/milestone-status.md` still describes the M5 placeholder demo.

## 8. Architectural decisions

1. **Supervisor-hub routing over a fixed chain.** Routing from state gives targeted revisions and
   checkpoint resume with one mechanism.
2. **Real MCP for evidence and branch records only.** Calculation tools stay in-process behind the same
   gateway; MCP exposes backing storage, not state (implementation plan).
3. **Own SQLite checkpoints of the typed state, rather than LangGraph's checkpointer.** That would need
   `langgraph-checkpoint-sqlite` and its serializer. The snapshots here are plain JSON of the Pydantic
   state.
4. **Escalation on declared missing inputs.** This applies the open R1 question in favour of escalation
   in the multi-agent path; R1's single agent still reports them as open issues.
5. **Authority-hierarchy conflicts are not an escalation on their own.** A vendor claim contradicted by
   a Tier-1 value is resolved in the Tier-1 value's favour and must appear in the memo; only conflicts
   without an authoritative value escalate.
6. **Tool-call budget of 250 per run.** A clean run uses about 50, two revision rounds about 100.

## 9. Acceptance criteria and decisions requested

| R3 requirement | Status | Evidence |
|---|---|---|
| Five-agent architecture retained, functional responsibilities | Met | `agents/*`; `ROLE_CONTRACTS` |
| Supervisor: parse, plan, delegate, monitor budgets, coordinate | Met | `supervisor.py`; budget tests |
| Evidence Researcher: Checkpoint 3.1 hybrid retrieval, applicability, missing parameters, conflicts | Met (numeric IOPS/throughput conflicts only) | MCP and evidence tests; scenario 02 |
| Architecture Specialist: real candidates, bounded ToT | Met | clean-run test |
| Financial Analyst: sizing and candidate-specific TCO | Met | `financial_analyst.py`; parallel fan-out |
| Independent Reviewer: genuine checks on configurations, calculations, evidence, constraints | Met (limits in section 7) | reviewer tests; scenarios 08/09 |
| Real candidate objects, real aggregation | Met | clean-run test |
| Bounded revision loops rerunning affected components | Met | drift and evidence-fault tests |
| Typed shared state | Met | state round-trip test |
| Actual MCP, not functions presented as MCP | Met | stdio MCP tests |
| Guardrails before every tool execution | Met | gateway tests; every recorded call |
| Persistent checkpoints, human review and resume | Met | resume and human-gate tests |

Decisions requested from the lead architect:
1. Should the R3 agents use the model beyond the optional proposal step, for example for Supervisor
   planning or Evidence Researcher query formulation, or stay deterministic, with the model
   evaluated through R1 and the proposal step?
2. Should a workload's declared missing inputs escalate (as R3 now does), and should R1 be aligned?
3. Should a vendor claim contradicted by authoritative evidence also escalate, or is reporting it in the
   memo enough (current behaviour)?
4. Approve R3 completion, then R4.
