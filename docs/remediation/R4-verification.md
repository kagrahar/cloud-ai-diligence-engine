# R4 - Functional Application Experience: Validation and Verification

Status: **IMPLEMENTED AND VERIFIED OFFLINE (deterministic agents, real MCP and retrieval, verified price
snapshot). READY FOR LEAD ARCHITECT REVIEW.** R4 is not declared complete by this report; the live
Ollama run of the whole application is part of the final verification (section 8).

Branch: `feature/r4-streamlit-app`, created from `main` at `dce81d5`, which contains R3 via PR #15.

## 1. Validation of the pre-R4 implementation

| Component | What it did before R4 | Verdict |
|---|---|---|
| `ui/app.py` | Showed fixed metrics (6000 IOPS, 250 MiB/s, 8192 GiB) and evidence ID `ev-gp3-synthetic` | Hardcoded |
| | Showed a fixed comparison table (675.36 / 690.36 / 695.36 USD) | Hardcoded |
| | Had a workload selector whose value was never used | Not wired |
| | "Request human review" set a session flag only | Not recorded |
| `reporting/memo.py` + UI/CLI export | Exported a `DiligenceMemo` typed into the UI and CLI by hand, unrelated to any run | Disconnected from execution |
| `reporting/release_gate.py` | Parsed `[id]` suffixes from that hand-written memo | Not applied to real runs |

## 2. What was implemented

| Area | Implementation |
|---|---|
| Service layer | `ui/assessment_service.py` (no Streamlit import):<br>- validated inputs: fixtures, synthetic workload files, field edits revalidated by the domain schema, structured JSON, vendor proposal sentences;<br>- background execution of the R3 graph;<br>- rerun as a new version; human review request and decision;<br>- display rows built from the stored `AssessmentRun` |
| Application | `ui/app.py`: one page following the 12-step workflow (section 3); settings for the SQLite store, MCP transport (stdio or in-memory), evidence date and optional Ollama model proposals |
| Live execution view | The graph runs on a background thread; the page polls the SQLite checkpoints and shows each agent event as it is written |
| Human review | `multi_agent.request_human_review` records a typed `HumanReviewRequest` in the run.<br>`record_human_decision` refuses approval by the requester (separation of duties); escalated cases cannot be approved (R3 rule) |
| Memo export | `reporting/assessment_report.py`: the Supervisor's memo from the run. Its status line becomes the run's status (DRAFT / ESCALATED / INCOMPLETE / HUMAN-REVIEWED / SUPERSEDED). The review section is rebuilt from the stored review rounds, review request, human decision and release gate, followed by provenance. Exported as Markdown and DOCX (tables kept) |
| Release gate | `release_gate.check_memo_release(run)` re-checks the stored run itself, not only its status:<br>- memo present, run finished, not escalated;<br>- citations accepted and not quarantined; conflicts resolved;<br>- memo figures equal the financial records; leading candidate viable;<br>- independent review passed on this memo revision;<br>- human approval for this case version, by someone other than the requester.<br>Result: `released`, `draft` or `blocked` |
| CLI | `export-memo --case-id --db` exports a stored run instead of the hardcoded memo |
| Store | `RunStore.case_ids()` and `RunStore.versions()` for the case list and version history |

Placeholders replaced:
- every hardcoded value on the dashboard;
- the hand-written memo in the UI and CLI;
- the session-flag review request.

The generic `DiligenceMemo` renderer and the M7 helpers remain for their existing tests; no production
path uses them.

## 3. Workflow coverage (the 12 R4 user steps)

