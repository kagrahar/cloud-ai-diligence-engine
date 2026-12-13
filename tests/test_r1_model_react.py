"""R1 model-driven ReAct tests.

These use an OFFLINE scripted model (``mode="offline"``) that returns predefined decisions,
so they verify engine behaviour (validation, observation feedback, evidence grounding),
not model quality. Live model behaviour is captured separately under docs/remediation/.
"""

import json
from decimal import Decimal

import pytest

from diligence.application.model_react import R1_ACTION_SCHEMA
from diligence.application.react import ExecutionLimits, ReActEngine
from diligence.infrastructure.fixtures import initial_state, load_workload_file, state_for_requirements
from diligence.infrastructure.model_adapters import ModelExecution
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"
LIMITS = ExecutionLimits(max_steps=8, max_tool_calls=6, max_invalid_decisions=2)


class ScriptedDecisions:
    """Offline test double: returns predefined JSON decisions and records every prompt."""

    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.prompts: list[str] = []
        self.schemas: list = []

    def complete(self, prompt, response_schema=None):
        self.prompts.append(prompt)
        self.schemas.append(response_schema)
        decision = next(self.decisions)
        return ModelExecution(
            mode="offline", provider="test", model="scripted-decisions", status="success",
            response=decision if isinstance(decision, str) else json.dumps(decision), latency_ms=1,
            prompt_tokens=10, completion_tokens=5,
        )


def act(action, summary="test decision", **arguments):
    return {"decision_summary": summary, "action": action, "arguments": arguments}


@pytest.fixture(scope="module")
def retriever():
    return Checkpoint31Retriever(CORPUS)


def run(tmp_path, retriever, state, decisions, evidence_removed=(), limits=LIMITS):
    adapter = ScriptedDecisions(decisions)
    engine = ReActEngine(SQLiteStore(tmp_path / "r1.sqlite3"))
    result = engine.run_model_driven(state, retriever, adapter, limits, evidence_removed=evidence_removed)
    return result, adapter, engine


GROUNDED_FINISH = act("finish", status="conditional",
                      final_response="Provision 3000 additional IOPS and 125 MiB/s above the gp3 baseline.",
                      cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"])


def test_observations_feed_back_into_the_next_model_prompt(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        GROUNDED_FINISH,
    ])

    assert result.status == "ready_with_open_issues"  # storage fixture declares approved_evidence_snapshot missing
    # Precondition-based masking: finish unavailable before sizing; calculate_sizing single-use.
    enums = [schema["properties"]["action"]["enum"] for schema in adapter.schemas]
    assert enums[0] == ["retrieve_evidence", "calculate_sizing", "escalate"]
    assert enums[2] == ["retrieve_evidence", "escalate", "finish"]
    assert set(enums[0]) | set(enums[2]) == set(R1_ACTION_SCHEMA["properties"]["action"]["enum"])
    assert "- finish:" not in adapter.prompts[0] and "- finish:" in adapter.prompts[2]
    # First prompt carries the workload but no observations.
    assert '"workload_id": "storage-aws-migration"' in adapter.prompts[0]
    assert "(none yet)" in adapter.prompts[0]
    # Second prompt contains retrieved excerpt text and rejection reasons, not just IDs.
    assert "baseline IOPS performance of 3,000 IOPS" in adapter.prompts[1]
    assert "REJECTED vendor-gp3-untrue-1" in adapter.prompts[1]
    # Third prompt contains the deterministic sizing observation the model must read to finish.
    assert '"additional_iops": 3000' in adapter.prompts[2]
    assert "CALCULATION_READY" not in "".join(adapter.prompts)
    assert "choose calculate_sizing now" not in "".join(adapter.prompts)


def test_finish_is_model_authored_and_captured(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops="6000", required_throughput_mib_s=250.0),
        GROUNDED_FINISH,
    ])

    assert len(adapter.prompts) == 3, "engine must not auto-finish after calculation"
    finish = result.trace[-1]
    assert finish.action == "finish"
    assert finish.result["final_response"].startswith("Provision 3000 additional IOPS")
    assert finish.result["citation_covers_sizing_evidence"] is True
    assert finish.result["sizing"]["iops_evidence_id"] == "aws-gp3-iops-1"
    assert result.state.status == "ready_for_human"
    assert result.state.budget_counters["model_calls"] == 3
    assert result.state.budget_counters["tool_calls"] == 2
    assert result.state.budget_counters["model_tokens"] == 45


def test_model_written_query_is_executed_verbatim(tmp_path, retriever):
    query = "how much io is included in the price of a general purpose volume"
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query=query, sku="gp3"),
        act("escalate", reason="stop after one retrieval"),
    ])
    retrieval = next(event for event in result.trace if event.action == "retrieve_evidence")
    assert retrieval.arguments["query"] == query
    assert result.status == "escalated"


