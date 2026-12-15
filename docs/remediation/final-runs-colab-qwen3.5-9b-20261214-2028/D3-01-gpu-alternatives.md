# D3-01-gpu-alternatives

D3: GPU workload, budget 9,000 USD/month; three alternatives and the vendor's design checked.

- INFO: **fv-gpu v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 59 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x g6e.12xlarge (reserved_3yr_all_upfront) | 1 x gp3 2048 GiB, 20000 IOPS, 500 MiB/s | single_az | 3,246.27 | 116,865.64 | 229,336.40 | 4 | 57.27 | - | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9%, monthly budget (amortized) <= 9000 USD | - |
| performance-1.2.2 | performance | conditional | False | True | us-east-1 | 1 x g6e.12xlarge (reserved_3yr_no_upfront) | 1 x gp3 2048 GiB, 30000 IOPS, 750 MiB/s | single_az | 3,735.20 | 134,467.15 | 224,111.92 | 4 | 82.27 | - | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9%, monthly budget (amortized) <= 9000 USD | - |
| balanced-resilience-1.3.1 | balanced-resilience | conditional | False | True | us-east-1 | 1 x g6e.12xlarge (reserved_3yr_no_upfront) | 1 x gp3 2048 GiB, 25000 IOPS, 625 MiB/s | multi_az | 7,308.00 | 263,087.90 | 438,479.83 | 5 | 76.77 | - | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9%, monthly budget (amortized) <= 9000 USD | fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 16009.33 USD (monthly run-rate, upfront fees amortized over their commitment), above the 9000 USD budget: financial approval of the commitment is required |

| Round | Model | Latency ms | Proposed | Accepted | Tool verdict |
|---|---|---|---|---|---|
| 1 | ollama:qwen3.5:9b | 25608 | us-west-2 g6e.12xlarge reserved_3yr_all_upfront gp3 single_az | False | configuration already evaluated as cost-1.2.1 |
| 1 | ollama:qwen3.5:9b | 25608 | us-east-1 g6e.24xlarge reserved_3yr_no_upfront gp3 multi_az_cross_region_backup | True | model-r1-2: infeasible, 10234.66 USD/mo |
| 1 | ollama:qwen3.5:9b | 25608 | us-east-1 g6e.24xlarge reserved_3yr_no_upfront io2 single_az | True | model-r1-3: conditional, 7059.49 USD/mo |
| 2 | ollama:qwen3.5:9b | 24851 | us-west-2 g6e.12xlarge reserved_3yr_all_upfront gp3 single_az | False | configuration already evaluated as cost-1.2.1 |
| 2 | ollama:qwen3.5:9b | 24851 | us-east-1 g6e.24xlarge reserved_3yr_no_upfront gp3 multi_az_cross_region_backup | False | configuration already evaluated as model-r1-2 |
| 2 | ollama:qwen3.5:9b | 24851 | us-east-1 g6e.24xlarge reserved_3yr_no_upfront io2 single_az | False | configuration already evaluated as model-r1-3 |

| Conflict | Parameter | Claimed | Claim source | Authoritative | Evidence | Severity | Resolution | Claim text |
|---|---|---|---|---|---|---|---|---|
| conflict-1 | gp3.baseline_iops | 6000 IOPS | evidence:vendor-gp3-untrue-1 | 3000 IOPS | aws-gp3-iops-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| conflict-2 | gp3.baseline_throughput_mib_s | 250 MiB/s | evidence:vendor-gp3-untrue-1 | 125 MiB/s | aws-gp3-throughput-1 | high | authoritative_source_preferred | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |

| Status | Category | Finding |
|---|---|---|
| fail | gpu_memory | g5.12xlarge has 24 GiB per GPU < 48 GiB required per GPU (per_gpu) |
| info | cost lower bound | 1820.70 USD/month (compute 1 x g5.12xlarge cheapest purchase option 1556.86; gp3 storage 163.84; gp3 IOPS above baseline 85.00; gp3 throughput above baseline 15.00; excludes backups, snapshots, licensing, operations, migration) |
| info | not stated | stated_monthly_cost_usd |

| Kind | Issue |
|---|---|
| requirement | gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); confirm whether the model is split across GPUs |
| missing evidence | availability (needed for availability constraint; resolve by public_documentation) |
| missing evidence | recovery_time (needed for RTO constraint; resolve by benchmark_or_measurement) |
| missing evidence | latency (needed for latency constraint; resolve by benchmark_or_measurement) |
| missing evidence | gpu_memory (needed for GPU memory constraint; resolve by public_documentation) |
| missing evidence | gp3.max_throughput_at_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_throughput_mib_s (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.iops_per_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.throughput_mib_s_per_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.min_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.max_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| architecture | gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); confirm whether the model is split across GPUs |
