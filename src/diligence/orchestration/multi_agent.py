from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from diligence.agents.mcp_evidence import evidence_lookup
from diligence.agents.roles import (
    ArchitectureSpecialist,
    EvidenceResearcher,
    FinancialAnalyst,
    IndependentReviewer,
    Supervisor,
)


PROFILES = ("cost", "performance", "balanced-resilience")


class GraphState(TypedDict, total=False):
    case_id: str
    workload_id: str
    seed_error: bool
    persistent_error: bool
    revision_count: int
    fanout_count: int
    fanin_count: int
    candidate_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    memo: str
    events: list[dict[str, Any]]
    status: str
    human_decision: str | None


@dataclass(frozen=True)
class GraphEvent:
    event_id: str
    stage: str
    rationale: str
    result: str


@dataclass(frozen=True)
class GraphResult:
    status: str
    revision_count: int
    fanout_count: int
    fanin_count: int
    candidate_ids: tuple[str, ...]
    events: tuple[GraphEvent, ...]
    human_decision: str | None


def _event(case_id: str, stage: str, rationale: str, result: str, revision: int = 0) -> GraphEvent:
    return GraphEvent(
        event_id=f"{case_id}:{stage}:{revision}",
        stage=stage,
        rationale=rationale,
        result=result,
    )


def _append_event(state: GraphState, event: GraphEvent) -> None:
    events = list(state.get("events", []))
    if not any(existing["event_id"] == event.event_id for existing in events):
        events.append({
            "event_id": event.event_id,
            "stage": event.stage,
            "rationale": event.rationale,
            "result": event.result,
        })
    state["events"] = events


class MultiAgentGraph:
    def __init__(self) -> None:
        self.roles = (
            Supervisor(),
            EvidenceResearcher(),
            ArchitectureSpecialist(),
            FinancialAnalyst(),
            IndependentReviewer(),
        )

    def run(
        self,
        case_id: str,
        workload_id: str,
        seed_error: bool = False,
        persistent_error: bool = False,
    ) -> GraphResult:
        graph = StateGraph(GraphState)

        graph.add_node("supervisor", self._supervisor)
        graph.add_node("evidence_acquisition", self._evidence_acquisition)
        graph.add_node("architecture_fanout", self._architecture_fanout)
        graph.add_node("architecture_fanin", self._architecture_fanin)
        graph.add_node("memo", self._memo)
        graph.add_node("independent_review", self._independent_review)
        graph.add_node("human_gate", self._human_gate)

        graph.set_entry_point("supervisor")
        graph.add_edge("supervisor", "evidence_acquisition")
        graph.add_edge("evidence_acquisition", "architecture_fanout")
        graph.add_edge("architecture_fanout", "architecture_fanin")
        graph.add_edge("architecture_fanin", "memo")
        graph.add_edge("memo", "independent_review")

        def route_after_review(state: GraphState) -> str:
            if state.get("status") == "escalated":
                return END
            return "human_gate"

        graph.add_conditional_edges("independent_review", route_after_review)
        graph.add_edge("human_gate", END)

        compiled = graph.compile()
        initial: GraphState = {
            "case_id": case_id,
            "workload_id": workload_id,
            "seed_error": seed_error,
            "persistent_error": persistent_error,
            "revision_count": 0,
            "fanout_count": 0,
            "fanin_count": 0,
            "candidate_ids": (),
            "evidence_ids": (),
            "memo": "",
            "events": [],
            "status": "draft",
            "human_decision": None,
        }
        final = compiled.invoke(initial)

        event_objects = tuple(
            GraphEvent(
                event_id=item["event_id"],
                stage=item["stage"],
                rationale=item["rationale"],
                result=item["result"],
            )
            for item in final["events"]
        )
        return GraphResult(
            status=final["status"],
            revision_count=int(final["revision_count"]),
            fanout_count=int(final["fanout_count"]),
            fanin_count=int(final["fanin_count"]),
            candidate_ids=tuple(final["candidate_ids"]),
            events=event_objects,
            human_decision=final["human_decision"],
        )

    def _supervisor(self, state: GraphState) -> GraphState:
        _append_event(
            state,
            _event(
                state["case_id"],
                "supervisor",
                "Plan delegation and enforce M5 execution budget",
                "delegated",
            ),
        )
        return state

    def _evidence_acquisition(self, state: GraphState) -> GraphState:
        lookup = evidence_lookup(
            query=f"{state['workload_id']} architecture evidence",
            sku="gp3",
        )
        state["evidence_ids"] = lookup.evidence_ids
        _append_event(
            state,
            _event(
                state["case_id"],
                "evidence_acquisition",
                "Evidence researcher performs scoped synthetic MCP lookup",
                lookup.status,
            ),
        )
        return state

    def _architecture_fanout(self, state: GraphState) -> GraphState:
        def generate(profile: str) -> str:
            return f"candidate-{state['case_id']}-{profile}"

        with ThreadPoolExecutor(max_workers=len(PROFILES)) as executor:
            candidate_ids = tuple(executor.map(generate, PROFILES))
        state["candidate_ids"] = candidate_ids
        state["fanout_count"] = len(candidate_ids)
        _append_event(
            state,
            _event(
                state["case_id"],
                "architecture_fanout",
                "Generate one architecture candidate per objective profile",
                f"{len(candidate_ids)} candidates",
            ),
        )
        return state

    def _architecture_fanin(self, state: GraphState) -> GraphState:
        state["fanin_count"] = 1
        _append_event(
            state,
            _event(
                state["case_id"],
                "architecture_fanin",
                "Financial analyst joins and validates candidate outputs",
                f"1 fan-in batch, evidence={len(state['evidence_ids'])}",
            ),
        )
        return state

    def _memo(self, state: GraphState) -> GraphState:
        state["memo"] = (
            f"Due diligence draft for {state['workload_id']}; "
            f"candidates={','.join(state['candidate_ids'])}; "
            "no human approval has been granted"
        )
        _append_event(
            state,
            _event(
                state["case_id"],
                "memo",
                "Supervisor assembles a draft memo without approval authority",
                "draft assembled",
            ),
        )
        return state

    def _independent_review(self, state: GraphState) -> GraphState:
        revision_count = int(state["revision_count"])
        first_event = _event(
            state["case_id"],
            "independent_review",
            "Independent reviewer checks evidence, calculations, and memo",
            "revision requested: seeded calculation discrepancy" if state["seed_error"] else "approved draft",
        )
        _append_event(state, first_event)

        if state["seed_error"]:
            revision_count = revision_count + 1
            state["revision_count"] = revision_count
            state["memo"] = state["memo"] + "; revision=1; discrepancy reconciled"

            if not state["persistent_error"]:
                second_event = _event(
                    state["case_id"],
                    "independent_review",
                    "Independent reviewer rechecks the targeted revision",
                    "approved draft after revision",
                    revision=revision_count,
                )
                _append_event(state, second_event)
            else:
                revision_count = revision_count + 1
                state["revision_count"] = revision_count
                second_event = _event(
                    state["case_id"],
                    "independent_review",
                    "Independent reviewer exhausts the targeted revision budget",
                    "escalated: persistent discrepancy",
                    revision=revision_count,
                )
                _append_event(state, second_event)
                state["status"] = "escalated"
        else:
            state["revision_count"] = revision_count

        return state

    def _human_gate(self, state: GraphState) -> GraphState:
        _append_event(
            state,
            _event(
                state["case_id"],
                "human_gate",
                "Pause for authorized human approval; no approval is inferred",
                "waiting",
            ),
        )
        state["status"] = "ready_for_human"
        state["human_decision"] = None
        return state
