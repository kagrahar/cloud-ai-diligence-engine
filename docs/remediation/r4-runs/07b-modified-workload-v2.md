# 07b-modified-workload-v2

Step 10 (after): only IOPS 6000 -> 8000 and throughput 250 -> 400 MiB/s changed; rerun as v2.

- WARNING: **storage-change v2 - ESCALATED**: The assessment needs a human to resolve the issues below. It is not a recommendation.

| Metric | Value |
|---|---|
| Case version | v2 |
| Status | escalated |
| Revision rounds | 0 |
| Tool calls (denied) | 35 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1 | cost | infeasible | False | False | us-east-1 | 1 x m6i.4xlarge (on_demand) | 1 x gp3 8192 GiB, 8000 IOPS, 400 MiB/s | single_az | 1,841.60 | 66,297.60 | 110,496.00 | 3 | 56.25 | monthly budget (amortized) <= 1500 USD | instance_ebs_throughput >= 400 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |
| performance-1 | performance | infeasible | False | False | us-east-1 | 1 x c6i.8xlarge (on_demand) | 1 x gp3 8192 GiB, 10000 IOPS, 500 MiB/s | single_az | 2,287.76 | 82,359.36 | 137,265.60 | 3 | 63.65 | monthly budget (amortized) <= 1500 USD | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |
| balanced-resilience-1 | balanced-resilience | infeasible | False | False | us-east-1 | 1 x m6i.4xlarge (on_demand) | 1 x gp3 8192 GiB, 8000 IOPS, 400 MiB/s | multi_az | 3,093.60 | 111,369.60 | 185,616.00 | 4 | 51.11 | monthly budget (amortized) <= 1500 USD | instance_ebs_throughput >= 400 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |

| Kind | Issue |
|---|---|
| escalation | no explored configuration satisfies the hard constraints |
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
| v1 | SUPERSEDED | 6000 | 250 | 1500 | cost-1.1.1 | 1,486.29 | 0 |
| v2 | ESCALATED | 8000 | 400 | 1500 | - | - | 1 |

| Requirement | Before | After |
|---|---|---|
| iops | 6000 IOPS | 8000 IOPS |
| throughput_mib_s | 250 MiB/s | 400 MiB/s |
