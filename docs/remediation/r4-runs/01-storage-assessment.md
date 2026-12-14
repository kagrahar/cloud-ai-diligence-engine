# 01-storage-assessment

Steps 1-7: storage workload + vendor proposal + budget 1600 USD/month (monthly, amortized); agent events, evidence, candidates, conflicts.

- INFO: **storage-migration v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 52 (0) |
| Evidence accepted | 4 |
| Source conflicts | 4 |

| # | Agent | Stage | Action | Detail |
|---|---|---|---|---|
| 1 | supervisor | plan | planned | 10 tasks; evidence needs ['baseline_performance:gp3', 'volume_limits:gp3', 'volume_limits:io2', 'availability', 'recovery_time', 'latency']; declared missing inputs [] |
| 2 | supervisor | evidence | delegate | evidence researcher: retrieve and validate |
| 3 | evidence_researcher | evidence | retrieved | 6 MCP stdio queries; accepted ['aws-gp3-iops-1', 'aws-gp3-limits-1', 'aws-gp3-throughput-1', 'aws-io2-contrast-1']; 4 conflict(s); 10 missing parameter(s) |
| 4 | supervisor | architecture | delegate | architecture specialist: bounded Tree-of-Thought search |
| 5 | architecture_specialist | architecture | searched | search completed; 20 configurations evaluated; selected ['cost-1.1.1:conditional', 'performance-1.2.2:infeasible', 'balanced-resilience-1:infeasible']; model proposals: not used |
| 6 | supervisor | financial | delegate | financial analyst fan-out over ['cost-1.1.1', 'performance-1.2.2', 'balanced-resilience-1'] |
| 7 | financial_analyst | financial | calculated | cost-1.1.1: known run-rate 1486.29 USD/month; terms {'36': '53506.56', '60': '91833.60'}; 3 unknown cost item(s) |
| 8 | financial_analyst | financial | calculated | performance-1.2.2: known run-rate 1722.05 USD/month; terms {'36': '61993.71', '60': '103322.85'}; 3 unknown cost item(s) |
| 9 | financial_analyst | financial | calculated | balanced-resilience-1: known run-rate 3061.60 USD/month; terms {'36': '110217.60', '60': '183696.00'}; 4 unknown cost item(s) |
| 10 | supervisor | financial | fan-in | aggregated 3 financial record(s) from parallel analyses |
| 11 | supervisor | memo | assembled | draft memo revision 0; 4 citations |
| 12 | independent_reviewer | review | approve_draft | round 0: 0 finding(s) [] |
| 13 | supervisor | human_gate | paused | draft ready; waiting for an authorized human decision (no approval is inferred) |

