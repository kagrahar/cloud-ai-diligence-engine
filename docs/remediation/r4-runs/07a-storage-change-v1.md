# 07a-storage-change-v1

Step 10 (before): budget 1500 USD/month (monthly, amortized), no vendor proposal, 6000 IOPS / 250 MiB/s.

- INFO: **storage-change v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 49 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x m6i.4xlarge (reserved_3yr_all_upfront) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | single_az | 1,486.29 | 53,506.56 | 91,833.60 | 3 | 56.25 | - | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 1500 USD | fits the budget only with reserved_3yr_all_upfront (36-month commitment, 7968.00 USD upfront); priced on demand it would be 1825.60 USD (monthly run-rate, upfront fees amortized over their commitment), above the 1500 USD budget: financial approval of the commitment is required |
| performance-1.2 | performance | infeasible | False | False | us-east-1 | 1 x c6i.8xlarge (on_demand) | 1 x gp3 8192 GiB, 9000 IOPS, 375 MiB/s | single_az | 2,277.76 | 81,999.36 | 136,665.60 | 3 | 76.04 | monthly budget (amortized) <= 1500 USD | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |
| balanced-resilience-1 | balanced-resilience | infeasible | False | False | us-east-1 | 1 x m6i.4xlarge (on_demand) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | multi_az | 3,061.60 | 110,217.60 | 183,696.00 | 4 | 51.14 | monthly budget (amortized) <= 1500 USD | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |
