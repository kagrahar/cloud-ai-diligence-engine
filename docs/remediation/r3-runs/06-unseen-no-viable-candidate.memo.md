# Due diligence memo - synthetic-unseen-log-archive

**DRAFT - machine-generated, not approved (case unseen v1)**

Pricing: VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits.

## Requirements

- Regions allowed: eu-west-1; residency: EU
- Compute: 8 vCPU, 32 GiB RAM
- Storage: 3072 GiB gp3, 2500 IOPS, 100 MiB/s
- Availability 99.5%, RTO 24 h, RPO 12 h; budget 400.00 USD; term 36 months
- Hard constraints: EU data residency, RPO <= 12 hours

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
| cost-1 | cost | infeasible | eu-west-1 1 x m6i.2xlarge (on_demand); 1 x gp3 3072 GiB; single_az | 781.38 | 36 mo: 28129.54, 60 mo: 46882.56 | 3 |
| performance-1 | performance | infeasible | eu-west-1 1 x c6i.8xlarge (on_demand); 1 x gp3 3072 GiB; single_az | 1534.84 | 36 mo: 55254.23, 60 mo: 92090.37 | 3 |
| balanced-resilience-1 | balanced-resilience | infeasible | eu-west-1 1 x m6i.2xlarge (on_demand); 1 x gp3 3072 GiB; multi_az | 1364.15 | 36 mo: 49109.48, 60 mo: 81849.12 | 4 |

Leading candidate for human review: none (no viable candidate).
Pareto front: empty.

- cost-1 fails: monthly budget (amortized) <= 400.00 USD
- performance-1 fails: monthly budget (amortized) <= 400.00 USD
- balanced-resilience-1 fails: monthly budget (amortized) <= 400.00 USD

## Open issues and evidence still needed

- budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view
- budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view
- evidence missing: availability (for availability constraint; public_documentation)
- evidence missing: recovery_time (for RTO constraint; benchmark_or_measurement)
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
