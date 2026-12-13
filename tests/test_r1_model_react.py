from diligence.application.react import ExecutionLimits, ReActEngine
from diligence.infrastructure.fixtures import initial_state
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


class FakeModelAdapter:
    def __init__(self, responses):
        self.responses = iter(responses)

    def complete(self, prompt):
        from diligence.infrastructure.model_adapters import ModelExecution

        return ModelExecution(
            mode="offline",
            provider="test",
            model="fake-r1",
            response=next(self.responses),
            status="success",
            latency_ms=1,
        )


def test_model_driven_react_generates_retrieval_query_and_calculation(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "r1.sqlite3"))
    state = initial_state("storage")
    adapter = FakeModelAdapter([
        '{"action":"retrieve_evidence","arguments":{"query":"gp3 baseline included IOPS throughput","sku":"gp3"},"decision_summary":"Evidence is needed for the gp3 baselines"}',
        '{"action":"calculate_sizing","arguments":{"required_iops":6000,"required_throughput_mib_s":250,"sku":"gp3"},"decision_summary":"Use validated gp3 baselines"}',
        '{"action":"finish","arguments":{"status":"conditional"},"decision_summary":"Sizing is grounded and conditional"}',
    ])

    result = engine.run_model_driven(
        state,
        retriever=Checkpoint31Retriever(CORPUS),
        model_adapter=adapter,
        limits=ExecutionLimits(max_steps=6, max_tool_calls=6),
    )

    actions = [event.action for event in result.trace]
    assert "retrieve_evidence" in actions
    assert actions.index("retrieve_evidence") < actions.index("calculate_sizing")


def test_model_driven_react_rejects_invalid_action(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "r1-invalid.sqlite3"))
    adapter = FakeModelAdapter([
        '{"action":"shell","arguments":{"command":"provision"},"decision_summary":"Attempted prohibited action"}',
    ])

    result = engine.run_model_driven(
        initial_state("storage"),
        retriever=Checkpoint31Retriever(CORPUS),
        model_adapter=adapter,
        limits=ExecutionLimits(max_steps=3, max_tool_calls=3),
    )

    assert result.status == "paused"
