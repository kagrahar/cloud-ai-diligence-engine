# Checkpoint 3.1 - RAG Implementation Verification

Status: **Retrieval subsystem complete; live LLM agent integration unverified**. Live-source verification and actual ReAct retrieval/calculation integration are verified. Live LLM execution is blocked by missing credentials/provider configuration.

## Grading Criteria Matrix

| Requirement | Classification | Evidence |
|---|---|---|
| Retrieval is required and architecturally justified | PASS | `src/diligence/retrieval/checkpoint31.py`; retrieval-disabled trace abstains instead of approving sizing |
| Semantic retrieval integrated with external data | PASS | Live AWS passages, `all-MiniLM-L6-v2` dense embeddings, cosine similarity, BM25 and RRF in checkpoint module |
| Retrieval and calculation integrated into existing ReAct agent | PARTIAL | `ReActEngine.run_checkpoint31` invokes retrieval/calculation; live LLM generation has no configured credentials |
| Retrieval changes/grounds output | PASS | `retrieval-comparison.json`: retrieval OFF `human_review`; retrieval ON `conditional` with 3000/125 additional units and citations |
| Retrieval design choices demonstrated | PASS | 5 dense + 5 BM25, RRF, final 5, heading/source metadata, sentence-transformer model, exact passages |
| Retrieval failure mode with mitigation | PASS | Evidence-removal and missing-evidence tests abstain or require human review; wrong-SKU and Tier 3 claims are rejected |

## Primary Scenario

Workload:

- Storage: gp3
- Required sustained IOPS: 6,000
- Required throughput: 250 MiB/s
- Unsupported vendor assumption: all required performance is included in baseline storage price

Actual authoritative AWS evidence:

- Primary page: https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html
- Migration page: https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html
- Alternative class page: https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html

Live refresh verification: all three allowlisted URLs verified on 2026-12-12.

Retrieved verified values:

- Baseline gp3 IOPS: 3,000, included with storage price
- Baseline gp3 throughput: 125 MiB/s, included with storage price
- Additional IOPS: 6,000 - 3,000 = 3,000
- Additional throughput: 250 - 125 = 125 MiB/s

The result remains conditional on EC2 instance EBS bandwidth, volume limits, applicable pricing and configuration feasibility.

## Retrieval OFF versus ON

- OFF: `human_review`; no ranked passages and no sizing approval.
- ON: `conditional`; Tier 1 AWS passages are passed, Tier 3 vendor claim is rejected, and deterministic sizing produces 3,000 additional IOPS and 125 additional MiB/s.
- Evidence removal: removing `aws-gp3-iops-1` and `aws-gp3-throughput-1` causes `human_review`, even though the secondary migration passage remains.

## Retrieval Metrics

- Embedding model: `all-MiniLM-L6-v2`
- Metric: cosine similarity for dense channel
- Dense and BM25 initial limits: 5 each
- Final passed limit: 5
- Fusion: reciprocal rank fusion
- Labeled recall@5: 1.0 on the three-case local dataset
- Citation support: 1.0 on the three labeled queries where an authoritative AWS URL and content hash were required

The recall value is measured for the small labeled offline dataset. It is not the capstone's proposed final 95%/90% evaluation target.

## Source Tiers

- Tier 1: AWS documentation pages
- Tier 2: none in this demonstration
- Tier 3: synthetic vendor claim, rejected for material establishment

Similarity scores are not interpreted as calibrated source reliability.
