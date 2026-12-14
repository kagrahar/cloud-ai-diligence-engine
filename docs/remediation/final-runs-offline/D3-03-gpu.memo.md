# Due diligence memo - gpu-inference

**STATUS: DRAFT** - Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

> This report is decision support only. It is not a vendor, budget, design or provisioning decision.

Pricing: VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits.

## Requirements

- Regions allowed: us-east-1, us-west-2; residency: US
- Compute: 32 vCPU, 128 GiB RAM, 2 GPU x 48 GiB
- Storage: 2048 GiB (type not stated), 20000 IOPS, 500 MiB/s
- Availability 99.9%, RTO 2 h, RPO 1 h; budget 9000 USD; term 36 months
- Hard constraints: GPU VRAM >= 48 GiB, latency <= 100 ms

## Evidence

- [aws-gp3-iops-1] gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-gp3-limits-1] A gp3 volume can range in size from 1 GiB to 64 TiB. (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-gp3-throughput-1] gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-io2-contrast-1] io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. (https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html, Tier 1, retrieved 2026-12-12)

## Source conflicts

- conflict-1: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; authoritative value 3000 IOPS [aws-gp3-iops-1]; resolution: authoritative_source_preferred
- conflict-2: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; authoritative value 125 MiB/s [aws-gp3-throughput-1]; resolution: authoritative_source_preferred

## Vendor proposal design review

Stated design: instance_type g5.12xlarge; instance_count 1; regions us-east-1; volume_type gp3; size_gib 2048; provisioned_iops 20000; provisioned_throughput_mib_s 500
Not stated: stated_monthly_cost_usd

- Cost lower bound: 1820.70 USD/month (compute 1 x g5.12xlarge cheapest purchase option 1556.86; gp3 storage 163.84; gp3 IOPS above baseline 85.00; gp3 throughput above baseline 15.00; excludes backups, snapshots, licensing, operations, migration)
- FAIL [gpu_memory]: g5.12xlarge has 24 GiB per GPU < 48 GiB required per GPU (per_gpu)

## Architecture candidates

| Candidate | Profile | Status | Configuration | Known run-rate USD/month | Known TCO by term (USD) | Unknown cost items |
|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | us-east-1 1 x g6e.12xlarge (reserved_3yr_all_upfront); 1 x gp3 2048 GiB; single_az | 3246.27 | 36 mo: 116865.64, 60 mo: 229336.40 | 4 |
| performance-1.2.2 | performance | conditional | us-east-1 1 x g6e.12xlarge (reserved_3yr_no_upfront); 1 x gp3 2048 GiB; single_az | 3735.20 | 36 mo: 134467.15, 60 mo: 224111.92 | 4 |
| balanced-resilience-1.3.1 | balanced-resilience | conditional | us-east-1 1 x g6e.12xlarge (reserved_3yr_no_upfront); 1 x gp3 2048 GiB; multi_az | 7308.00 | 36 mo: 263087.90, 60 mo: 438479.83 | 5 |

Leading candidate for human review: cost-1.1.1.
Pareto front: cost-1.1.1, cost-1.2.1, performance-1.2.2, balanced-resilience-1.3.1.

- balanced-resilience-1.3.1: fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 16009.33 USD (monthly run-rate, upfront fees amortized over their commitment), above the 9000 USD budget: financial approval of the commitment is required

## Open issues and evidence still needed

- gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); confirm whether the model is split across GPUs
- gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); confirm whether the model is split across GPUs
- evidence missing: availability (for availability constraint; public_documentation)
- evidence missing: recovery_time (for RTO constraint; benchmark_or_measurement)
- evidence missing: latency (for latency constraint; benchmark_or_measurement)
- evidence missing: gpu_memory (for GPU memory constraint; public_documentation)
- evidence missing: gp3.max_throughput_at_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_throughput_mib_s (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.iops_per_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.throughput_mib_s_per_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.min_size_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.max_size_gib (for io2 volume layout and cost; public_documentation)
- cost-1.1.1 unverified: latency <= 100 ms -> benchmark_or_measurement
- cost-1.1.1 unverified: RTO <= 2 hours -> benchmark_or_measurement
- cost-1.1.1 unverified: availability >= 99.9% -> public_documentation
- cost-1.1.1 unverified: monthly budget (amortized) <= 9000 USD -> cost_input

## Review and approval

- Independent review round 0: approve_draft; 0 finding(s); checks: evidence_support, conflict_handling, capacity, constraint_consistency, independent_line_recalculation, run_rate_and_term_arithmetic, branch_records, memo
- Human decision: none recorded.
- Release gate: DRAFT
  - no human decision recorded

## Provenance

- Case fv-gpu, version v1; run status awaiting_human; revisions 0
- Agents that acted: architecture_specialist, evidence_researcher, financial_analyst, independent_reviewer, supervisor
- Tool calls through the guardrail gateway: 56 allowed, 0 denied
- Evidence retrieved over MCP (stdio); accepted: aws-gp3-iops-1, aws-gp3-limits-1, aws-gp3-throughput-1, aws-io2-contrast-1
- Memo revision 0, assembled by the supervisor from the run state
- Exported 2026-12-14 17:22 UTC from the stored checkpoint

This report is decision support only. It is not a vendor, budget, design or provisioning decision.
