# Due diligence memo - synthetic-storage-migration

**STATUS: ESCALATED** - The assessment needs a human to resolve the issues below. It is not a recommendation.

> This report is decision support only. It is not a vendor, budget, design or provisioning decision.

Pricing: VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits.

## Requirements

Provenance: user-provided workload requirements (not evidence).

- Regions allowed: us-east-1; residency: US
- Compute: 16 vCPU, 64 GiB RAM
- Storage: 8192 GiB gp3, 6000 IOPS, 250 MiB/s
- Availability 99.9%, RTO 4 h, RPO 1 h; budget 2000.00 USD; term 36 months
- Hard constraints: US data residency, RTO <= 4 hours, RPO <= 1 hour

## Evidence

- [aws-gp3-limits-1] A gp3 volume can range in size from 1 GiB to 64 TiB. (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-io2-contrast-1] io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. (https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html, Tier 1, retrieved 2026-12-12)

## Source conflicts

- conflict-1: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS [quoted:vendor-gp3-untrue-1]; no authoritative value available; resolution: unresolved_no_authoritative_value
- conflict-2: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s [quoted:vendor-gp3-untrue-1]; no authoritative value available; resolution: unresolved_no_authoritative_value

## Architecture candidates

Provenance: costs are calculated by the TCO tool from price-snapshot rows (calculation provenance, not documentary citations); each cost line and its rate ids are in the calculation record named in the last column.

| Candidate | Profile | Status | Configuration | Known run-rate USD/month | Known TCO by term (USD) | Unknown cost items | Calculation record |
|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | us-east-1 1 x m6i.4xlarge (reserved_3yr_all_upfront); 1 x gp3 8192 GiB; single_az | 1466.29 | 36 mo: 52786.56, 60 mo: 90633.60 | 5 | tco:cost-1.1.1 |
| performance-1.2.2 | performance | conditional | us-east-1 1 x c6i.8xlarge (reserved_3yr_no_upfront); 1 x gp3 8192 GiB; single_az | 1682.05 | 36 mo: 60553.71, 60 mo: 100922.85 | 5 | tco:performance-1.2.2 |
| balanced-resilience-1 | balanced-resilience | infeasible | us-east-1 1 x m6i.4xlarge (on_demand); 1 x gp3 8192 GiB; multi_az | 3021.60 | 36 mo: 108777.60, 60 mo: 181296.00 | 8 | tco:balanced-resilience-1 |

Leading candidate for human review: cost-1.1.1.
Pareto front: cost-1.1.1, performance-1.2.2.

- performance-1.2.2: fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 2237.76 USD (monthly run-rate, upfront fees amortized over their commitment), above the 2000.00 USD budget: financial approval of the commitment is required
- balanced-resilience-1 fails: monthly budget (amortized) <= 2000.00 USD

## Open issues and evidence still needed

- evidence missing: baseline_performance:gp3 (for storage performance sizing and cost; public_documentation)
- evidence missing: availability (for availability constraint; public_documentation)
- evidence missing: recovery_time (for RTO constraint; benchmark_or_measurement)
- evidence missing: latency (for latency constraint; benchmark_or_measurement)
- evidence missing: gp3.baseline_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.baseline_throughput_mib_s (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.max_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.max_throughput_mib_s (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.iops_per_gib (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.throughput_mib_s_per_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: gp3.max_throughput_at_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_throughput_mib_s (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.iops_per_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.throughput_mib_s_per_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.min_size_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.max_size_gib (for io2 volume layout and cost; public_documentation)
- cost-1.1.1 unverified: instance_ebs_throughput >= 250 MiB/s -> public_documentation
- cost-1.1.1 unverified: gp3 IOPS per volume <= maximum -> public_documentation
- cost-1.1.1 unverified: gp3 IOPS <= IOPS-per-GiB ratio x size -> public_documentation
- cost-1.1.1 unverified: gp3 throughput per volume <= maximum -> public_documentation
- cost-1.1.1 unverified: gp3 throughput <= MiB/s-per-IOPS ratio x IOPS -> public_documentation
- cost-1.1.1 unverified: RTO <= 4 hours -> benchmark_or_measurement
- cost-1.1.1 unverified: availability >= 99.9% -> public_documentation
- cost-1.1.1 unverified: latency <= 20 ms -> benchmark_or_measurement
- cost-1.1.1 unverified: monthly budget (amortized) <= 2000.00 USD -> cost_input

## Escalations

- conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it
- conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it
- critical evidence missing: baseline_performance:gp3
- unresolved source conflict conflict-1: gp3.baseline_iops claimed by evidence:vendor-gp3-untrue-1
- unresolved source conflict conflict-2: gp3.baseline_throughput_mib_s claimed by evidence:vendor-gp3-untrue-1

## Review and approval

- Independent review round 0: escalate; 2 finding(s); checks: evidence_support, conflict_handling, capacity, constraint_consistency, independent_line_recalculation, run_rate_and_term_arithmetic, branch_records, memo
  - conflict_handling -> human (blocking): evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it
  - conflict_handling -> human (blocking): evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it
- Human decision: none recorded.
- Release gate: BLOCKED
  - conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it; conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it; critical evidence missing: baseline_performance:gp3; unresolved source conflict conflict-1: gp3.baseline_iops claimed by evidence:vendor-gp3-untrue-1; unresolved source conflict conflict-2: gp3.baseline_throughput_mib_s claimed by evidence:vendor-gp3-untrue-1
  - unresolved conflicts: conflict-1, conflict-2
  - last review: escalate
  - no human decision recorded

## Provenance

- Case demo-s4b-missing-evidence, version v1; run status escalated; revisions 0
- Agents that acted: architecture_specialist, evidence_researcher, financial_analyst, independent_reviewer, supervisor
- Tool calls through the guardrail gateway: 46 allowed, 0 denied
- Evidence retrieved over MCP (stdio); accepted: aws-gp3-limits-1, aws-io2-contrast-1
- Memo revision 0, assembled by the supervisor from the run state
- Exported 2026-12-20 03:13 UTC from the stored checkpoint

This report is decision support only. It is not a vendor, budget, design or provisioning decision.
