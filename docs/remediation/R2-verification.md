# R2 - Functional Architecture Search and Financial Modeling: Validation and Verification

Status: **IMPLEMENTED AND VERIFIED OFFLINE (deterministic). READY FOR LEAD ARCHITECT REVIEW.**
R2 is not declared complete by this report; completion is the lead architect's decision (section 9).
A model-proposal step (section 8) is implemented, tested offline and run live on `qwen3.5:9b`
(Colab T4, section 8.2). In that run no model proposal improved on the deterministic search.
The four R2 architect decisions were answered with recommendations, which are implemented
(section 9.1): explicit budget basis, upfront-cash limit, commitment-dependency label, lower-bound
budget pruning, explicit GPU memory scope, and a classified evidence work list for conditional
candidates.

Branch: `feature/r2-architecture-tco` (from `feature/r1-react-remediation-fixes` at `cd04602`).
R1 approval: the user's instruction "proceed with next milestone" was taken as approval of R1. The
R1 architect decisions (section 6 of `R1-verification.md`) were not answered, so R1's defaults
stand: action masking kept, missing inputs reported as open issues, lexical claim check kept.

## 1. Validation of the pre-R2 implementation

| # | Finding | File | Severity |
|---|---|---|---|
| 1 | Children were synthetic: `monthly_tco = parent.monthly_tco + variant * 5`, fixed scores per variant | `orchestration/tot.py` | Critical |
| 2 | Feasibility came from the variant number: `feasible = variant != 3` | `orchestration/tot.py` | Critical |
| 3 | Candidates had no configuration: no provider, region, instance, storage, network, topology, capacity, evidence or rate references | `orchestration/tot.py`, `domain/schemas.py` (`Candidate`) | Critical |
| 4 | CLI demo started from a hardcoded root (`monthly_tco=675.36`, scores 80) | `cli.py` | High |
| 5 | TCO covered gp3 storage/IOPS/throughput only, one period, synthetic rates; no compute, egress, backup, DR, growth or commitments; no 36/60-month terms | `tools/tco.py` | High |
| 6 | No hard-constraint evaluation (capacity, budget, region, residency, availability, recovery) | - | High |
| 7 | Tests asserted the placeholder behaviour (e.g. pruning of a candidate built with `feasible=False`) | `tests/test_m4_acceptance.py` | Medium |

## 2. What was implemented

| Area | Files |
|---|---|
| Verified public price snapshot (AWS Price List bulk API, no credentials, allowlisted host, SHA-256 recorded) | `scripts/refresh_aws_pricing.py`, `data/pricing/aws-public-price-snapshot.json` |
| Domain models: candidate configuration, capacity, constraint results, cost lines, multi-term TCO | `domain/architecture.py` |
| Rate card (verified or labeled synthetic; missing rate = `None`, never invented) | `tools/pricing.py` |
| Evidence-derived EBS limits (authoritative passages only; no chunk-ID keys) | `tools/volume_limits.py` |
| Instance selection from the price-list catalogue, EBS layout, capacity lines | `tools/architecture_sizing.py` |
| Candidate TCO: 36/60-month (and workload term), unknown costs listed | `tools/architecture_tco.py` |
| Hard-constraint evaluation | `tools/constraints.py` |
| Bounded ToT search, scoring, beam, Pareto, budgets, single-path baseline | `orchestration/tot.py` (rewritten) |
| Disk wiring and JSON report | `orchestration/architecture_run.py` |
| CLI `tot` (any workload or workload file; pricing, corpus, change rate, growth, limits, `--output`) | `cli.py` |
| Lazy `sentence_transformers` import and `load_evidence_chunks` (deterministic tools no longer load the embedding stack) | `retrieval/checkpoint31.py` |

The legacy `tools/tco.py` / `tools/sizing.py` remain for the M2 offline path; the R2 search does not use them.

### Placeholders replaced