| # | Step | How |
|---|---|---|
| 1 | Select a synthetic workload or enter custom requirements | Fixtures and `data/workloads/*.json`. "Edit fields" mode revalidates with `WorkloadRequirements`; "Structured JSON" mode accepts any valid workload |
| 2 | Vendor proposal or structured input | Proposal text area or .txt/.md upload; every sentence becomes a `VendorClaim` checked by the Evidence Researcher |
| 3 | Budget, region, availability, performance constraints | Regions, residency, storage type/size, IOPS, throughput, latency, availability, RTO/RPO, budget, budget period and cost view, term, hard constraints |
| 4 | Start an assessment | Runs the R3 five-agent graph |
| 5 | Observe agent execution | Live events from checkpoints while running; afterwards the full event log, the plan and every guardrail-checked tool call (allowed or denied) |
| 6 | Evidence and citations | Every retrieved passage with accepted/rejected/quarantined state, reason, tier, source URL, date and excerpt; memo citations |
| 7 | Compare three candidates | One per objective profile: configuration, status, leading/Pareto flags, run-rate, 36/60-month TCO, unknown cost count, score, failed/unverified constraints, commitment dependency |
| 8 | Candidate calculations and TCO | Per candidate: cost lines with formula and rate IDs, term totals (cash and amortized), capacity, constraint checks, reviewer findings |
| 9 | Conflicts and open issues | Conflict table (claimed vs authoritative value, evidence ID, resolution); escalations, declared missing inputs, requirement issues, missing evidence, review findings |
| 10 | Adjust and rerun | "Start from: current case" prefills the current version. Rerun creates vN+1, supersedes the old version, shows the version table and requirement diff |
| 11 | Request human review | Named request recorded in the run, then a reviewer decision. The requester cannot approve; escalations offer reject or revision only |
| 12 | Export the memo | Markdown and DOCX downloads rendered from the stored run, with status and release-gate result |

The status banner distinguishes RUNNING, DRAFT, INCOMPLETE (with resume), ESCALATED, SUPERSEDED and
HUMAN-REVIEWED (approved, rejected, revision requested).

## 4. Test results

`pytest`: **233 passed, 1 skipped**. The skip is the opt-in live Ollama test. R3 left 224 passing; R4
adds 9.

`tests/test_r4_application.py` drives the real app with `streamlit.testing.v1.AppTest`, through the
real graph, retrieval, MCP (in-memory transport) and price snapshot. Assertions compare the page with
the stored run, and the stored run with independent arithmetic. They do not compare against recorded
traces or labels.

| Test | Proves |
|---|---|
| End-to-end workflow | Nothing is shown before a run. The run uses the budget and vendor proposal entered, and all five agents acted. On-page metrics, evidence (all passages, the accepted set, citations ⊆ accepted), three candidates and every run-rate equal the stored run. Each run-rate also equals an independent sum of its own line items (documented definition: recurring plus amortized upfront). Cost lines match the record. The 16,000 IOPS vendor claim appears as a conflict against [aws-gp3-iops-1]. Review request recorded; self-approval refused; a second reviewer approves; release gate `released`; exported memo HUMAN-REVIEWED; rerun of the approved version refused |
| Modified requirements | Rerun from the current case produces v2 with 8000/400, and v1 is superseded. v2's capacity lines require 8000 IOPS, so it was re-assessed. Escalated if and only if no viable candidate. The diff shows 6000 → 8000 |
| Structured JSON | A custom JSON workload is stored exactly as entered and assessed |
| Invalid input | Negative IOPS is refused before anything starts; no case is created |
| Release gate | A clean draft is `draft`. A memo figure changed after review, or a citation of unaccepted evidence, is `blocked` |
| Export labels | DRAFT, ESCALATED (with escalations, gate BLOCKED) and INCOMPLETE (no memo) are labelled correctly; run-rates present |
| DOCX | Tables contain the candidate IDs; status paragraph present |
| Review rules | Blank requester refused; case-insensitive self-approval refused; rejection blocks release; review cannot be requested on a rejected case |
| CLI export | `export-memo` writes the stored run's memo |

The production Streamlit server was also started (`streamlit run`, headless): the health endpoint
returned `ok`, and `/` returned HTTP 200.

## 5. Execution evidence

Command: `python scripts/r4_ui_walkthrough.py --output-dir docs/remediation/r4-runs`

Setup:
- The real app, driven headlessly through every step.
- MCP over **stdio** (separate server process).
- Verified price snapshot; evidence date 2026-12-14.

Each `NN-*.md` file records what the page displayed at that step: banners, metrics and tables. Each
`*.memo.md` / `*.memo.docx` file is the exported memo; `summary.json` has timings and final states.

