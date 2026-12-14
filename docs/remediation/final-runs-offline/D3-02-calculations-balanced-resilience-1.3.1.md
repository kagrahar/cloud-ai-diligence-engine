# D3-02-calculations-balanced-resilience-1.3.1

D3: cost lines, terms, capacity and constraints for balanced-resilience-1.3.1 (balanced-resilience).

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
| compute | primary compute: 1 x g6e.12xlarge (reserved_3yr_no_upfront) in us-east-1 | calculated | 3,308.96 | - | 1 x 4.5328200000 USD/h x 730 h | verified_public:us-east-1:WQQS6F2KBBC6SNR8:reserved_3yr_no_upfront:hourly |  |
| storage | primary: gp3 storage 1 x 2048 GiB in us-east-1 | calculated | 163.84 | - | max(provisioned 2048 GiB, grown data) x 0.0800000000 USD/GiB-month | verified_public:us-east-1:JG3KUJMBRGHV3N8G:storage |  |
| storage_performance | primary: gp3 IOPS above baseline (22000 per volume x 1) | calculated | 110.00 | - | (25000 - baseline 3000 [aws-gp3-iops-1]) x 1 x 0.0050000000 | verified_public:us-east-1:7Q58NR58VQEASA4W:iops |  |
| storage_performance | primary: gp3 throughput MiB/s above baseline (500 per volume x 1) | calculated | 20.00 | - | (625 - baseline 125 [aws-gp3-throughput-1]) x 1 x 0.0400000000 | verified_public:us-east-1:SQUFRQX4K92S4SBB:throughput |  |
| backup | EBS snapshot baseline (full copy of data) in us-east-1 | calculated | 102.40 | - | grown data GiB x 0.0500000000 USD/GiB-month | verified_public:us-east-1:7U7TWP44UP36AT3R:snapshot |  |
| backup | incremental snapshot storage | unknown | unknown | - | not calculable |  | daily change rate not provided |
| dr | second-AZ standby compute: 1 x g6e.12xlarge (reserved_3yr_no_upfront) in us-east-1 | calculated | 3,308.96 | - | 1 x 4.5328200000 USD/h x 730 h | verified_public:us-east-1:WQQS6F2KBBC6SNR8:reserved_3yr_no_upfront:hourly |  |
| dr | second-AZ replica: gp3 storage 1 x 2048 GiB in us-east-1 | calculated | 163.84 | - | max(provisioned 2048 GiB, grown data) x 0.0800000000 USD/GiB-month | verified_public:us-east-1:JG3KUJMBRGHV3N8G:storage |  |
| dr | second-AZ replica: gp3 IOPS above baseline (22000 per volume x 1) | calculated | 110.00 | - | (25000 - baseline 3000 [aws-gp3-iops-1]) x 1 x 0.0050000000 | verified_public:us-east-1:7Q58NR58VQEASA4W:iops |  |
| dr | second-AZ replica: gp3 throughput MiB/s above baseline (500 per volume x 1) | calculated | 20.00 | - | (625 - baseline 125 [aws-gp3-throughput-1]) x 1 x 0.0400000000 | verified_public:us-east-1:SQUFRQX4K92S4SBB:throughput |  |
| dr | cross-AZ replication transfer (charged in and out) | unknown | unknown | - | not calculable |  | daily change rate not provided |
| network | internet egress | unknown | unknown | - | not calculable |  | workload does not state monthly egress volume |
| licensing | operating system licence | calculated | 0.00 | - | 0: Linux 'No License required' price rows |  |  |
| operations | operations, monitoring and support labour | unknown | unknown | - | not calculable |  | no evidence or input for operating costs in R2 |
| migration | migration effort and cut-over | unknown | unknown | - | not calculable |  | migration effort is not estimated in R2 |