- Variant-number children and feasibility -> configurations enumerated from the price-list catalogue
  and moves over real options; status derived only from constraint results.
- Numeric candidate stubs -> `ArchitectureCandidate` with provider, region, compute (instance spec from
  the price list), storage layout, network assumptions, resilience topology, required vs provisioned
  capacity, evidence IDs, rate IDs, pricing assumptions, cost lines, constraint results.
- Hardcoded CLI root -> search from a workload fixture or file.

## 3. Design

### Candidate generation (depth 1-3, max 3 children, beam 2 per profile, max 30 nodes)

| Profile | Depth 1 (baseline) | Depth 2 moves | Depth 3 moves |
|---|---|---|---|
| cost | cheapest eligible instance across allowed regions, single-AZ | 3-yr no-upfront reservation; next instance family; alternate allowed region | 3-yr all-upfront; 1-yr no-upfront; second instance family |
| performance | cheapest instance with published *sustained* EBS bandwidth >= 1.25x required throughput; 25% IOPS/throughput headroom | io2 storage; 1.5x headroom; higher sustained-bandwidth instance | 1-yr / 3-yr no-upfront; other sustained-bandwidth family |
| balanced-resilience | multi-AZ of the cheapest eligible instance | multi-AZ + cross-region snapshot copies; cross-region warm standby (50% compute); 1.25x headroom; other family | 3-yr / 1-yr no-upfront; snapshot interval halved |

Eligible instances: price-list instance types whose vCPU, memory and (for GPU work) GPU count and
per-GPU memory meet the requirement; single host by default (horizontal scaling not assumed).
Allowed regions are pre-filtered by residency hard constraints; if none qualify, all are kept so
the failure is reported.

### Scoring (fixed before the search; same weights for ranking and beam)

TCO 30% (100 x min(1, reference / known term TCO); reference = lowest known TCO among
non-infeasible depth-1 nodes), performance 25% (headroom of volume IOPS, volume throughput and
instance EBS bandwidth; unknown = no credit), resilience 20% (ordinal 25/60/80/100), compliance
evidence 15% (hard constraints passed / evaluated; unknown is not passed), migration feasibility
10% (rubric: -20 each for storage-type change, striping, multiple instances, second region).
Ranking: status, weighted score, evidence coverage, lower known TCO, candidate ID.

### Pruning

Structural failures (capacity, volume limit, region, residency, recovery) are pruned. Nodes whose
only failures are budget or performance stay expandable, because the next moves (commitments,
storage type, headroom, instance) change exactly those; they are never reported as results.
Fully evidenced nodes scoring below 60 are pruned.

Budget lower bound (monthly budgets): a budget-failing node is pruned only when a lower bound on the
monthly run-rate of every configuration reachable from it exceeds the budget (trace reason
"budget unreachable: lower bound X"). Bound = cheapest non-compute run-rate of the node's
storage/recovery design over every allowed region and reachable volume type (TCO-tool calls, counted
in `budget_bound_tco_calls`) + cheapest compute (pattern copies x lowest instance count x amortized
rate over every allowed region, eligible instance and purchase option; zero if any is unpriced),
rounded down with a 5-cent margin. It relies on the moves only raising headroom, resilience pattern
and snapshot frequency. Checks: a property test on four synthetic workloads, and on verified prices
406 node/descendant pairs with the bound off (storage, gpu, unseen; with and without a 1% change
rate): the bound never exceeded a descendant's run-rate (minimum slack 0.05 USD), and on storage and
gpu the pruned search keeps every non-infeasible configuration and the same best per profile while
evaluating 17 instead of 28 (storage) and 16 instead of 25 (gpu) nodes. Term budgets are not bounded.

### Constraint evaluation

