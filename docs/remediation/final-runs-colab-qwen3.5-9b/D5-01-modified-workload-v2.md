# D5-01-modified-workload-v2

D5: only IOPS 6000 -> 8000 and throughput 250 -> 400 MiB/s changed; rerun as v2.

- INFO: **fv-vendor-conflict v2 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v2 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 57 (0) |
| Evidence accepted | 4 |
| Source conflicts | 4 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x m6i.4xlarge (reserved_3yr_all_upfront) | 1 x gp3 8192 GiB, 8000 IOPS, 400 MiB/s | single_az | 1,502.29 | 54,082.56 | 92,793.60 | 3 | 56.25 | - | instance_ebs_throughput >= 400 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 2000 USD | - |
| performance-1.2.2 | performance | conditional | False | True | us-east-1 | 1 x c6i.8xlarge (reserved_3yr_no_upfront) | 1 x gp3 8192 GiB, 12000 IOPS, 600 MiB/s | single_az | 1,746.05 | 62,857.71 | 104,762.85 | 3 | 82.00 | - | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 2000 USD | fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 2301.76 USD (monthly run-rate, upfront fees amortized over their commitment), above the 2000 USD budget: financial approval of the commitment is required |
| model-r2-3 | balanced-resilience | conditional | False | False | us-east-1 | 1 x c6i.8xlarge (reserved_3yr_no_upfront) | 1 x gp3 8192 GiB, 8000 IOPS, 400 MiB/s | single_az | 1,718.05 | 61,849.71 | 103,082.85 | 3 | 57.00 | - | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 2000 USD | fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 2273.76 USD (monthly run-rate, upfront fees amortized over their commitment), above the 2000 USD budget: financial approval of the commitment is required |

| Round | Model | Latency ms | Proposed | Accepted | Tool verdict |
|---|---|---|---|---|---|
| 1 | ollama:qwen3.5:9b | 27470 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 1 | ollama:qwen3.5:9b | 27470 | us-east-1 m7i.4xlarge reserved_3yr_all_upfront gp3 multi_az | True | model-r1-2: infeasible, 2459.55 USD/mo |
| 1 | ollama:qwen3.5:9b | 27470 | us-east-1 c6i.8xlarge reserved_1yr_no_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 2 | ollama:qwen3.5:9b | 24265 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 2 | ollama:qwen3.5:9b | 24265 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 multi_az | True | model-r2-2: infeasible, 2846.50 USD/mo |
| 2 | ollama:qwen3.5:9b | 24265 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 single_az | True | model-r2-3: conditional, 1718.05 USD/mo |

| Conflict | Parameter | Claimed | Claim source | Authoritative | Evidence | Severity | Resolution | Claim text |
|---|---|---|---|---|---|---|---|---|
| conflict-1 | gp3.baseline_iops | 16000 IOPS | vendor-claim:v1 | 3000 IOPS | aws-gp3-iops-1 | high | authoritative_source_preferred | gp3 volumes include a baseline of 16,000 IOPS and 1,000 MiB/s at no extra cost, so no performance provisioning is needed. |
| conflict-2 | gp3.baseline_throughput_mib_s | 1000 MiB/s | vendor-claim:v1 | 125 MiB/s | aws-gp3-throughput-1 | high | authoritative_source_preferred | gp3 volumes include a baseline of 16,000 IOPS and 1,000 MiB/s at no extra cost, so no performance provisioning is needed. |
| conflict-3 | gp3.baseline_iops | 6000 IOPS | evidence:vendor-gp3-untrue-1 | 3000 IOPS | aws-gp3-iops-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| conflict-4 | gp3.baseline_throughput_mib_s | 250 MiB/s | evidence:vendor-gp3-untrue-1 | 125 MiB/s | aws-gp3-throughput-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |

| Kind | Issue |
|---|---|
| missing evidence | availability (needed for availability constraint; resolve by public_documentation) |
| missing evidence | recovery_time (needed for RTO constraint; resolve by benchmark_or_measurement) |
| missing evidence | latency (needed for latency constraint; resolve by benchmark_or_measurement) |
| missing evidence | gp3.max_throughput_at_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_throughput_mib_s (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.iops_per_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.throughput_mib_s_per_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.min_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.max_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |

| Version | Status | IOPS | MiB/s | Budget USD | Leading candidate | Leading run-rate USD/mo | Escalations |
|---|---|---|---|---|---|---|---|
| v1 | SUPERSEDED | 6000 | 250 | 2000 | cost-1.1.1 | 1,486.29 | 0 |
| v2 | DRAFT | 8000 | 400 | 2000 | cost-1.1.1 | 1,502.29 | 0 |

| Requirement | Before | After |
|---|---|---|
| iops | 6000 IOPS | 8000 IOPS |
| throughput_mib_s | 250 MiB/s | 400 MiB/s |
