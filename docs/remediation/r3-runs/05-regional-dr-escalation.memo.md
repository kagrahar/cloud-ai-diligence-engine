# Due diligence memo - regional-dr-conflict

**DRAFT - machine-generated, not approved (case regional-dr v1)**

Pricing: VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits.

## Requirements

- Regions allowed: us-east-1, eu-west-1; residency: EU, US
- Compute: 24 vCPU, 96 GiB RAM
- Storage: 4096 GiB (type not stated), 10000 IOPS, 300 MiB/s
- Availability 99.99%, RTO 1 h, RPO 1 h; budget not stated USD; term 60 months
- Hard constraints: EU data residency, US continuity control, RPO <= 1 hour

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
| cost-1.1 | cost | conditional | eu-west-1 1 x m6i.8xlarge (reserved_3yr_no_upfront); 1 x gp3 4096 GiB; single_az | 1178.34 | 36 mo: 42420.13, 60 mo: 70700.21 | 4 |
| performance-1.2.2 | performance | conditional | eu-west-1 1 x m6i.8xlarge (reserved_3yr_no_upfront); 1 x gp3 4096 GiB; single_az | 1212.44 | 36 mo: 43647.73, 60 mo: 72746.21 | 4 |
| balanced-resilience-1.1.1 | balanced-resilience | conditional | eu-west-1 1 x m6i.8xlarge (reserved_3yr_no_upfront); 1 x gp3 4096 GiB; multi_az | 2185.97 | 36 mo: 78695.05, 60 mo: 131158.42 | 5 |

Leading candidate for human review: cost-1.1.
Pareto front: cost-1.1, performance-1.2.2, balanced-resilience-1.1.1.


## Open issues and evidence still needed

- missing input declared by the workload: region conflict owner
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
- cost-1.1 unverified: US continuity control -> human_decision
- cost-1.1 unverified: RTO <= 1 hours -> benchmark_or_measurement
- cost-1.1 unverified: availability >= 99.99% -> public_documentation
- cost-1.1 unverified: latency <= 75 ms -> benchmark_or_measurement

## Review and approval

- Independent review: pending at memo assembly; see the review record.
- Human decision: none. This memo is not a vendor, budget or design approval.
