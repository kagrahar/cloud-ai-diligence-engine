# 02-leading-candidate-calculations

Step 8: cost lines, terms, capacity and constraints for cost-1.1.1.

- INFO: **storage-migration v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 52 (0) |
| Evidence accepted | 4 |
| Source conflicts | 4 |

| Category | Description | Status | Monthly USD | One-time USD | Formula | Rates | Why unknown |
|---|---|---|---|---|---|---|---|
| compute | primary compute: 1 x m6i.4xlarge (reserved_3yr_all_upfront) in us-east-1 | calculated | 0.00 | - | 1 x 0E-10 USD/h x 730 h | verified_public:us-east-1:RXNCKVEZBNE693G4:reserved_3yr_all_upfront:hourly |  |
| compute | primary compute: upfront fee, 1 x m6i.4xlarge (reserved_3yr_all_upfront) | calculated | unknown | 7,968.00 | 1 x 7968 USD per 36-month commitment | verified_public:us-east-1:RXNCKVEZBNE693G4:reserved_3yr_all_upfront:upfront |  |
| storage | primary: gp3 storage 1 x 8192 GiB in us-east-1 | calculated | 655.36 | - | max(provisioned 8192 GiB, grown data) x 0.0800000000 USD/GiB-month | verified_public:us-east-1:JG3KUJMBRGHV3N8G:storage |  |
| storage_performance | primary: gp3 IOPS above baseline (3000 per volume x 1) | calculated | 15.00 | - | (6000 - baseline 3000 [aws-gp3-iops-1]) x 1 x 0.0050000000 | verified_public:us-east-1:7Q58NR58VQEASA4W:iops |  |
| storage_performance | primary: gp3 throughput MiB/s above baseline (125 per volume x 1) | calculated | 5.00 | - | (250 - baseline 125 [aws-gp3-throughput-1]) x 1 x 0.0400000000 | verified_public:us-east-1:SQUFRQX4K92S4SBB:throughput |  |
| backup | EBS snapshot baseline (full copy of data) in us-east-1 | calculated | 409.60 | - | grown data GiB x 0.0500000000 USD/GiB-month | verified_public:us-east-1:7U7TWP44UP36AT3R:snapshot |  |
| backup | incremental snapshot storage | unknown | unknown | - | not calculable |  | daily change rate not provided |
| network | internet egress 2000 GiB/month from us-east-1 | calculated | 180.00 | - | tiered egress price for 2000 GiB (free tier not applied) | verified_public:us-east-1:HQEH3ZWJVT46JHRG:egress:0, verified_public:us-east-1:HQEH3ZWJVT46JHRG:egress:10240, verified_public:us-east-1:HQEH3ZWJVT46JHRG:egress:51200, verified_public:us-east-1:HQEH3ZWJVT46JHRG:egress:153600 |  |
| licensing | operating system licence | calculated | 0.00 | - | 0: Linux 'No License required' price rows |  |  |
| operations | operations, monitoring and support labour | unknown | unknown | - | not calculable |  | no evidence or input for operating costs in R2 |
| migration | migration effort and cut-over | unknown | unknown | - | not calculable |  | migration effort is not estimated in R2 |

| Term (months) | Known total USD (cash) | Known total USD (amortized) | Committed beyond term USD | Unknown items |
|---|---|---|---|---|
| 36 | 53,506.56 | 53,506.56 | 0.00 | incremental snapshot storage, operations, monitoring and support labour, migration effort and cut-over |
| 60 | 91,833.60 | 89,177.60 | 0.00 | incremental snapshot storage, operations, monitoring and support labour, migration effort and cut-over |

| Dimension | Unit | Required | Provisioned |
|---|---|---|---|
| vcpu | vCPU | 16 | 16 |
| memory | GiB | 64 | 64 |
| storage | GiB | 8192 | 8192 |
| volume_iops | IOPS | 6000 | 6000 |
| volume_throughput | MiB/s | 250 | 250 |
| instance_ebs_throughput | MiB/s | 250 | unknown |

| Constraint | Category | Hard | Result | Detail | Evidence |
|---|---|---|---|---|---|
| vcpu >= 16 vCPU | capacity | True | pass | provisioned 16 vCPU |  |
| memory >= 64 GiB | capacity | True | pass | provisioned 64 GiB |  |
| storage >= 8192 GiB | capacity | True | pass | provisioned 8192 GiB |  |
| volume_iops >= 6000 IOPS | performance | True | pass | provisioned 6000 IOPS |  |
| volume_throughput >= 250 MiB/s | performance | True | pass | provisioned 250 MiB/s |  |
| instance_ebs_throughput >= 250 MiB/s | performance | True | unknown | instance EBS bandwidth is published only as a burst ('Up to') value; sustained bandwidth is not evidenced |  |
| gp3 volume size >= minimum | limit | True | pass | value 8192 vs evidenced limit 1 GiB | aws-gp3-limits-1 |
| gp3 volume size <= maximum | limit | True | pass | value 8192 vs evidenced limit 65536 GiB | aws-gp3-limits-1 |
| gp3 IOPS per volume <= maximum | limit | True | pass | value 6000 vs evidenced limit 80000 IOPS | aws-gp3-iops-1 |
| gp3 IOPS <= IOPS-per-GiB ratio x size | limit | True | pass | value 6000 vs evidenced limit 4096000 IOPS | aws-gp3-iops-1 |
| gp3 throughput per volume <= maximum | limit | True | pass | value 250 vs evidenced limit 2000 MiB/s | aws-gp3-throughput-1 |
| gp3 throughput <= MiB/s-per-IOPS ratio x IOPS | limit | True | pass | value 250 vs evidenced limit 1500.00 MiB/s | aws-gp3-throughput-1 |
| region us-east-1 in allowed regions | region | True | pass | allowed regions: ['us-east-1'] |  |
| data sovereignty in ['US'] | compliance | True | pass | all data regions within ['US'] |  |
| US data residency | compliance | True | pass | all data regions ['us-east-1'] are in US |  |
| RTO <= 4 hours | recovery | True | unknown | no evidenced RTO for this topology (EBS snapshots every 1 h; snapshot completion time is not evidenced) |  |
| RPO <= 1 hour | recovery | True | pass | design RPO 1 h vs required 1 h (EBS snapshots every 1 h; snapshot completion time is not evidenced) |  |
| availability >= 99.9% | availability | True | unknown | no SLA or availability evidence in the evidence corpus |  |
| latency <= 20 ms | latency | True | unknown | no latency measurement or benchmark evidence for this configuration |  |
| monthly budget (amortized) <= 1600 USD | budget | True | unknown | known monthly run-rate, upfront fees amortized over their commitment 1486.29 USD is within the budget, but unknown: ['incremental snapshot storage'] |  |