pass / fail / unknown. `pass` requires a calculation or authoritative evidence. Unknown by design
in R2: availability (no SLA evidence in the corpus), RTO (no restore-time evidence), latency (no
measurements), burst-only ("Up to") instance EBS bandwidth, io2 IOPS-per-GiB and size limits (not in
the corpus), free-text constraints that are not machine-checkable (e.g. "US continuity control").
RPO passes when the snapshot interval is at or below the requirement (a design property; snapshot
completion time is not evidenced and is noted).

GPU memory scope: `gpu_memory_scope` = `per_gpu` (each GPU holds `gpu_vram_gib`) or `aggregate`
(the model is split across `gpu_count` GPUs, each holding `gpu_vram_gib / gpu_count`). Aggregate is
applied only with `gpu_model_sharding_supported: true`; unstated or unconfirmed falls back to per GPU
and is reported as an open issue.

Every unknown hard constraint becomes an `evidence_requests` entry in the candidate summary,
classified as `public_documentation` (availability SLA, instance/volume specifications and limits),
`benchmark_or_measurement` (latency, RTO restore time), `human_decision` (free-text constraints such
as "US continuity control") or `cost_input` (unknown run-rate items behind a budget unknown). This is
the R3 work list: R3 should show a conditional candidate becoming feasible once the documentation
gaps are filled, with the rest escalated.

### TCO accounting boundaries

730 h/month; list prices; monthly run-rate = recurring lines + upfront fees amortized over their
commitment; term TCO = cash paid within the term (upfront fees whose commitment starts in the term,
recurring lines per month); obligations after the term (no-upfront reservations outlasting it) are
reported as `committed_beyond_term_usd`, not added; storage growth compounds yearly; snapshot
baseline = full data copy; incremental snapshots, cross-AZ and cross-region change transfer need a
daily change rate (unknown if not given); egress tiers without the free tier; operations and
migration always unknown in R2.

Budget basis (`budget_period` x `budget_cost_view`; unstated = monthly / amortized, reported as an
open issue):

| Basis | Compared amount |
|---|---|
| monthly, amortized | monthly run-rate, upfront fees spread over their commitment (AWS Cost Explorer "amortized" view) |
| monthly, cash | first-month cash: recurring lines + every upfront fee paid in month one |
| term, amortized | term total minus prepaid value beyond the term |
| term, cash | term total, upfront fees counted when paid |

