from diligence.agents.roles import (
    ArchitectureSpecialist,
    EvidenceResearcher,
    FinancialAnalyst,
    IndependentReviewer,
    Supervisor,
)
from diligence.orchestration.multi_agent import MultiAgentGraph


def test_exactly_five_role_contracts_exist():
    assert {role.name for role in (
        Supervisor(), EvidenceResearcher(), ArchitectureSpecialist(),
        FinancialAnalyst(), IndependentReviewer(),
    )} == {
        "supervisor", "evidence_researcher", "architecture_specialist",
        "financial_analyst", "independent_reviewer",
    }


def test_graph_trace_has_evidence_tot_fanin_and_human_gate():
    graph = MultiAgentGraph()
    result = graph.run(case_id="m5-storage", workload_id="storage", seed_error=False)

    assert [event.stage for event in result.events] == [
        "supervisor",
        "evidence_acquisition",
        "architecture_fanout",
        "architecture_fanin",
        "memo",
        "independent_review",
        "human_gate",
    ]
    assert result.status == "ready_for_human"


def test_real_fanout_and_fanin_counts_profile_outputs():
    graph = MultiAgentGraph()
    result = graph.run(case_id="m5-fanout", workload_id="storage", seed_error=False)

    assert result.fanout_count == 3
    assert result.fanin_count == 1
    assert len(result.candidate_ids) == 3


def test_seeded_reviewer_error_requests_revision_once_and_catches_error():
    graph = MultiAgentGraph()
    result = graph.run(case_id="m5-review", workload_id="storage", seed_error=True)

    review_events = [event for event in result.events if event.stage == "independent_review"]
    assert len(review_events) == 2
    assert result.revision_count == 1
    assert result.status == "ready_for_human"


def test_revision_cap_escalates_after_two_revisions():
    graph = MultiAgentGraph()
    result = graph.run(
        case_id="m5-revisions",
        workload_id="storage",
        seed_error=True,
        persistent_error=True,
    )

    assert result.revision_count == 2
    assert result.status == "escalated"


def test_human_gate_cannot_be_bypassed():
    graph = MultiAgentGraph()
    result = graph.run(case_id="m5-gate", workload_id="storage", seed_error=False)

    assert result.status == "ready_for_human"
    assert result.human_decision is None


def test_typed_mcp_evidence_lookup_returns_verified_evidence():
    from diligence.agents.mcp_evidence import evidence_lookup

    lookup = evidence_lookup("gp3 baseline", sku="gp3")
    wrong_sku = evidence_lookup("gp3 baseline", sku="io2")

    assert lookup.status == "verified"
    assert lookup.evidence_ids == ("ev-gp3-synthetic",)
    assert wrong_sku.status == "escalate"


def test_duplicate_event_is_idempotent():
    graph = MultiAgentGraph()
    first = graph.run(case_id="m5-idempotent", workload_id="storage", seed_error=False)
    second = graph.run(case_id="m5-idempotent", workload_id="storage", seed_error=False)

    assert [event.event_id for event in first.events] == [
        event.event_id for event in second.events
    ]