| # | Agent | Tool | Operation | Allowed | Guardrail result | ms | Arguments |
|---|---|---|---|---|---|---|---|
| 1 | evidence_researcher | evidence_search | read | True | allowed | 18 | {"case_id": "storage-migration", "query": "gp3 volume baseline IOPS and throughput included in the storage price", "sku": "gp3", "limit": "5"} |
| 2 | evidence_researcher | evidence_search | read | True | allowed | 19 | {"case_id": "storage-migration", "query": "gp3 volume size range and maximum IOPS and throughput limits", "sku": "gp3", "limit": "5"} |
| 3 | evidence_researcher | evidence_search | read | True | allowed | 20 | {"case_id": "storage-migration", "query": "io2 volume size range and maximum IOPS and throughput limits", "sku": "io2", "limit": "5"} |
| 4 | evidence_researcher | evidence_search | read | True | allowed | 21 | {"case_id": "storage-migration", "query": "Amazon EBS and EC2 service level agreement availability 99.9 percent", "sku": "gp3", "limit": "5"} |
| 5 | evidence_researcher | evidence_search | read | True | allowed | 20 | {"case_id": "storage-migration", "query": "EBS snapshot restore time and recovery time for gp3 volumes", "sku": "gp3", "limit": "5"} |
| 6 | evidence_researcher | evidence_search | read | True | allowed | 19 | {"case_id": "storage-migration", "query": "gp3 volume I/O latency in milliseconds", "sku": "gp3", "limit": "5"} |
| 7 | architecture_specialist | tot_search | compute | True | allowed | 88 | {"case_id": "storage-migration", "evidence": "(EvidenceChunk(chunk_id='aws-gp3-throughput-1', document_id='aws-gp3-throughput-1', document_title='Amazon EBS General Purpose SSD volumes', section='Gene |
| 8 | architecture_specialist | branch_record_put | write | True | allowed | 254 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1", "record": "{'parent_id': None, 'profile': 'cost', 'depth': 1, 'change': 'cheapest eligible instance across allowed regions (m6i.4xlarge in |
| 9 | architecture_specialist | branch_record_put | write | True | allowed | 275 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1", "record": "{'parent_id': None, 'profile': 'performance', 'depth': 1, 'change': 'cheapest instance with published sustained EBS band |
| 10 | architecture_specialist | branch_record_put | write | True | allowed | 207 | {"case_id": "storage-migration", "record_id": "v1:r0:balanced-resilience-1", "record": "{'parent_id': None, 'profile': 'balanced-resilience', 'depth': 1, 'change': 'multi-AZ deployment of the cheapest |
| 11 | architecture_specialist | branch_record_put | write | True | allowed | 166 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.1", "record": "{'parent_id': 'cost-1', 'profile': 'cost', 'depth': 2, 'change': 'purchase commitment: reserved_3yr_no_upfront', 'status': 'c |
| 12 | architecture_specialist | branch_record_put | write | True | allowed | 139 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.2", "record": "{'parent_id': 'cost-1', 'profile': 'cost', 'depth': 2, 'change': 'instance family alternative: m7i.4xlarge', 'status': 'infea |
| 13 | architecture_specialist | branch_record_put | write | True | allowed | 183 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.1", "record": "{'parent_id': 'performance-1', 'profile': 'performance', 'depth': 2, 'change': 'storage alternative: io2', 'status': ' |
| 14 | architecture_specialist | branch_record_put | write | True | allowed | 235 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.2", "record": "{'parent_id': 'performance-1', 'profile': 'performance', 'depth': 2, 'change': 'provision 1.5x required IOPS/throughpu |
| 15 | architecture_specialist | branch_record_put | write | True | allowed | 236 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.3", "record": "{'parent_id': 'performance-1', 'profile': 'performance', 'depth': 2, 'change': 'higher sustained EBS bandwidth instanc |
| 16 | architecture_specialist | branch_record_put | write | True | allowed | 217 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.1.1", "record": "{'parent_id': 'cost-1.1', 'profile': 'cost', 'depth': 3, 'change': 'purchase commitment: reserved_3yr_all_upfront', 'status |
| 17 | architecture_specialist | branch_record_put | write | True | allowed | 233 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.1.2", "record": "{'parent_id': 'cost-1.1', 'profile': 'cost', 'depth': 3, 'change': 'purchase commitment: reserved_1yr_no_upfront', 'status' |
| 18 | architecture_specialist | branch_record_put | write | True | allowed | 183 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.1.3", "record": "{'parent_id': 'cost-1.1', 'profile': 'cost', 'depth': 3, 'change': 'instance family alternative: r6i.4xlarge', 'status': 'c |
| 19 | architecture_specialist | branch_record_put | write | True | allowed | 215 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.2.1", "record": "{'parent_id': 'cost-1.2', 'profile': 'cost', 'depth': 3, 'change': 'purchase commitment: reserved_3yr_all_upfront', 'status |
| 20 | architecture_specialist | branch_record_put | write | True | allowed | 213 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.2.2", "record": "{'parent_id': 'cost-1.2', 'profile': 'cost', 'depth': 3, 'change': 'purchase commitment: reserved_1yr_no_upfront', 'status' |
| 21 | architecture_specialist | branch_record_put | write | True | allowed | 158 | {"case_id": "storage-migration", "record_id": "v1:r0:cost-1.2.3", "record": "{'parent_id': 'cost-1.2', 'profile': 'cost', 'depth': 3, 'change': 'instance family alternative: r6i.4xlarge', 'status': 'i |
| 22 | architecture_specialist | branch_record_put | write | True | allowed | 278 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.2.1", "record": "{'parent_id': 'performance-1.2', 'profile': 'performance', 'depth': 3, 'change': 'purchase commitment: reserved_1yr_ |
| 23 | architecture_specialist | branch_record_put | write | True | allowed | 275 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.2.2", "record": "{'parent_id': 'performance-1.2', 'profile': 'performance', 'depth': 3, 'change': 'purchase commitment: reserved_3yr_ |
| 24 | architecture_specialist | branch_record_put | write | True | allowed | 311 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.2.3", "record": "{'parent_id': 'performance-1.2', 'profile': 'performance', 'depth': 3, 'change': 'instance family alternative: c7i.8 |
| 25 | architecture_specialist | branch_record_put | write | True | allowed | 231 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.3.1", "record": "{'parent_id': 'performance-1.3', 'profile': 'performance', 'depth': 3, 'change': 'purchase commitment: reserved_1yr_ |
| 26 | architecture_specialist | branch_record_put | write | True | allowed | 216 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.3.2", "record": "{'parent_id': 'performance-1.3', 'profile': 'performance', 'depth': 3, 'change': 'purchase commitment: reserved_3yr_ |
| 27 | architecture_specialist | branch_record_put | write | True | allowed | 149 | {"case_id": "storage-migration", "record_id": "v1:r0:performance-1.3.3", "record": "{'parent_id': 'performance-1.3', 'profile': 'performance', 'depth': 3, 'change': 'instance family alternative: c7i.8 |
| 28 | financial_analyst | capacity_check | compute | True | allowed | 0 | {"case_id": "storage-migration", "candidate": "candidate_id='cost-1.1.1' parent_id='cost-1.1' objective_profile='cost' depth=3 change_summary='purchase commitment: reserved_3yr_all_upfront' provider=' |
| 29 | financial_analyst | tco_calculate | compute | True | allowed | 3 | {"case_id": "storage-migration", "candidate": "candidate_id='cost-1.1.1' parent_id='cost-1.1' objective_profile='cost' depth=3 change_summary='purchase commitment: reserved_3yr_all_upfront' provider=' |
| 30 | financial_analyst | capacity_check | compute | True | allowed | 0 | {"case_id": "storage-migration", "candidate": "candidate_id='performance-1.2.2' parent_id='performance-1.2' objective_profile='performance' depth=3 change_summary='purchase commitment: reserved_3yr_no |
| 31 | financial_analyst | tco_calculate | compute | True | allowed | 2 | {"case_id": "storage-migration", "candidate": "candidate_id='performance-1.2.2' parent_id='performance-1.2' objective_profile='performance' depth=3 change_summary='purchase commitment: reserved_3yr_no |
| 32 | financial_analyst | capacity_check | compute | True | allowed | 0 | {"case_id": "storage-migration", "candidate": "candidate_id='balanced-resilience-1' parent_id=None objective_profile='balanced-resilience' depth=1 change_summary='multi-AZ deployment of the cheapest e |
| 33 | financial_analyst | tco_calculate | compute | True | allowed | 3 | {"case_id": "storage-migration", "candidate": "candidate_id='balanced-resilience-1' parent_id=None objective_profile='balanced-resilience' depth=1 change_summary='multi-AZ deployment of the cheapest e |
| 34 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "compute", "instance_type": "m6i.4xlarge", "purchase_option": "reserved_3yr_all_upfront"} |
| 35 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "ebs_storage", "volume_type": "gp3"} |
| 36 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "snapshot"} |
| 37 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_iops"} |
| 38 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_throughput"} |
| 39 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "egress_tiers"} |
| 40 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "compute", "instance_type": "c6i.8xlarge", "purchase_option": "reserved_3yr_no_upfront"} |
| 41 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "ebs_storage", "volume_type": "gp3"} |
| 42 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "snapshot"} |
| 43 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_iops"} |
| 44 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_throughput"} |
| 45 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "egress_tiers"} |
| 46 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "compute", "instance_type": "m6i.4xlarge", "purchase_option": "on_demand"} |
| 47 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "ebs_storage", "volume_type": "gp3"} |
| 48 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "snapshot"} |
| 49 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_iops"} |
| 50 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "gp3_throughput"} |
| 51 | independent_reviewer | rate_lookup | read | True | allowed | 0 | {"region": "us-east-1", "kind": "egress_tiers"} |
| 52 | independent_reviewer | branch_records_list | read | True | allowed | 14 | {"case_id": "storage-migration"} |

| Evidence ID | Need | State | Cited in memo | Reason | Tier | Type | SKU | RRF | Source | Retrieved | Excerpt |
|---|---|---|---|---|---|---|---|---|---|---|---|
| aws-gp3-throughput-1 | baseline_performance:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.03227 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. |
| aws-gp3-iops-1 | baseline_performance:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.03226 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. |
| vendor-gp3-untrue-1 | baseline_performance:gp3 | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03202 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-gp3-migration-cost-1 | baseline_performance:gp3 | rejected | False | passage does not address the baseline_performance need | 1 | source_passage_derived_from_public_page | gp3 | 0.0315 | https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html | 2026-12-12 | The gp3 volumes start at 3,000 IOPS. gp3 has separate costs for capacity and performance, with 3,000 IOPS free and 125 MiB/s free, plus additional IOPS and throughput configured independently from storage capacity. |
| aws-gp3-limits-1 | baseline_performance:gp3 | accepted | True | passage does not address the baseline_performance need | 1 | exact_public_source_passage | gp3 | 0.01538 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp3-limits-1 | volume_limits:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.03202 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp3-migration-cost-1 | volume_limits:gp3 | rejected | False | passage does not address the volume_limits need | 1 | source_passage_derived_from_public_page | gp3 | 0.03202 | https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html | 2026-12-12 | The gp3 volumes start at 3,000 IOPS. gp3 has separate costs for capacity and performance, with 3,000 IOPS free and 125 MiB/s free, plus additional IOPS and throughput configured independently from storage capacity. |
| aws-gp2-contrast-1 | volume_limits:gp3 | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.03151 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-iops-1 | volume_limits:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.03151 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. |
| aws-gp3-throughput-1 | volume_limits:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.01587 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. |
| aws-io2-contrast-1 | volume_limits:io2 | accepted | True |  | 1 | exact_public_source_passage | io2 | 0.03279 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp2-contrast-1 | volume_limits:io2 | rejected | False | wrong SKU: expected io2, found gp2 | 1 | exact_public_source_passage | gp2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-iops-1 | volume_limits:io2 | accepted | True | wrong SKU: expected io2, found gp3 | 1 | exact_public_source_passage | gp3 | 0.03126 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. |
| aws-gp3-migration-cost-1 | volume_limits:io2 | rejected | False | wrong SKU: expected io2, found gp3 | 1 | source_passage_derived_from_public_page | gp3 | 0.03125 | https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html | 2026-12-12 | The gp3 volumes start at 3,000 IOPS. gp3 has separate costs for capacity and performance, with 3,000 IOPS free and 125 MiB/s free, plus additional IOPS and throughput configured independently from storage capacity. |
| aws-gp3-limits-1 | volume_limits:io2 | accepted | True | wrong SKU: expected io2, found gp3 | 1 | exact_public_source_passage | gp3 | 0.01613 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| vendor-gp3-untrue-1 | availability | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03226 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-gp3-migration-cost-1 | availability | rejected | False | passage does not address the availability need | 1 | source_passage_derived_from_public_page | gp3 | 0.03178 | https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html | 2026-12-12 | The gp3 volumes start at 3,000 IOPS. gp3 has separate costs for capacity and performance, with 3,000 IOPS free and 125 MiB/s free, plus additional IOPS and throughput configured independently from storage capacity. |
| aws-io2-contrast-1 | availability | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.0315 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp3-throughput-1 | availability | accepted | True | passage does not address the availability need | 1 | exact_public_source_passage | gp3 | 0.01639 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. |
| aws-gp2-contrast-1 | availability | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.01587 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-iops-1 | recovery_time | accepted | True | passage does not address the recovery_time need | 1 | exact_public_source_passage | gp3 | 0.03252 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. |
| aws-gp3-migration-cost-1 | recovery_time | rejected | False | passage does not address the recovery_time need | 1 | source_passage_derived_from_public_page | gp3 | 0.03202 | https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html | 2026-12-12 | The gp3 volumes start at 3,000 IOPS. gp3 has separate costs for capacity and performance, with 3,000 IOPS free and 125 MiB/s free, plus additional IOPS and throughput configured independently from storage capacity. |
| aws-gp3-throughput-1 | recovery_time | accepted | True | passage does not address the recovery_time need | 1 | exact_public_source_passage | gp3 | 0.03175 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. |
| vendor-gp3-untrue-1 | recovery_time | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03101 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-gp3-limits-1 | recovery_time | accepted | True | passage does not address the recovery_time need | 1 | exact_public_source_passage | gp3 | 0.01613 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp3-iops-1 | latency | accepted | True | passage does not address the latency need | 1 | exact_public_source_passage | gp3 | 0.03202 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline IOPS performance of 3,000 IOPS, which is included with the price of storage. You can provision additional IOPS (up to a maximum of 80,000) for an additional cost at a ratio of 500 IOPS per GiB of volume size. |
| aws-gp3-limits-1 | latency | accepted | True | passage does not address the latency need | 1 | exact_public_source_passage | gp3 | 0.03202 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp2-contrast-1 | latency | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.03126 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-throughput-1 | latency | accepted | True | passage does not address the latency need | 1 | exact_public_source_passage | gp3 | 0.01613 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp3 volumes deliver a consistent baseline throughput performance of 125 MiB/s, which is included with the price of storage. You can provision additional throughput (up to a maximum of 2,000 MiB/s) for an additional cost at a ratio of 0.25 MiB/s per provisioned IOPS. |
| vendor-gp3-untrue-1 | latency | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.01613 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |

| Candidate | Profile | Status | Leading | Pareto | Region | Compute | Storage | Topology | Run-rate USD/mo (known) | 36-mo TCO (known) | 60-mo TCO (known) | Unknown cost items | Weighted score | Failed constraints | Unverified constraints | Commitment dependency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cost-1.1.1 | cost | conditional | True | True | us-east-1 | 1 x m6i.4xlarge (reserved_3yr_all_upfront) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | single_az | 1,486.29 | 53,506.56 | 91,833.60 | 3 | 56.25 | - | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms, monthly budget (amortized) <= 1600 USD | fits the budget only with reserved_3yr_all_upfront (36-month commitment, 7968.00 USD upfront); priced on demand it would be 1825.60 USD (monthly run-rate, upfront fees amortized over their commitment), above the 1600 USD budget: financial approval of the commitment is required |
| performance-1.2.2 | performance | infeasible | False | False | us-east-1 | 1 x c6i.8xlarge (reserved_3yr_no_upfront) | 1 x gp3 8192 GiB, 9000 IOPS, 375 MiB/s | single_az | 1,722.05 | 61,993.71 | 103,322.85 | 3 | 82.00 | monthly budget (amortized) <= 1600 USD | RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |
| balanced-resilience-1 | balanced-resilience | infeasible | False | False | us-east-1 | 1 x m6i.4xlarge (on_demand) | 1 x gp3 8192 GiB, 6000 IOPS, 250 MiB/s | multi_az | 3,061.60 | 110,217.60 | 183,696.00 | 4 | 51.14 | monthly budget (amortized) <= 1600 USD | instance_ebs_throughput >= 250 MiB/s, RTO <= 4 hours, availability >= 99.9%, latency <= 20 ms | - |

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

| Conflict | Parameter | Claimed | Claim source | Authoritative | Evidence | Severity | Resolution | Claim text |
|---|---|---|---|---|---|---|---|---|
| conflict-1 | gp3.baseline_iops | 16000 IOPS | vendor-claim:v1 | 3000 IOPS | aws-gp3-iops-1 | high | authoritative_source_preferred | Our managed storage tier delivers 16,000 IOPS baseline on gp3 at no extra charge. |
| conflict-2 | gp3.baseline_throughput_mib_s | 1000 MiB/s | vendor-claim:v2 | 125 MiB/s | aws-gp3-throughput-1 | high | authoritative_source_preferred | Throughput of 1,000 MiB/s is included as baseline. |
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
| v1 | DRAFT | 6000 | 250 | 1600 | cost-1.1.1 | 1,486.29 | 0 |

| Requirement | Value |
|---|---|
| workload_id | synthetic-storage-migration |
| allowed_regions | us-east-1 |
| cpu_vcpu | 16 vcpu |
| ram_gib | 64 GiB |
| gpu_count | - |
| gpu_vram_gib | - |
| gpu_memory_scope | - |
| gpu_model_sharding_supported | - |
| storage_type | gp3 |
| storage_gib | 8192 GiB |
| iops | 6000 IOPS |
| throughput_mib_s | 250 MiB/s |
| network_traffic_gib_per_month | 2000 GiB |
| latency_ms | 20 ms |
| availability_percent | 99.9 percent |
| rto_hours | 4 hours |
| rpo_hours | 1 hours |
| data_sovereignty | US |
| budget_usd | 1600 |
| budget_period | monthly |
| budget_cost_view | amortized |
| upfront_cash_limit_usd | - |
| currency | USD |
| term_months | 36 |
| hard_constraints | US data residency, RTO <= 4 hours, RPO <= 1 hour |
| preferences | SYNTHETIC workload for R3 verification (storage fixture without the declared missing input); not customer data |
| missing_inputs | - |

| Check | Passed | Detail |
|---|---|---|
| memo_present | True | memo assembled from the run state |
| run_finished | True | run status awaiting_human |
| not_escalated | True | no escalation |
| citations_accepted | True | all memo citations were accepted by the Evidence Researcher |
| no_quarantined_citations | True | no quarantined passage cited |
| conflicts_resolved | True | every source conflict resolved by an authoritative source |
| figures_match_financial_records | True | memo figures equal the Financial Analyst's records |
| leading_candidate_viable | True | leading candidate cost-1.1.1 is viable |
| independent_review_passed | True | the independent reviewer approved this memo revision as a draft |
| human_approval_for_this_version | False | no human decision recorded |