| Term (months) | Known total USD (cash) | Known total USD (amortized) | Committed beyond term USD | Unknown items |
|---|---|---|---|---|
| 36 | 263,087.90 | 263,087.90 | 0.00 | incremental snapshot storage, cross-AZ replication transfer (charged in and out), internet egress, operations, monitoring and support labour, migration effort and cut-over |
| 60 | 438,479.83 | 438,479.83 | 79,415.01 | incremental snapshot storage, cross-AZ replication transfer (charged in and out), internet egress, operations, monitoring and support labour, migration effort and cut-over |

| Dimension | Unit | Required | Provisioned |
|---|---|---|---|
| vcpu | vCPU | 32 | 48 |
| memory | GiB | 128 | 384 |
| gpu_count | GPU | 2 | 4 |
| gpu_memory_per_gpu | GiB | 48 | 48 |
| storage | GiB | 2048 | 2048 |
| volume_iops | IOPS | 20000 | 25000 |
| volume_throughput | MiB/s | 500 | 625 |
| instance_ebs_throughput | MiB/s | 500 | 2384.19 |

| Constraint | Category | Hard | Result | Detail | Evidence |
|---|---|---|---|---|---|
| vcpu >= 32 vCPU | capacity | True | pass | provisioned 48 vCPU |  |
| memory >= 128 GiB | capacity | True | pass | provisioned 384 GiB |  |
| gpu_count >= 2 GPU | capacity | True | pass | provisioned 4 GPU |  |
| gpu_memory_per_gpu >= 48 GiB | capacity | True | pass | provisioned 48 GiB |  |
| storage >= 2048 GiB | capacity | True | pass | provisioned 2048 GiB |  |
| volume_iops >= 20000 IOPS | performance | True | pass | provisioned 25000 IOPS |  |
| volume_throughput >= 500 MiB/s | performance | True | pass | provisioned 625 MiB/s |  |
| instance_ebs_throughput >= 500 MiB/s | performance | True | pass | provisioned 2384.19 MiB/s |  |
| gp3 volume size >= minimum | limit | True | pass | value 2048 vs evidenced limit 1 GiB | aws-gp3-limits-1 |
| gp3 volume size <= maximum | limit | True | pass | value 2048 vs evidenced limit 65536 GiB | aws-gp3-limits-1 |
| gp3 IOPS per volume <= maximum | limit | True | pass | value 25000 vs evidenced limit 80000 IOPS | aws-gp3-iops-1 |
| gp3 IOPS <= IOPS-per-GiB ratio x size | limit | True | pass | value 25000 vs evidenced limit 1024000 IOPS | aws-gp3-iops-1 |
| gp3 throughput per volume <= maximum | limit | True | pass | value 625 vs evidenced limit 2000 MiB/s | aws-gp3-throughput-1 |
| gp3 throughput <= MiB/s-per-IOPS ratio x IOPS | limit | True | pass | value 625 vs evidenced limit 6250.00 MiB/s | aws-gp3-throughput-1 |
| region us-east-1 in allowed regions | region | True | pass | allowed regions: ['us-east-1', 'us-west-2'] |  |
| data sovereignty in ['US'] | compliance | True | pass | all data regions within ['US'] |  |
| GPU VRAM >= 48 GiB | capacity | True | pass | per-GPU memory 48 GiB (requirement applied per GPU) |  |
| latency <= 100 ms | latency | True | unknown | no latency measurement or benchmark evidence for this configuration |  |
| RPO <= 1 hours | recovery | True | pass | design RPO 1 h vs required 1 h (EBS snapshots every 1 h; snapshot completion time is not evidenced; standby instance and replica volume in a second Availability Zone) |  |
| RTO <= 2 hours | recovery | True | unknown | no evidenced RTO for this topology (EBS snapshots every 1 h; snapshot completion time is not evidenced; standby instance and replica volume in a second Availability Zone) |  |
| availability >= 99.9% | availability | True | unknown | no SLA or availability evidence in the evidence corpus |  |
| monthly budget (amortized) <= 9000 USD | budget | True | unknown | known monthly run-rate, upfront fees amortized over their commitment 7308.00 USD is within the budget, but unknown: ['incremental snapshot storage', 'cross-AZ replication transfer (charged in and out)', 'internet egress'] |  |