def test_unauthorized_action_pauses_without_tool_execution(tmp_path, retriever):
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("shell", command="aws ec2 run-instances"),
    ])
    actions = [event.action for event in result.trace]
    assert result.status == "paused"
    assert actions[-1] == "unauthorized_action"
    assert "retrieve_evidence" not in actions


def test_invalid_arguments_get_feedback_then_bounded_pause(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("calculate_sizing", sku="gp3", required_iops=600000, required_throughput_mib_s=250),
        act("finish", status="conditional", final_response="done", cited_evidence_ids=["x"]),
        act("retrieve_evidence", query="", sku="gp3"),
    ])
    assert "YOUR DECISION WAS REJECTED: required_iops" in adapter.prompts[1]
    assert "finish requires a successful calculate_sizing" in adapter.prompts[2]
    assert result.status == "paused"
    assert result.trace[-1].action == "pause_invalid_decisions"


def test_fabricated_citation_is_rejected(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        act("finish", status="conditional", final_response="Grounded", cited_evidence_ids=["vendor-gp3-untrue-1"]),
        GROUNDED_FINISH,
    ])
    assert "cited IDs are not accepted evidence" in adapter.prompts[3]
    assert result.status == "ready_with_open_issues"  # storage fixture declares approved_evidence_snapshot missing


def test_fabricated_cost_and_untraceable_numbers_are_rejected(tmp_path, retriever):
    """Live qwen3:4b runs stated budget-derived dollar totals with no pricing tool; that must be blocked."""
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        act("finish", status="conditional", final_response="Total cost: $1,500.00 (within budget).",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
        act("finish", status="conditional", final_response="Provision 3000 IOPS; latency will be 7 ms.",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
        GROUNDED_FINISH,
    ])
    assert "states a monetary amount" in adapter.prompts[3]
    assert "numbers not found" in adapter.prompts[4] and ": 7" in adapter.prompts[4]
    assert result.trace[-1].action == "finish"


def test_unverified_compliance_claim_is_rejected_and_constraints_recorded(tmp_path, retriever):
    state = state_for_requirements(load_workload_file("data/workloads/synthetic-unseen-log-archive.json"))
    result, adapter, _ = run(tmp_path, retriever, state, [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=2500, required_throughput_mib_s=100),
        act("finish", status="conditional",
            final_response="The workload is approved for deployment and satisfies EU data residency.",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
        act("finish", status="conditional",
            final_response="2500 IOPS and 100 MiB/s are within the gp3 baseline. EU data residency and RPO are not verified.",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
    ])
    assert "never approves deployments" in adapter.prompts[3]
    assert "constraints no tool verified" in adapter.prompts[3]
    finish = result.trace[-1]
    assert finish.action == "finish" and result.status == "ready"
    assert finish.result["unverified_constraints"] == ["EU data residency", "RPO <= 12 hours"]


def test_unresolved_missing_inputs_are_reported_as_open_issues(tmp_path, retriever):
    state = initial_state("regional-dr")
    result, adapter, _ = run(tmp_path, retriever, state, [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=10000, required_throughput_mib_s=300),
        act("finish", status="conditional", final_response="gp3 meets 10000 IOPS; region conflict owner is open.",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
    ])
    assert result.status == "ready_with_open_issues"
    assert result.trace[-1].result["open_issues"] == ["region conflict owner"]
    assert result.state.status == "ready_for_human"
    assert "missing_inputs" in adapter.prompts[0]


def test_duplicate_retrieval_is_rejected_not_reexecuted(tmp_path, retriever):
    step = act("retrieve_evidence", query="gp3 baseline", sku="gp3")
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), [step, step, act("escalate", reason="x")])
    assert [event.action for event in result.trace].count("retrieve_evidence") == 1
    assert result.state.budget_counters["tool_calls"] == 1


def test_evidence_accumulates_across_retrievals(tmp_path, retriever):
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 baseline IOPS performance included with the price of storage", sku="gp3"),
        act("retrieve_evidence", query="gp3 volume size range", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        GROUNDED_FINISH,
    ])
    assert result.status == "ready_with_open_issues"  # storage fixture declares approved_evidence_snapshot missing


def test_sku_conflicting_with_declared_storage_type_is_rejected(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="io2 performance", sku="io2"),
        act("escalate", reason="x"),
    ])
    assert "declares storage_type 'gp3'" in adapter.prompts[1]


def test_model_selects_sku_when_workload_declares_none(tmp_path, retriever):
    state = initial_state("gpu")
    assert state.requirements.storage_type is None
    result, _, _ = run(tmp_path, retriever, state, [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=20000, required_throughput_mib_s=500),
        act("finish", status="conditional", final_response="gp3 with added performance",
            cited_evidence_ids=["aws-gp3-iops-1", "aws-gp3-throughput-1"]),
    ])
    assert result.status == "ready"
    assert result.trace[-1].result["sizing"]["additional_iops"] == 17000
    assert any("selected by the model" in note for note in result.trace[-1].result["assumptions"])


