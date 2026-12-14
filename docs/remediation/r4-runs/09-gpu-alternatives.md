# 09-gpu-alternatives

GPU workload: three alternative architectures with candidate-specific TCO.

- INFO: **gpu-inference v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 46 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x g6e.12xlarge (reserved_3yr_all_upfront) | 1 x gp3 2048 GiB, 20000 IOPS, 500 MiB/s | single_az | 3,246.27 | 116,865.64 | 229,336.40 | 4 | 57.27 | - | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9%, monthly budget (amortized) <= 5000.00 USD | fits the budget only with reserved_3yr_all_upfront (36-month commitment, 103681.00 USD upfront); priced on demand it would be 8025.87 USD (monthly run-rate, upfront fees amortized over their commitment), above the 5000.00 USD budget: financial approval of the commitment is required |
| performance-1.2.2 | performance | conditional | False | True | us-east-1 | 1 x g6e.12xlarge (reserved_3yr_no_upfront) | 1 x gp3 2048 GiB, 30000 IOPS, 750 MiB/s | single_az | 3,735.20 | 134,467.15 | 224,111.92 | 4 | 82.27 | - | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9%, monthly budget (amortized) <= 5000.00 USD | fits the budget only with reserved_3yr_no_upfront (36-month commitment, 0.00 USD upfront); priced on demand it would be 8085.87 USD (monthly run-rate, upfront fees amortized over their commitment), above the 5000.00 USD budget: financial approval of the commitment is required |
| balanced-resilience-1 | balanced-resilience | infeasible | False | False | us-east-1 | 1 x g6e.12xlarge (on_demand) | 1 x gp3 2048 GiB, 20000 IOPS, 500 MiB/s | multi_az | 15,949.33 | 574,176.04 | 956,960.06 | 5 | 49.37 | monthly budget (amortized) <= 5000.00 USD | latency <= 100 ms, RTO <= 2 hours, availability >= 99.9% | - |

| Kind | Issue |
|---|---|
| requirement | budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view |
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
| architecture | budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view |
| architecture | gpu_memory_scope not stated: GPU VRAM requirement applied per GPU (conservative); confirm whether the model is split across GPUs |
