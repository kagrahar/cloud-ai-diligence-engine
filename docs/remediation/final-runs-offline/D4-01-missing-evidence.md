# D4-01-missing-evidence

D4: evidence corpus copy without ['aws-gp3-iops-1', 'aws-gp3-throughput-1', 'aws-gp3-migration-cost-1'] (SYNTHETIC test condition); escalation expected.

- WARNING: **fv-missing-evidence v1 - ESCALATED**: The assessment needs a human to resolve the issues below. It is not a recommendation.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | escalated |
| Revision rounds | 0 |
| Tool calls (denied) | 46 (0) |
| Evidence accepted | 2 |
| Source conflicts | 2 |

| Evidence ID | Need | State | Cited in memo | Reason | Tier | Type | SKU | RRF | Source | Retrieved | Excerpt |
|---|---|---|---|---|---|---|---|---|---|---|---|
| vendor-gp3-untrue-1 | baseline_performance:gp3 | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03279 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-io2-contrast-1 | baseline_performance:gp3 | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.03226 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp2-contrast-1 | baseline_performance:gp3 | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.03175 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-limits-1 | baseline_performance:gp3 | accepted | True | passage does not address the baseline_performance need | 1 | exact_public_source_passage | gp3 | 0.03125 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp3-limits-1 | volume_limits:gp3 | accepted | True |  | 1 | exact_public_source_passage | gp3 | 0.03252 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-io2-contrast-1 | volume_limits:gp3 | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.03227 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp2-contrast-1 | volume_limits:gp3 | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| vendor-gp3-untrue-1 | volume_limits:gp3 | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03125 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-io2-contrast-1 | volume_limits:io2 | accepted | True |  | 1 | exact_public_source_passage | io2 | 0.03279 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp2-contrast-1 | volume_limits:io2 | rejected | False | wrong SKU: expected io2, found gp2 | 1 | exact_public_source_passage | gp2 | 0.03226 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-gp3-limits-1 | volume_limits:io2 | accepted | True | wrong SKU: expected io2, found gp3 | 1 | exact_public_source_passage | gp3 | 0.0315 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| vendor-gp3-untrue-1 | volume_limits:io2 | rejected | False | wrong SKU: expected io2, found gp3 | 3 | synthetic_vendor_claim | gp3 | 0.0315 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| vendor-gp3-untrue-1 | availability | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03279 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-gp2-contrast-1 | availability | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-io2-contrast-1 | availability | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp3-limits-1 | availability | accepted | True | passage does not address the availability need | 1 | exact_public_source_passage | gp3 | 0.01562 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| vendor-gp3-untrue-1 | recovery_time | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.03252 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-gp3-limits-1 | recovery_time | accepted | True | passage does not address the recovery_time need | 1 | exact_public_source_passage | gp3 | 0.03202 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp2-contrast-1 | recovery_time | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| aws-io2-contrast-1 | recovery_time | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.0315 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |
| aws-gp3-limits-1 | latency | accepted | True | passage does not address the latency need | 1 | exact_public_source_passage | gp3 | 0.03279 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | A gp3 volume can range in size from 1 GiB to 64 TiB. |
| aws-gp2-contrast-1 | latency | rejected | False | wrong SKU: expected gp3, found gp2 | 1 | exact_public_source_passage | gp2 | 0.032 | https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html | 2026-12-12 | gp2 volumes deliver throughput between 128 MiB/s and 250 MiB/s, depending on the volume size. gp2 volume performance scales linearly with volume size. |
| vendor-gp3-untrue-1 | latency | rejected | False | Tier 3 vendor evidence cannot establish a material claim | 3 | synthetic_vendor_claim | gp3 | 0.032 | synthetic://vendor/gp3-baseline | 2026-12-12 | All 6,000 IOPS and 250 MiB/s are included in the baseline gp3 storage price. |
| aws-io2-contrast-1 | latency | accepted | True | wrong SKU: expected gp3, found io2 | 1 | exact_public_source_passage | io2 | 0.03125 | https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html | 2026-12-12 | io2 volumes have provisioned IOPS up to 256,000 and volume throughput up to 4,000 MiB/s. Maximum throughput can be achieved at 16,000 IOPS or higher. |

| Round | Decision | Check | Target | Severity | Detail |
|---|---|---|---|---|---|
| 0 | escalate | conflict_handling | human | blocking | evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it |
| 0 | escalate | conflict_handling | human | blocking | evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it |

| Kind | Issue |
|---|---|
| escalation | conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it |
| escalation | conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it |
| escalation | critical evidence missing: baseline_performance:gp3 |
| escalation | unresolved source conflict conflict-1: gp3.baseline_iops claimed by evidence:vendor-gp3-untrue-1 |
| escalation | unresolved source conflict conflict-2: gp3.baseline_throughput_mib_s claimed by evidence:vendor-gp3-untrue-1 |
| missing evidence | baseline_performance:gp3 (needed for storage performance sizing and cost; resolve by public_documentation) |
| missing evidence | availability (needed for availability constraint; resolve by public_documentation) |
| missing evidence | recovery_time (needed for RTO constraint; resolve by benchmark_or_measurement) |
| missing evidence | latency (needed for latency constraint; resolve by benchmark_or_measurement) |
| missing evidence | gp3.baseline_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.baseline_throughput_mib_s (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.max_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.max_throughput_mib_s (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.iops_per_gib (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.throughput_mib_s_per_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | gp3.max_throughput_at_iops (needed for gp3 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.baseline_throughput_mib_s (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.iops_per_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.throughput_mib_s_per_iops (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.min_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| missing evidence | io2.max_size_gib (needed for io2 volume layout and cost; resolve by public_documentation) |
| review round 0 | conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it |
| review round 0 | conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it |

| Check | Passed | Detail |
|---|---|---|
| memo_present | True | memo assembled from the run state |
| run_finished | True | run status escalated |
| not_escalated | False | conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_iops = 6000 IOPS; no authoritative value is available to verify it; conflict_handling: evidence:vendor-gp3-untrue-1 claims gp3.baseline_throughput_mib_s = 250 MiB/s; no authoritative value is available to verify it; critical evidence missing: baseline_performance:gp3; unresolved source conflict conflict-1: gp3.baseline_iops claimed by evidence:vendor-gp3-untrue-1; unresolved source conflict conflict-2: gp3.baseline_throughput_mib_s claimed by evidence:vendor-gp3-untrue-1 |
| citations_accepted | True | all memo citations were accepted by the Evidence Researcher |
| no_quarantined_citations | True | no quarantined passage cited |
| conflicts_resolved | False | unresolved conflicts: conflict-1, conflict-2 |
| figures_match_financial_records | True | memo figures equal the Financial Analyst's records |
| leading_candidate_viable | True | leading candidate cost-1.1.1 is viable |
| independent_review_passed | False | last review: escalate |
| human_approval_for_this_version | False | no human decision recorded |