def test_unsupported_sizing_sku_is_rejected(tmp_path, retriever):
    result, adapter, _ = run(tmp_path, retriever, initial_state("gpu"), [
        act("calculate_sizing", sku="io2", required_iops=20000, required_throughput_mib_s=500),
        act("escalate", reason="no io2 sizing tool"),
    ])
    assert "no deterministic sizing tool exists for sku 'io2'" in adapter.prompts[1]
    assert result.status == "escalated"


def test_model_unavailable_pauses(tmp_path, retriever):
    class Blocked:
        def complete(self, prompt, response_schema=None):
            return ModelExecution(mode="live", provider="ollama", model="qwen3.5:9b",
                                  response="", status="blocked:model_not_found", latency_ms=0)

    result = ReActEngine(SQLiteStore(tmp_path / "b.sqlite3")).run_model_driven(
        initial_state("storage"), retriever, Blocked(), LIMITS)
    assert result.status == "paused"
    assert result.trace[-1].action == "model_blocked"


def test_step_budget_exhaustion_emits_pause_event(tmp_path, retriever):
    decisions = [act("retrieve_evidence", query=f"gp3 query {index}", sku="gp3") for index in range(3)]
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), decisions,
                       limits=ExecutionLimits(max_steps=3, max_tool_calls=10))
    assert result.trace[-1].action == "pause_budget"
    assert result.trace[-1].arguments["limit"] == "max_steps"


def test_trace_persists_to_sqlite(tmp_path, retriever):
    result, _, engine = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 included baseline", sku="gp3"),
        act("escalate", reason="persist check"),
    ])
    reloaded = engine.store.load_state(result.state.case_id)
    assert reloaded.status == "paused"
    assert reloaded.case_version == "r1-v1"


def test_unseen_workload_below_baseline_needs_no_additional_performance(tmp_path, retriever):
    state = state_for_requirements(load_workload_file("data/workloads/synthetic-unseen-log-archive.json"))
    result, _, _ = run(tmp_path, retriever, state, [
        act("retrieve_evidence", query="gp3 included baseline IOPS and throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=2500, required_throughput_mib_s=100),
        GROUNDED_FINISH,
    ])
    sizing = result.trace[-1].result["sizing"]
    assert (sizing["additional_iops"], sizing["additional_throughput_mib_s"]) == (0, 0)


def test_modified_workload_changes_calculation(tmp_path, retriever):
    state = initial_state("storage")
    state = state.model_copy(update={"requirements": state.requirements.model_copy(update={
        "iops": state.requirements.iops.model_copy(update={"value": Decimal("8000")}),
        "throughput_mib_s": state.requirements.throughput_mib_s.model_copy(update={"value": Decimal("400")}),
    })})
    result, _, _ = run(tmp_path, retriever, state, [
        act("retrieve_evidence", query="gp3 baseline performance", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=8000, required_throughput_mib_s=400),
        GROUNDED_FINISH,
    ])
    sizing = result.trace[-1].result["sizing"]
    assert (sizing["additional_iops"], sizing["additional_throughput_mib_s"]) == (5000, 275)


def test_secondary_authoritative_source_still_supports_sizing(tmp_path, retriever):
    """Removing the primary passages is not missing evidence if another Tier-1 AWS page states the baseline."""
    result, _, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 3,000 IOPS free 125 MiB/s free migration cost", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        act("finish", status="conditional", final_response="Grounded in migration guidance",
            cited_evidence_ids=["aws-gp3-migration-cost-1"]),
    ], evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1"))
    sizing = result.trace[-1].result["sizing"]
    assert sizing["iops_evidence_id"] == "aws-gp3-migration-cost-1"
    assert sizing["additional_iops"] == 3000


def test_missing_authoritative_evidence_blocks_sizing_and_model_escalates(tmp_path, retriever):
    removed = ("aws-gp3-iops-1", "aws-gp3-throughput-1", "aws-gp3-migration-cost-1")
    result, adapter, _ = run(tmp_path, retriever, initial_state("storage"), [
        act("retrieve_evidence", query="gp3 baseline IOPS throughput", sku="gp3"),
        act("calculate_sizing", sku="gp3", required_iops=6000, required_throughput_mib_s=250),
        act("escalate", reason="baseline evidence unavailable", missing_evidence=["baseline_iops", "baseline_throughput"]),
    ], evidence_removed=removed)
    blocked = next(event for event in result.trace if event.action == "calculate_sizing")
    assert blocked.result["status"] == "missing_evidence"
    assert "calculate_sizing -> BLOCKED (missing_evidence)" in adapter.prompts[2]
    assert result.status == "escalated"
    assert result.state.status == "paused"
