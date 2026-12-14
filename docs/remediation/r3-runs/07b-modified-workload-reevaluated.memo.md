# Due diligence memo - synthetic-storage-migration

**DRAFT - machine-generated, not approved (case storage-change v2)**

Pricing: VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits.

## Requirements

- Regions allowed: us-east-1; residency: US
- Compute: 16 vCPU, 64 GiB RAM
- Storage: 8192 GiB gp3, 8000 IOPS, 400 MiB/s
- Availability 99.9%, RTO 4 h, RPO 1 h; budget 1500.00 USD; term 36 months
- Hard constraints: US data residency, RTO <= 4 hours, RPO <= 1 hour

## Evidence

- [aws-gp3-iops-1] gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 50 (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-gp3-limits-1] A gp3 volume can range in size from 1 GiB to 64 TiB. (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-gp3-throughput-1] gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost  (https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html, Tier 1, retrieved 2026-12-12)
- [aws-io2-contrast-1] io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. (https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html, Tier 1, retrieved 2026-12-12)

## Source conflicts

- conflict-1: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; authoritative value 3000 IOPS [aws-gp3-iops-1]; resolution: authoritative_source_preferred
- conflict-2: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; authoritative value 125 MiB/s [aws-gp3-throughput-1]; resolution: authoritative_source_preferred

## Architecture candidates

| Candidate | Profile | Status | Configuration | Known run-rate USD/month | Known TCO by term (USD) | Unknown cost items |
|---|---|---|---|---|---|---|
| cost-1 | cost | infeasible | us-east-1 1 x m6i.4xlarge (on_demand); 1 x gp3 8192 GiB; single_az | 1841.60 | 36 mo: 66297.60, 60 mo: 110496.00 | 3 |
| performance-1 | performance | infeasible | us-east-1 1 x c6i.8xlarge (on_demand); 1 x gp3 8192 GiB; single_az | 2287.76 | 36 mo: 82359.36, 60 mo: 137265.60 | 3 |
| balanced-resilience-1 | balanced-resilience | infeasible | us-east-1 1 x m6i.4xlarge (on_demand); 1 x gp3 8192 GiB; multi_az | 3093.60 | 36 mo: 111369.60, 60 mo: 185616.00 | 4 |

Leading candidate for human review: none (no viable candidate).
Pareto front: empty.

- cost-1 fails: monthly budget (amortized) <= 1500.00 USD
- performance-1 fails: monthly budget (amortized) <= 1500.00 USD
- balanced-resilience-1 fails: monthly budget (amortized) <= 1500.00 USD

## Open issues and evidence still needed

- budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view
- budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view
- evidence missing: availability (for availability constraint; public_documentation)
- evidence missing: recovery_time (for RTO constraint; benchmark_or_measurement)
- evidence missing: latency (for latency constraint; benchmark_or_measurement)
- evidence missing: gp3.max_throughput_at_iops (for gp3 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.baseline_throughput_mib_s (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.iops_per_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.throughput_mib_s_per_iops (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.min_size_gib (for io2 volume layout and cost; public_documentation)
- evidence missing: io2.max_size_gib (for io2 volume layout and cost; public_documentation)

## Review and approval

- Independent review: pending at memo assembly; see the review record.
- Human decision: none. This memo is not a vendor, budget or design approval.