`upfront_cash_limit_usd` is a separate hard check on the upfront commitment payment. A reserved
candidate that passes the budget is re-priced on demand; if that exceeds the budget, it carries
`commitment_dependency` ("fits the budget only with ... financial approval of the commitment is
required").

## 4. Pricing evidence

`data/pricing/aws-public-price-snapshot.json`, basis `verified_public`, label "VERIFIED PUBLIC AWS
PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits".

| Region | EC2 offer version | EC2 SHA-256 (prefix) | Rows kept (ec2/ebs/snapshot) | Data-transfer publication | DT rows |
|---|---|---|---|---|---|
| us-east-1 | 20261211174825 | a00702e761b209c7 | 858 / 12 / 1 | 2026-12-10T23:28:59Z | 93 |
| us-west-2 | 20261211174825 | f6f1e3cd0e208ae5 | 858 / 12 / 1 | 2026-12-10T23:28:59Z | 101 |
| eu-west-1 | 20261211174825 | b8ab2ee5cd2cfe01 | 682 / 12 / 1 | 2026-12-10T23:28:59Z | 115 |

Retrieved 2026-12-14. Instance families kept: m6i, m7i, r6i, r7i, c6i, c7i, g5, g6, g6e (eu-west-1
has no g6/g6e rows in this snapshot). Tests use a separate SYNTHETIC snapshot (`tests/r2_helpers.py`),
labeled and rejected by the rate card if the label is missing.

## 5. Test results

`pytest`: **209 passed, 1 skipped** (the skip is the opt-in live Ollama test).

| File | Tests | What is checked |
|---|---|---|
| `tests/test_r2_pricing_tco.py` | 13 | Hand-computed references: monthly lines, 36/60-month totals, reservations (all/no upfront, committed beyond term), yearly growth, multi-AZ, warm standby, io2 tiers, egress tiers, unknown costs listed, rate IDs trace to snapshot SKUs, verified snapshot provenance |
| `tests/test_r2_constraints.py` | 11 | Evidence-derived limits (vendor claim excluded; removed passage -> unknown), striping, throughput ratio, per-GPU VRAM, residency/region, unknowns never pass, RPO fail, budget pass/fail/unknown, status independent of tree position |
| `tests/test_r2_architect_decisions.py` | 11 | Four budget bases on one reserved candidate (amounts and pass/fail), 60-month prepaid-beyond-term exclusion, upfront-cash limit, commitment-dependency label (only when on-demand breaks the budget), budget lower bound never above any reachable run-rate (4 workloads), bound pruning reason and tool-call count, term budgets not bounded, GPU aggregate scope needs sharding confirmation (g5.12xlarge eligible only then), open issues, classified evidence work list |
| `tests/test_m4_acceptance.py` (rewritten) | 17 | Plan gates: limits validation, node/depth/branching caps, stratified beam, real configurations, weighted-score consistency with beam, fixed TCO reference, pruning rules, no infeasible results, pending evidence -> conditional, tie-break, branch isolation, node/cost/time budget expiry, Pareto correctness, no-feasible scenario, single-path baseline |

Expected values in the TCO tests are worked out by hand from the synthetic prices (comments show the
arithmetic); they are not produced by the implementation.

## 6. Execution evidence (verified public prices)

Command: `python -m diligence.cli tot --workload <id> [--daily-change-percent N] [--budget-period ...]
[--budget-cost-view ...] [--upfront-cash-limit N] [--gpu-memory-scope ...] [--gpu-sharding-supported ...] --output ...`;
outputs in `docs/remediation/r2-search-runs/` (`.txt` summary, `.json` full candidates, costs and trace).

| Run | Status | Best per profile (known run-rate USD/month; known TCO 36 / 60 months) | Finding |
|---|---|---|---|
| storage (no change rate) | completed, 17 nodes | cost: m6i.4xlarge 3-yr all-upfront, gp3 8192 GiB / 6000 IOPS / 250 MiB/s, single-AZ - conditional (1486.29; 53,506.56 / 91,833.60); upfront 7,968.00, first-month cash 9,232.96. performance and balanced: none (pruned by the budget bound) | Only a 3-yr all-upfront reservation fits the 1,500 budget, and only while incremental backup cost is unknown. Commitment dependency: on demand 1,825.60/month |
| storage, 1% daily change (labeled assumption) | no_feasible, 3 nodes | none | All three roots pruned by the budget bound (cost root bound 1514.91 > 1500; with the bound off, the full 28-node search's cheapest is 1514.97. The earlier version of this report said 1514.96, a transcription error: the recorded run data says 1514.97) |
| storage, monthly cash basis | no_feasible, 17 nodes | none | First-month cash of every explored node exceeds 1,500 (cheapest 1,519.26); the all-upfront reservation needs 9,232.96 in month one |
| gpu (scope unstated -> per GPU, open issue) | completed, 16 nodes | cost: g6e.12xlarge 3-yr all-upfront - conditional (3246.27; 116,865.64 / 229,336.40); performance: g6e.12xlarge 3-yr no-upfront, 1.5x IOPS/throughput - conditional (3735.20; 134,467.15 / 224,111.92). balanced: none (multi-AZ/DR double the GPU cost, > 5,000) | Only g6e (48 GB per GPU) satisfies 48 GiB per GPU; g5/g6 (24 GB) excluded. Both candidates are commitment-dependent (on demand 8,025.87 and 8,085.87/month) |
| gpu, aggregate scope + sharding confirmed | completed, 30 nodes | cost: g6.12xlarge 3-yr all-upfront - conditional (1708.24; 61,496.64 / 118,598.40); performance: g6.12xlarge 3-yr no-upfront - conditional (1968.09; 70,851.42 / 118,085.69); balanced: g6.12xlarge multi-AZ 3-yr no-upfront - conditional (3773.79; 135,856.44 / 226,427.38), commitment-dependent | Splitting the model across GPUs admits 24 GB-per-GPU g6 and roughly halves the cost run-rate (1708.24 vs 3246.27); the scope must be confirmed, not assumed |
| regional-dr | completed, 27 nodes | all three profiles in eu-west-1 (cost 1178.34; performance 1212.44; balanced multi-AZ 2185.97 per month) - conditional | EU residency limits data to eu-west-1, so no cross-region DR is possible; "US continuity control" is reported as not machine-checkable - the EU/US conflict surfaces for human review |
| unseen log archive | no_feasible, 3 nodes (roots pruned by the budget bound) | none | 3072 GiB gp3 + snapshot baseline + egress in eu-west-1 exceed the 400 budget before compute |

Single-path baseline (greedy, one profile): on `storage` it ends on an infeasible node
(c6i.8xlarge 3-yr no-upfront, 1722.05/month) while the tree search finds the conditional cost
candidate; on `gpu` and `regional-dr` the baseline reaches the same node as the best performance
candidate. This is one comparison on three fixtures, not a general claim.

## 7. Outstanding limitations

- No candidate is `feasible`: availability, RTO and latency have no evidence in the corpus, so every
  candidate is at best `conditional`. Adding authoritative SLA / recovery evidence is R3 Evidence
  Researcher work.
- io2 IOPS-per-GiB and size limits are not in the corpus (unknown); instance sustained EBS bandwidth
  is unknown for "Up to" types; instance IOPS limits are not checked.
- Operations and migration costs are always unknown; change-driven costs need a user-supplied change
  rate; the free egress tier is not applied (conservative); `network_traffic_gib_per_month` is treated
  as internet egress.
- GPU memory "GB" in the Price List is treated as GiB (stated in each GPU candidate's assumptions).
- The budget bound assumes the search moves never lower non-compute cost through headroom, resilience
  pattern or snapshot frequency; this holds for the current moves and is checked by tests, but a new
  move that violates it would need the bound revisited.
- Fixtures do not state a budget basis, so every budgeted run reports that open issue; the GPU
  fixture does not state a memory scope.
- AWS only; three regions and nine instance families in the snapshot; single-host workloads only.
- The search is deterministic enumeration, not model inference (allowed by the R2 requirement). The
  TCO score saturates at 100 for nodes cheaper than the depth-1 reference, so cheaper refinements
  win on the TCO tie-break rather than on score.
- Design RPO is the snapshot interval; replication lag and snapshot completion time are not evidenced.

## 8. Model-proposal step (implemented; live-verified on `qwen3.5:9b`)

As agreed with the user, a model step runs after the search (`orchestration/model_proposals.py`,
CLI `r2-proposals`, runner `scripts/r2_model_matrix.py`, notebook
`notebooks/r2_colab_model_proposals.ipynb`):

1. The deterministic search runs first (section 3).
2. The model receives the workload, the eligible catalogue per allowed region (price-list instance
   types with published specs and on-demand monthly list price), the option sets, the search's best
   candidate per profile with failed and unknown constraints, and the list of already-evaluated
   configurations. It returns up to three proposals as schema-constrained JSON (`target_profile`,
   `region`, `instance_type`, `purchase_option`, `volume_type`, `performance_headroom`, `pattern`,
   `dr_region`, `rationale`). The schema has no price, cost or score fields.
3. Each proposal is validated (allowed and priced region, eligible catalogue instance, enums, headroom
   1.0-2.0, `dr_region` rules, not already evaluated). Valid proposals are sized, priced and checked by
   the same tools and scored with the search's fixed TCO reference; the rationale is kept as
   unverified model text.
4. Rejections and tool results are fed back for the next round (default 2 rounds, 6 evaluations).
5. The report compares each evaluated proposal with the search's best for its profile (same ranking
   key) and with the combined Pareto front, and records every prompt, raw response, latency and token
   count.

Offline tests (`tests/test_r2_model_proposals.py`, 8 tests) use a scripted stand-in model, labeled as
such; they check validation, tool evaluation, feedback, duplicate rejection, cross-region pricing,
blocked/garbled responses and the evaluation budget. Live results are in section 8.2.

### 8.1 Local live smoke test (`qwen3:4b`, CPU, storage workload, one round)

Evidence: `docs/remediation/r2-model-local-qwen3-4b-smoke/`. This checks the wiring with a real model;
it is not the `qwen3.5:9b` verification.

| Run | Result |
|---|---|
| 1 | Real inference (3,776 prompt tokens, 885 s on CPU). The model spent the whole 1,024-token output limit on the `assessment` text; the JSON was cut off, recorded as `parse_error`, no proposals evaluated. Fix: `proposals` first in the schema, `maxLength` on `assessment` (400) and `rationale` (300), prompt asks for proposals first, `--num-predict` (default 2,048) for this command. |
| 2 | 3 proposals (all `cost` profile). 1 rejected as a duplicate of search node `cost-1.1`. 2 accepted and evaluated by the tools: m7i.4xlarge 3-yr all-upfront (1505.38 USD/month known) and r6i.4xlarge 3-yr no-upfront (1602.74) - both **infeasible on budget**, although both rationales claimed they stayed within budget. Neither improved on the search's best. The recorded latency (15,936,751 ms) includes about 4 h 16 min during which the PC was asleep (Windows power events 01:43 sleep, 05:59 wake); the adapter measures wall-clock time. |

### 8.2 Live run on `qwen3.5:9b` (Colab T4)

Evidence: `docs/remediation/r2-model-qwen3.5-9b/` (one report per workload with every prompt, raw
response, proposal, rejection and tool result; `summary.json`; `run-metadata.json`).
Model `qwen3.5:9b` (Q4_K_M, digest `56671c2a...c90`), Ollama 0.40.22, Tesla T4, commit `288b02e`,
2 rounds per workload, no change-rate assumption, verified public price snapshot (versions as in
section 4). Wall time: 7 min 12 s for all four workloads (the first call, 272 s, includes model load;
later calls 18-26 s).

| Workload | Proposals | Rejected (reason) | Evaluated by the tools | Improved the search? |
|---|---|---|---|---|
| storage | 6 | 4 (2 duplicates of search nodes; 2 cross-region backup with no other allowed region) | 2: c6i.8xlarge 3-yr all-upfront, headroom 1.5 / 1.2 - **infeasible** (1665.38 and 1653.38 USD/month > 1500) | No |
| gpu | 6 | 1 (duplicate of `cost-1.2.1`) | 5: four **infeasible** on budget (g6e.24xlarge/48xlarge, cross-region DR: 5117-10355 USD/month > 5000); one **conditional** (g6e.12xlarge, io2, us-west-2: 4967.36) scoring 54.75 vs the search's 82.27 | No |
| regional-dr | 6 | 0 | 6, all **infeasible on EU data residency**: round 1 put the primary in us-east-1; round 2 put the primary in eu-west-1 with a warm standby in us-east-1, which still stores data outside the EU | No |
| unseen | 6 | 5 (3 duplicates, one of them the model's own round-1 proposal; 2 cross-region backup with no other allowed region, one naming `eu-south-1`, which is not allowed) | 1: m7i.2xlarge on-demand, headroom 1.5 - **infeasible** (802.22 > 400) | No |

Totals: 24 proposals, 10 rejected (6 duplicates, 4 invalid DR region), 14 evaluated (13 infeasible,
1 conditional), 0 improvements on the search's best per profile, 0 on the combined Pareto front.

Observations:
- The validation and tool loop worked as designed: every number in the results comes from the
  tools, and every invalid or duplicate proposal was caught with a reason.
- The model's rationales repeatedly claimed outcomes the tools refuted: "satisfies data residency" /
  "compliant DR" (regional-dr, all infeasible on residency), "within the budget" (storage, gpu, unseen,
  all over budget). This supports keeping the model out of pricing and constraint decisions.
- The model used feedback only partly: on regional-dr it moved the primary to the EU after the
  residency failures but kept a US standby; on storage and unseen it repeated the invalid
  cross-region-backup proposal, and on unseen it repeated its own already-evaluated proposal.
- One gpu rationale ended with a non-English word ("预算", budget). Rationales are stored as
  unverified text and do not affect results.
- Conclusion for this run: model inference produced no better candidate than the deterministic
  enumeration on these four workloads. The deterministic search remains the source of R2 results;
  the model step is an optional, audited exploration aid.

## 9. Acceptance criteria and decisions requested

| R2 requirement | Status | Evidence |
|---|---|---|
| Candidates contain provider, region, compute, storage, networking, availability/recovery topology, required vs provisioned capacity, evidence refs, pricing assumptions, costs, constraint results | Met | `domain/architecture.py`; `test_candidates_are_real_configurations_with_costs_and_constraints` |
| No arbitrary increments; feasibility not from variant numbers | Met | `test_status_comes_from_constraints_only`, `test_branch_isolation...` |
| Alternatives from meaningful configuration enumeration; properties from deterministic tools | Met | section 3; `orchestration/tot.py` `MOVES` |
| Hard constraints: capacity, performance, budget, region, availability, compliance | Met (availability, RTO, latency evaluate to unknown for lack of evidence) | `tools/constraints.py`; `test_r2_constraints.py` |
| Documented normalization; weighted scoring consistent in ranking and beam | Met | section 3; `test_weighted_score_is_applied_consistently` |
| Objective-profile diversity | Met | `test_every_profile_is_represented_and_beam_is_stratified` |
| Pareto dominance in final comparison | Met | `test_pareto_dominance_on_raw_objectives` |
| Cumulative node, time and cost budgets | Met | budget-expiry tests |
| 36/60-month TCO with compute, storage, provisioned performance, egress, growth, commitments, recovery | Met | `test_r2_pricing_tco.py` |
| Unknown costs explicit, never zero | Met | `test_unknown_costs_are_listed_not_zeroed` |
| Synthetic pricing labeled; verified public snapshot used when available | Met | section 4 |

### 9.1 Architect decisions: recommendations implemented

| Question | Recommendation (implemented) | Where |
|---|---|---|
| Budget vs monthly run-rate or term total | Keep monthly amortized as the default hard check; make the basis explicit (`budget_period`, `budget_cost_view`), flag it when unstated, add `upfront_cash_limit_usd` | `domain/schemas.py`, `tools/constraints.py` `budget_measure` / `evaluate_budget` |
| Over-budget designs explorable? | Yes, but prune when a valid lower bound proves the budget unreachable; label budget fits that depend on a reservation (`commitment_dependency`) | `orchestration/tot.py` `budget_lower_bound`, `_commitment_dependency` |
| GPU memory per GPU or across GPUs | Explicit `gpu_memory_scope`; per GPU by default; aggregate only with confirmed model sharding; unstated -> open issue | `tools/architecture_sizing.py` `effective_gpu_memory`, `tools/constraints.py` `requirement_open_issues` |
| `conditional` acceptable as best R2 status | Yes, with each unknown turned into a classified evidence request; R3 acceptance should show conditional -> feasible once documentation gaps are filled | `tools/constraints.py` `evidence_requests` |

The section 8.2 Colab run predates these changes (commit `288b02e`); it was not re-run. Proposal
evaluation uses the same tools, so its proposals would now also carry the new budget naming and
labels.

Decision requested from the lead architect: approve R2 completion, then R3.