| Step file | What it shows |
|---|---|
| `00-empty` | No results before an assessment |
| `01-storage-assessment` | Storage workload, budget 1,600 USD/month (monthly, amortized) and a vendor proposal claiming 16,000 IOPS and 1,000 MiB/s baseline. **DRAFT**, 52 tool calls, 0 denied, 21.8 s. 4 conflicts, all resolved for AWS documentation: 16,000→3,000 IOPS [aws-gp3-iops-1] and 1,000→125 MiB/s [aws-gp3-throughput-1] from the proposal, plus the corpus's Tier-3 vendor passage. Candidates: cost-1.1.1 conditional 1,486.29/month (36-mo 53,506.56; 60-mo 91,833.60); performance-1.2.2 infeasible 1,722.05; balanced-resilience-1 infeasible 3,061.60 |
| `02-leading-candidate-calculations` | cost-1.1.1 cost lines with formulas and rate IDs, term totals, capacity and constraint checks |
| `04-self-approval-refused` | "the person who requested the review cannot approve it (separation of duties)" |
| `05-human-decision` | A second reviewer approves; **HUMAN-REVIEWED: APPROVED**; release gate RELEASED |
| `06-storage-human-reviewed.memo.*` | Exported approved memo |
| `07a` → `07b` | Same storage workload at the file's 1,500 USD budget, no proposal.<br>**v1 DRAFT:** cost-1.1.1 1,486.29.<br>Only IOPS (6000 → 8000) and MiB/s (250 → 400) changed, then rerun.<br>**v2 ESCALATED:** "no explored configuration satisfies the hard constraints"; cheapest on-demand candidate 1,841.60 over budget; v1 SUPERSEDED; diff shown |
| `09-gpu-alternatives` | Three GPU architectures with candidate-specific TCO:<br>- cost 3,246.27/month (conditional)<br>- performance 3,735.20 (conditional)<br>- balanced-resilience 15,949.33 (infeasible) |
| `11-declared-missing-input` | Storage fixture: **ESCALATED** on "missing input declared by the workload: approved_evidence_snapshot" |

One error in the first walkthrough version, fixed before recording: the form keeps entered values per
workload, so a second storage case silently reused the first case's $1,600 budget and vendor proposal.
The script now sets every input explicitly. The app behaviour, form values persisting within a
session, is unchanged; the banner and requirements table always show the values actually used.

## 6. Outstanding limitations

- **No model in the recorded runs.** The agents are deterministic. The app can enable the Ollama
  proposal step, but no UI run with live inference has been recorded yet (section 8).
- **Weak reviewer identity.** It is a typed name with no authentication. Separation of duties compares
  names only.
- **Execution view polls.** It reads checkpoints every 0.5 s, and the page is blocked while a run
  executes. Leaving the page during a run lets the run finish in the background, but the page doesn't
  re-attach to it; reopen the case instead.
- **Limited form fields.** Edit mode covers the common constraints only. Other fields (GPU, CPU/RAM,
  network, missing inputs) need the JSON mode.
- **Unchanged R3 coverage.** Small corpus, numeric-only conflicts, conditional best status, reviewer
  limits.
- **Coarse DOCX export.** It keeps headings, bullets, bold and tables, but not Markdown links or
  nested formatting.

## 7. Architectural decisions

1. **Streamlit-free service layer under `ui/`.** It is the composition root that wires orchestration,
   storage and reporting. The page only lays out what it returns, which is what makes the AppTest
   checks meaningful.
2. **Background thread plus checkpoint polling for live execution.** The page reads the same SQLite
   checkpoints the human gate and resume use; there is no second progress channel.
3. **Export renders the stored run.** Only the status line and the review section are replaced by
   stored facts; figures and citations stay those the reviewer checked. The release gate re-verifies
   them.
4. **Separation of duties enforced in the orchestration layer**, not the UI, so the CLI and UI share
   it.

## 8. Acceptance criteria and decisions requested

| R4 requirement | Status | Evidence |
|---|---|---|
| Replace hardcoded requirements, comparisons and financial outputs with assessment state | Met | End-to-end test; `00-empty` |
| One coherent end-to-end workflow, steps 1-12 | Met | Section 3; walkthrough |
| Existing Streamlit framework | Met | `ui/app.py`; the Checkpoint 3.1 page is kept |
| No static financial values shown as results | Met | Page values equal stored records (test) |
| Memo not disconnected from agent execution | Met | `assessment_report.py`; release-gate tamper test |
| Draft, incomplete, escalated and human-reviewed clearly distinguished | Met | Status banner; export labels test |
| Live Ollama run of the full application | Not yet | Final verification (Colab, as for R1 and R2) |

Decisions requested from the lead architect:
1. Is a typed reviewer name with requester ≠ approver acceptable for the prototype, or should R4 add
   a minimal reviewer allowlist?
2. Should the final live verification run the UI walkthrough on Colab, with `qwen3.5:9b` for the
   model-proposal step, before or after R5?
3. Approve R4 and authorize R5.
