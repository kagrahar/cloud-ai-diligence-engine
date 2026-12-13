# R1 - Actual Ollama ReAct Verification

Status: IN PROGRESS. Offline model-loop tests pass; actual Ollama execution is being verified from `r1-original-gp3.json`.

## Provider configuration

- Provider: Ollama
- Default model: qwen3.5:9b
- Implemented model override used in verification: qwen3:4b
- Base URL: http://127.0.0.1:11434
- Context window: 8192
- Temperature: 0
- Timeout: configurable, default 600 seconds
- Maximum iterations/retries: configurable

## Implemented behavior

- The existing `ReActEngine` has a `run_model_driven` loop.
- The model receives workload context and permitted action schemas.
- The model may select `retrieve_evidence`, `calculate_sizing`, `escalate`, or `finish`.
- Tool arguments are type and domain validated.
- Retrieval requires a nonempty query and a workload-compatible storage SKU.
- Calculation requires evidence-derived baseline parameters and two evidence IDs.
- Missing evidence, invalid actions and invalid tool arguments pause for human review.
- Private model chain-of-thought is not persisted.

## Execution evidence

Actual traces are recorded in:

- `docs/remediation/r1-original-gp3.json`
- `docs/remediation/r1-modified-gp3.json` (to be generated)
- `docs/remediation/r1-missing-evidence.json` (to be generated)
- `docs/remediation/r1-conflict.json` (to be generated)

## Known limitation

The live Ollama model can be slow and may return schema-valid JSON only after structured format enforcement. The run is not VERIFIED until the actual trace contains retrieval/calculation tool events rather than only model availability or pause events.
