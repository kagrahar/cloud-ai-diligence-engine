# M8 Release Evidence

## Actual offline evidence

- Dataset: 18 labeled synthetic cases
- Splits: 5 tuning, 13 holdout
- Prompt-only status accuracy: 1.0 on synthetic labels
- Single-agent status accuracy: 1.0 on synthetic labels
- Multi-agent status accuracy: 1.0 on synthetic labels
- Synthetic conflict recall/precision: 1.0
- Synthetic escalation recall: 1.0
- Unauthorized actions: 0 in deterministic offline run
- TCO variance: not measured against a live or independent run
- Claim groundedness: not measured

## Release gate

The gate is blocked by:

1. Missing live groundedness/Ragas and citation audit
2. Missing independent TCO measurement in each mode

## Unresolved production gates

- Independent manual architecture review baseline
- Configured live model/eval suite
- Real retrieval recall and holdout variability
- Docker/setup and final presentation artifacts
