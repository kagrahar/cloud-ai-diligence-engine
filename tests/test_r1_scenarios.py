from decimal import Decimal

from diligence.application.react import ExecutionLimits, ReActEngine
from diligence.infrastructure.fixtures import initial_state
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.infrastructure.model_adapters import ModelExecution
from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


class SequenceAdapter:
    def __init__(self, responses):
        self.responses = iter(responses)

    def complete(self, prompt):
        return ModelExecution(
            mode="offline",
            provider="test",
            model="fake-r1",
            response=next(self.responses),
            status="success",
            latency_ms=1,
        )


def test_modified_gp3_workload_calculation_changes_with_requirements(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "modified.sqlite3"))
    state = initial_state("storage")
    state = state.model_copy(update={"requirements": state.requirements.model_copy(update={
        "iops": state.requirements.iops.model_copy(update={"value": Decimal("8000")}),
        "throughput_mib_s": state.requirements.throughput_mib_s.model_copy(update={"value": Decimal("400")}),
    })})
    adapter = SequenceAdapter([
        '{"action":"retrieve_evidence","arguments":{"query":"gp3 baseline performance for modified workload","sku":"gp3"},"decision_summary":"Need gp3 baselines"}',
        '{"action":"calculate_sizing","arguments":{"required_iops":8000,"required_throughput_mib_s":400,"sku":"gp3"},"decision_summary":"Calculate changed requirement"}',
        '{"action":"finish","arguments":{"status":"conditional"},"decision_summary":"Grounded result"}',
    ])

    result = engine.run_model_driven(state, Checkpoint31Retriever(CORPUS), adapter, ExecutionLimits(max_steps=6, max_tool_calls=6))
    calculation = next(event for event in result.trace if event.action == "calculate_sizing")

    assert calculation.result["additional_iops"] == 5000
    assert calculation.result["additional_throughput_mib_s"] == 275


def test_missing_authoritative_evidence_escalates(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "missing.sqlite3"))
    adapter = SequenceAdapter([
        '{"action":"retrieve_evidence","arguments":{"query":"gp3 baseline IOPS throughput","sku":"gp3"},"decision_summary":"Retrieve evidence"}',
        '{"action":"calculate_sizing","arguments":{"required_iops":6000,"required_throughput_mib_s":250,"sku":"gp3"},"decision_summary":"Attempt calculation"}',
    ])

    result = engine.run_model_driven(
        initial_state("storage"),
        Checkpoint31Retriever(CORPUS),
        adapter,
        ExecutionLimits(max_steps=6, max_tool_calls=6),
        evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1"),
    )

    assert result.status == "paused"
    assert any(event.action == "pause_missing_evidence" for event in result.trace)
