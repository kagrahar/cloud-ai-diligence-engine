# D3-02-calculations-cost-1.1.1

D3: cost lines, terms, capacity and constraints for cost-1.1.1 (cost).

- INFO: **fv-gpu v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 56 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Category | Description | Status | Monthly USD | One-time USD | Formula | Rates | Why unknown |
|---|---|---|---|---|---|---|---|
| compute | primary compute: 1 x g6e.12xlarge (reserved_3yr_all_upfront) in us-east-1 | calculated | 0.00 | - | 1 x 0E-10 USD/h x 730 h | verified_public:us-east-1:WQQS6F2KBBC6SNR8:reserved_3yr_all_upfront:hourly |  |
| compute | primary compute: upfront fee, 1 x g6e.12xlarge (reserved_3yr_all_upfront) | calculated | unknown | 103,681.00 | 1 x 103681 USD per 36-month commitment | verified_public:us-east-1:WQQS6F2KBBC6SNR8:reserved_3yr_all_upfront:upfront |  |
| storage | primary: gp3 storage 1 x 2048 GiB in us-east-1 | calculated | 163.84 | - | max(provisioned 2048 GiB, grown data) x 0.0800000000 USD/GiB-month | verified_public:us-east-1:JG3KUJMBRGHV3N8G:storage |  |
| storage_performance | primary: gp3 IOPS above baseline (17000 per volume x 1) | calculated | 85.00 | - | (20000 - baseline 3000 [aws-gp3-iops-1]) x 1 x 0.0050000000 | verified_public:us-east-1:7Q58NR58VQEASA4W:iops |  |
| storage_performance | primary: gp3 throughput MiB/s above baseline (375 per volume x 1) | calculated | 15.00 | - | (500 - baseline 125 [aws-gp3-throughput-1]) x 1 x 0.0400000000 | verified_public:us-east-1:SQUFRQX4K92S4SBB:throughput |  |
| backup | EBS snapshot baseline (full copy of data) in us-east-1 | calculated | 102.40 | - | grown data GiB x 0.0500000000 USD/GiB-month | verified_public:us-east-1:7U7TWP44UP36AT3R:snapshot |  |
| backup | incremental snapshot storage | unknown | unknown | - | not calculable |  | daily change rate not provided |
| network | internet egress | unknown | unknown | - | not calculable |  | workload does not state monthly egress volume |
| licensing | operating system licence | calculated | 0.00 | - | 0: Linux 'No License required' price rows |  |  |
| operations | operations, monitoring and support labour | unknown | unknown | - | not calculable |  | no evidence or input for operating costs in R2 |
| migration | migration effort and cut-over | unknown | unknown | - | not calculable |  | migration effort is not estimated in R2 |

| Term (months) | Known total USD (cash) | Known total USD (amortized) | Committed beyond term USD | Unknown items |
|---|---|---|---|---|
| 36 | 116,865.64 | 116,865.64 | 0.00 | incremental snapshot storage, internet egress, operations, monitoring and support labour, migration effort and cut-over |
| 60 | 229,336.40 | 194,776.07 | 0.00 | incremental snapshot storage, internet egress, operations, monitoring and support labour, migration effort and cut-over |

| Dimension | Unit | Required | Provisioned |
|---|---|---|---|
| vcpu | vCPU | 32 | 48 |
| memory | GiB | 128 | 384 |
| gpu_count | GPU | 2 | 4 |
| gpu_memory_per_gpu | GiB | 48 | 48 |
| storage | GiB | 2048 | 2048 |
| volume_iops | IOPS | 20000 | 20000 |
| volume_throughput | MiB/s | 500 | 500 |
| instance_ebs_throughput | MiB/s | 500 | 2384.19 |

| Constraint | Category | Hard | Result | Detail | Evidence |
|---|---|---|---|---|---|
| vcpu >= 32 vCPU | capacity | True | pass | provisioned 48 vCPU |  |
| memory >= 128 GiB | capacity | True | pass | provisioned 384 GiB |  |
| gpu_count >= 2 GPU | capacity | True | pass | provisioned 4 GPU |  |
| gpu_memory_per_gpu >= 48 GiB | capacity | True | pass | provisioned 48 GiB |  |
| storage >= 2048 GiB | capacity | True | pass | provisioned 2048 GiB |  |
| volume_iops >= 20000 IOPS | performance | True | pass | provisioned 20000 IOPS |  |
| volume_throughput >= 500 MiB/s | performance | True | pass | provisioned 500 MiB/s |  |
| instance_ebs_throughput >= 500 MiB/s | performance | True | pass | provisioned 2384.19 MiB/s |  |
| gp3 volume size >= minimum | limit | True | pass | value 2048 vs evidenced limit 1 GiB | aws-gp3-limits-1 |
| gp3 volume size <= maximum | limit | True | pass | value 2048 vs evidenced limit 65536 GiB | aws-gp3-limits-1 |
| gp3 IOPS per volume <= maximum | limit | True | pass | value 20000 vs evidenced limit 80000 IOPS | aws-gp3-iops-1 |
| gp3 IOPS <= IOPS-per-GiB ratio x size | limit | True | pass | value 20000 vs evidenced limit 1024000 IOPS | aws-gp3-iops-1 |
| gp3 throughput per volume <= maximum | limit | True | pass | value 500 vs evidenced limit 2000 MiB/s | aws-gp3-throughput-1 |
| gp3 throughput <= MiB/s-per-IOPS ratio x IOPS | limit | True | pass | value 500 vs evidenced limit 5000.00 MiB/s | aws-gp3-throughput-1 |
| region us-east-1 in allowed regions | region | True | pass | allowed regions: ['us-east-1', 'us-west-2'] |  |
| data sovereignty in ['US'] | compliance | True | pass | all data regions within ['US'] |  |
| GPU VRAM >= 48 GiB | capacity | True | pass | per-GPU memory 48 GiB (requirement applied per GPU) |  |
| latency <= 100 ms | latency | True | unknown | no latency measurement or benchmark evidence for this configuration |  |
| RPO <= 1 hours | recovery | True | pass | design RPO 1 h vs required 1 h (EBS snapshots every 1 h; snapshot completion time is not evidenced) |  |
| RTO <= 2 hours | recovery | True | unknown | no evidenced RTO for this topology (EBS snapshots every 1 h; snapshot completion time is not evidenced) |  |
| availability >= 99.9% | availability | True | unknown | no SLA or availability evidence in the evidence corpus |  |
| monthly budget (amortized) <= 9000 USD | budget | True | unknown | known monthly run-rate, upfront fees amortized over their commitment 3246.27 USD is within the budget, but unknown: ['incremental snapshot storage', 'internet egress'] |  |
