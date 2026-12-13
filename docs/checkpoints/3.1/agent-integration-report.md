# Checkpoint 3.1 Agent Integration Report

## Completion classification

- Retrieval subsystem: COMPLETE
- Live-source verification: COMPLETE
- ReAct tool integration: COMPLETE for the existing `ReActEngine`
- Live LLM execution: UNVERIFIED

Live model execution is blocked because no `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` and no live provider SDK are configured in the workspace. The report does not fabricate model responses or traces.

## Actual integration

The existing `ReActEngine.run_checkpoint31` now:

1. Observes the gp3 workload.
2. Calls `checkpoint31_retrieval` when retrieval is enabled.
3. Applies exact SKU, source tier and verification controls.
4. Derives baseline IOPS and throughput from accepted evidence chunks.
5. Calls `checkpoint31_calculation` only after both parameters are present.
6. References IOPS and throughput evidence IDs in calculation arguments.
7. Escalates to paused/human-review when evidence is disabled or removed.

## Actual OFF/ON/removal results

| Execution | Agent status | Calculation | Model mode |
|---|---|---|---|
| Retrieval OFF | paused | not invoked | offline scripted by default |
| Retrieval ON | ready_for_human | 3000 IOPS and 125 MiB/s additional | offline scripted by default |
| Evidence removed | paused/human review | not invoked | offline scripted by default |

## Provider abstraction

`ConfiguredModelAdapter` supports:

- `DILIGENCE_MODEL=scripted`: deterministic offline execution
- `DILIGENCE_MODEL=openai` with `OPENAI_API_KEY`
- `DILIGENCE_MODEL=anthropic` with `ANTHROPIC_API_KEY`

Missing credentials return an explicit blocked status. Live latency and model output can be recorded only after credentials are supplied.

## Source of calculations

The calculation is no longer based on constants in the ReAct method. `derive_gp3_baselines` extracts values and units from accepted evidence text and returns evidence IDs and source URLs. The ReAct trace records both baseline values and their evidence IDs.

## Citation and conflict separation

Citation integrity checks ensure a citation resolves to an evidence record and that passed chunks have AWS URLs and 64-character content hashes. Factual conflict detection compares vendor and authoritative parameter values and emits structured discrepancies. Source authority rejection does not automatically become a factual contradiction.
