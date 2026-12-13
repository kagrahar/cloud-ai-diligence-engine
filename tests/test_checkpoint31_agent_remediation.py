from diligence.application.react import ExecutionLimits, ReActEngine
from diligence.infrastructure.fixtures import initial_state
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


def test_react_invokes_retrieval_before_calculation(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "agent.sqlite3"))
    result = engine.run_checkpoint31(
        initial_state("storage"),
        retriever=Checkpoint31Retriever(CORPUS),
        retrieval_enabled=True,
        limits=ExecutionLimits(),
    )

    actions = [event.action for event in result.trace]
    assert "checkpoint31_retrieval" in actions
    assert actions.index("checkpoint31_retrieval") < actions.index("checkpoint31_calculation")
    assert result.status == "ready"


def test_react_retrieval_disabled_blocks_calculation(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "agent.sqlite3"))
    result = engine.run_checkpoint31(
        initial_state("storage"),
        retriever=Checkpoint31Retriever(CORPUS),
        retrieval_enabled=False,
        limits=ExecutionLimits(),
    )

    assert result.status == "paused"
    assert "checkpoint31_calculation" not in [event.action for event in result.trace]


def test_react_evidence_removal_blocks_calculation(tmp_path):
    engine = ReActEngine(SQLiteStore(tmp_path / "agent.sqlite3"))
    result = engine.run_checkpoint31(
        initial_state("storage"),
        retriever=Checkpoint31Retriever(CORPUS),
        retrieval_enabled=True,
        evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1"),
        limits=ExecutionLimits(),
    )

    assert result.status == "paused"
    assert "checkpoint31_calculation" not in [event.action for event in result.trace]
