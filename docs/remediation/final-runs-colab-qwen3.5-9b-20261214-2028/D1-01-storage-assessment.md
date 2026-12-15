# D1-01-storage-assessment

D1: storage migration, budget 2,000 USD/month (monthly, amortized), vendor design stated.

- INFO: **fv-storage v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 54 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x m6i.4xlarge (reserved_3yr_all_upfront) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | single_az | 1,486.29 | 53,506.56 | 91,833.60 | 3 | 56.25 | - | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 2000 USD | - |
| performance-1.2.2 | performance | conditional | False | True | us-east-1 | 1 x c6i.8xlarge (reserved_3yr_no_upfront) | 1 x gp3 8192 GiB, 9000 IOPS, 375 MiB/s | single_az | 1,722.05 | 61,993.71 | 103,322.85 | 3 | 82.00 | - | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 2000 USD | fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 2277.76 USD (monthly run-rate, upfront fees amortized over their commitment), above the 2000 USD budget: financial approval of the commitment is required |
| balanced-resilience-1 | balanced-resilience | infeasible | False | False | us-east-1 | 1 x m6i.4xlarge (on_demand) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | multi_az | 3,061.60 | 110,217.60 | 183,696.00 | 4 | 51.14 | monthly budget (amortized) <= 2000 USD | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |

| Round | Model | Latency ms | Proposed | Accepted | Tool verdict |
|---|---|---|---|---|---|
| 1 | ollama:qwen3.5:9b | 25864 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 1 | ollama:qwen3.5:9b | 25864 | us-east-1 m7i.4xlarge reserved_3yr_all_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 1 | ollama:qwen3.5:9b | 25864 | us-east-1 c6i.8xlarge reserved_1yr_no_upfront gp3 multi_az_cross_region_backup | False | multi_az_cross_region_backup needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 2 | ollama:qwen3.5:9b | 23566 | us-east-1 c6i.8xlarge reserved_3yr_no_upfront gp3 cross_region_warm_standby | False | cross_region_warm_standby needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 2 | ollama:qwen3.5:9b | 23566 | us-east-1 m7i.4xlarge reserved_3yr_all_upfront gp3 cross_region_warm_standby | False | cross_region_warm_standby needs dr_region set to a different allowed, priced region ['us-east-1'] |
| 2 | ollama:qwen3.5:9b | 23566 | us-east-1 c6i.8xlarge reserved_1yr_no_upfront gp3 cross_region_warm_standby | False | cross_region_warm_standby needs dr_region set to a different allowed, priced region ['us-east-1'] |

| Conflict | Parameter | Claimed | Claim source | Authoritative | Evidence | Severity | Resolution | Claim text |
|---|---|---|---|---|---|---|---|---|
| conflict-1 | gp3.baseline_iops | 6000 IOPS | evidence:vendor-gp3-untrue-1 | 3000 IOPS | aws-gp3-iops-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| conflict-2 | gp3.baseline_throughput_mib_s | 250 MiB/s | evidence:vendor-gp3-untrue-1 | 125 MiB/s | aws-gp3-throughput-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |

| Status | Category | Finding |
|---|---|---|
| unverified | instance_bandwidth | m6i.4xlarge EBS bandwidth is published only as 'up to' 1192.09 MiB/s (burst); sustained bandwidth for the required 250 MiB/s is not evidenced |
| info | cost lower bound | 1076.69 USD/month (compute 1 x m6i.4xlarge cheapest purchase option 221.33; gp3 storage 655.36; gp3 IOPS above baseline 15.00; gp3 throughput above baseline 5.00; internet egress 180.00; excludes backups, snapshots, licensing, operations, migration) |
| info | not stated | stated_monthly_cost_usd |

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
