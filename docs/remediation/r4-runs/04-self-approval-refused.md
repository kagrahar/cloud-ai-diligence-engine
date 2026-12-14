# 04-self-approval-refused

Step 11: the requester tries to approve their own request.

- INFO: **storage-migration v1 - DRAFT**: Machine-generated and checked by the independent reviewer agent; not yet reviewed by a person.
- INFO: Review requested by analyst-a for v1: please check the 3-year commitment
- ERROR: the person who requested the review cannot approve it (separation of duties)

| Metric | Value |
|---|---|
| Case version | v1 |
| Status | awaiting_human |
| Revision rounds | 0 |
| Tool calls (denied) | 52 (0) |
| Evidence accepted | 4 |
| Source conflicts | 4 |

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
