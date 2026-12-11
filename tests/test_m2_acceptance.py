from decimal import Decimal

import pytest

from diligence.infrastructure.fixtures import storage_workload
from diligence.tools.sizing import gp3_capacity_sizing
from diligence.tools.tco import MissingRateError, calculate_synthetic_tco


def test_gp3_storage_additional_units_match_m2_example():
    sizing = gp3_capacity_sizing(required_iops=6000, required_mib_s=250)
    assert sizing.additional_iops == Decimal("3000")
    assert sizing.additional_throughput_mib_s == Decimal("125")


def test_missing_rate_remains_unknown_not_zero():
    with pytest.raises(MissingRateError, match="compute_hourly"):
        calculate_synthetic_tco(
            workload=storage_workload(),
            rates={},
            usage={
                "storage_gib": Decimal("8192"),
                "compute_hours": Decimal("730"),
            },
        )


def test_independent_spreadsheet_reference_for_synthetic_storage():
    workload = storage_workload()
    result = calculate_synthetic_tco(
        workload=workload,
        rates={
            "gp3_storage_gib_month": Decimal("0.08"),
            "gp3_iops_unit_month": Decimal("0.005"),
            "gp3_throughput_mib_s_unit_month": Decimal("0.040"),
        },
        usage={"storage_gib": Decimal("8192")},
    )
    assert result.monthly_total == Decimal("675.36")
    assert result.yearly_total == Decimal("8104.32")


def test_react_trace_observation_changes_next_action(tmp_path):
    from diligence.application.react import ExecutionLimits, ReActEngine
    from diligence.infrastructure.fixtures import initial_state
    from diligence.infrastructure.sqlite_store import SQLiteStore

    store = SQLiteStore(tmp_path / "m2.sqlite3")
    state = initial_state("storage")
    result = ReActEngine(store).run(state, ExecutionLimits())

    assert [event.action for event in result.trace] == [
        "observe",
        "gp3_capacity_sizing",
        "observe",
        "synthetic_tco",
        "observe",
        "terminate",
    ]
    assert result.status == "ready"


def test_react_budget_pause_and_resume(tmp_path):
    from diligence.application.react import ExecutionLimits, ReActEngine
    from diligence.infrastructure.fixtures import initial_state
    from diligence.infrastructure.sqlite_store import SQLiteStore

    store = SQLiteStore(tmp_path / "m2.sqlite3")
    original = initial_state("storage")
    result = ReActEngine(store).run(
        original,
        ExecutionLimits(max_tool_calls=1, max_steps=1),
    )

    resumed = store.load_state(original.case_id)
    assert result.status == "paused"
    assert resumed.status == "paused"
    assert store.load_action_traces(original.case_id)


def test_react_timeout_pauses_before_tool_execution(tmp_path):
    from diligence.application.react import ExecutionLimits, ReActEngine
    from diligence.infrastructure.fixtures import initial_state
    from diligence.infrastructure.sqlite_store import SQLiteStore

    store = SQLiteStore(tmp_path / "m2.sqlite3")
    state = initial_state("storage")
    result = ReActEngine(store).run(state, ExecutionLimits(max_seconds=0))

    assert result.status == "paused"
    assert [event.action for event in result.trace] == ["observe", "pause_timeout"]
