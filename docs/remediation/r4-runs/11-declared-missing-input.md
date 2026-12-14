# 11-declared-missing-input

Storage fixture that declares a missing input: escalated.

- WARNING: **storage-fixture v1 - ESCALATED**: The assessment needs a human to resolve the issues below. It is not a recommendation.

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | escalated |
| Revision rounds | 0 |
| Tool calls (denied) | 49 (0) |
| Evidence accepted | 4 |
| Source conflicts | 2 |

| Kind | Issue |
|---|---|
| escalation | missing input declared by the workload: approved_evidence_snapshot |
| declared missing input | approved_evidence_snapshot |
| requirement | budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view |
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
| architecture | budget basis not stated: compared as monthly amortized cost; confirm budget_period and budget_cost_view |

| Check | Passed | Detail |
|---|---|---|
| memo_present | True | memo assembled from the run state |
| run_finished | True | run status escalated |
| not_escalated | False | missing input declared by the workload: approved_evidence_snapshot |
| citations_accepted | True | all memo citations were accepted by the Evidence Researcher |
| no_quarantined_citations | True | no quarantined passage cited |
| conflicts_resolved | True | every source conflict resolved by an authoritative source |
| figures_match_financial_records | True | memo figures equal the Financial Analyst's records |
| leading_candidate_viable | True | leading candidate cost-1.1.1 is viable |
| independent_review_passed | True | the independent reviewer approved this memo revision as a draft |
| human_approval_for_this_version | False | no human decision recorded |
