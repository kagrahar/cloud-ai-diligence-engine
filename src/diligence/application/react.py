from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import time

from diligence.domain.schemas import AssessmentState, Candidate
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.tools.sizing import gp3_capacity_sizing
from diligence.tools.tco import calculate_synthetic_tco


@dataclass(frozen=True)
class ExecutionLimits:
    max_steps: int = 6
    max_tool_calls: int = 4
    max_seconds: int = 120
    max_invalid_decisions: int = 2
    # R6.1 (OI-20): attempts per retrieval call when the evidence service fails (1 = no retry).
    max_retrieval_attempts: int = 2


@dataclass(frozen=True)
class ActionTrace:
    action: str
    rationale: str
    arguments: dict
    result: dict
    source_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReActResult:
    state: AssessmentState
    trace: tuple[ActionTrace, ...]
    status: str


class ReActEngine:
    def __init__(self, store: SQLiteStore) -> None:
        self.store = store

    def run(self, state: AssessmentState, limits: ExecutionLimits) -> ReActResult:
        """OFFLINE scripted M2 baseline: fixed sizing then synthetic TCO. Not model-driven.

        Retained only as an explicitly labelled offline test mode; the R1 production path is
        ``run_model_driven``.
        """
        trace: list[ActionTrace] = []
        tool_calls = int(state.budget_counters.get("tool_calls", 0))
        step_count = 0
        deadline = time.monotonic() + limits.max_seconds

        trace.append(self._observe(state, "Initial workload requirements loaded"))
        self._persist_event(state.case_id, trace[-1])

        if limits.max_seconds <= 0:
            paused = state.model_copy(update={"status": "paused"})
            event = ActionTrace(
                action="pause_timeout",
                rationale="Execution deadline expired before tool dispatch",
                arguments={"max_seconds": limits.max_seconds},
                result={"status": "paused"},
            )
            trace.append(event)
            self._persist_event(state.case_id, event)
            self.store.save_state(paused)
            return ReActResult(paused, tuple(trace), "paused")

        if "gp3_capacity_sizing" not in state.plan:
            if tool_calls >= limits.max_tool_calls or step_count >= limits.max_steps:
                return self._pause_budget(state, trace)

            sizing = gp3_capacity_sizing(
                state.requirements.iops.value,
                state.requirements.throughput_mib_s.value,
            )
            tool_calls += 1
            step_count += 1
            sizing_result = {
                "additional_iops": str(sizing.additional_iops),
                "additional_throughput_mib_s": str(sizing.additional_throughput_mib_s),
            }
            event = ActionTrace(
                action="gp3_capacity_sizing",
                rationale="Observe storage demand beyond the synthetic gp3 baseline",
                arguments={
                    "required_iops": str(state.requirements.iops.value),
                    "required_mib_s": str(state.requirements.throughput_mib_s.value),
                },
                result=sizing_result,
                source_ids=("synthetic-gp3-baseline",),
            )
            trace.append(event)
            self._persist_event(state.case_id, event)

            state = state.model_copy(update={
                "plan": state.plan + ("gp3_capacity_sizing",),
                "budget_counters": {
                    **state.budget_counters,
                    "tool_calls": tool_calls,
                },
            })
            trace.append(self._observe(state, "Sizing observation changes next action to TCO"))
            self._persist_event(state.case_id, trace[-1])

            if time.monotonic() >= deadline:
                return self._pause_timeout(state, trace)
            if tool_calls >= limits.max_tool_calls:
                return self._pause_budget(state, trace)

        if "synthetic_tco" not in state.plan:
            if tool_calls >= limits.max_tool_calls or step_count >= limits.max_steps:
                return self._pause_budget(state, trace)

            tco = calculate_synthetic_tco(
                workload=state.requirements,
                rates={
                    "gp3_storage_gib_month": Decimal("0.08"),
                    "gp3_iops_unit_month": Decimal("0.005"),
                    "gp3_throughput_mib_s_unit_month": Decimal("0.040"),
                },
                usage={"storage_gib": state.requirements.storage_gib.value},
            )
            tool_calls += 1
            step_count += 1
            candidate = Candidate(
                candidate_id=f"candidate-{state.case_id}",
                objective_profile="cost",
                depth=0,
                topology="synthetic gp3 storage candidate",
                quantities={"storage_gib": int(state.requirements.storage_gib.value)},
                evidence_ids=("synthetic-gp3-baseline",),
                assumptions=("Synthetic pricing fixture; not a live quote",),
                tco=tco,
                status="pending",
            )
            event = ActionTrace(
                action="synthetic_tco",
                rationale="Calculate a deterministic monthly and yearly synthetic TCO",
                arguments={"pricing_fixture": "data/pricing/synthetic-aws-rates.json"},
                result={
                    "monthly_total": str(tco.monthly_total),
                    "yearly_total": str(tco.yearly_total),
                },
                source_ids=("synthetic-aws-rates",),
            )
            trace.append(event)
            self._persist_event(state.case_id, event)

            state = state.model_copy(update={
                "plan": state.plan + ("synthetic_tco",),
                "candidates": (candidate,),
                "budget_counters": {
                    **state.budget_counters,
                    "tool_calls": tool_calls,
                },
            })
            trace.append(self._observe(state, "TCO result observed; no further M2 tool is required"))
            self._persist_event(state.case_id, trace[-1])

        terminate = ActionTrace(
            action="terminate",
            rationale="Required M2 sizing and deterministic TCO observations are complete",
            arguments={"status": "ready"},
            result={"status": "ready"},
        )
        trace.append(terminate)
        self._persist_event(state.case_id, terminate)
        state = state.model_copy(update={"status": "ready_for_human", "case_version": "m2-v1"})
        self.store.save_state(state)
        return ReActResult(state, tuple(trace), "ready")

    def run_model_driven(
        self,
        state: AssessmentState,
        retriever,
        model_adapter,
        limits: ExecutionLimits,
        evidence_removed: tuple[str, ...] = (),
        documents: tuple[str, ...] = (),
    ) -> ReActResult:
        """R1 production path: the model selects every action (see ``model_react``).

        ``documents`` are untrusted submitted texts (e.g. a vendor proposal) shown to the model as data.
        """
        from diligence.application.model_react import ModelDrivenReAct

        loop = ModelDrivenReAct(
            persist_event=self._persist_event,
            save_state=self.store.save_state,
            trace_factory=ActionTrace,
            result_factory=ReActResult,
        )
        return loop.run(state, retriever, model_adapter, limits, evidence_removed, documents=documents)

    @staticmethod
    def _parse_model_action(response: str) -> dict | None:
        from diligence.application.model_react import parse_model_action

        return parse_model_action(response)

    def run_checkpoint31(
        self,
        state: AssessmentState,
        retriever,
        retrieval_enabled: bool,
        limits: ExecutionLimits,
        evidence_removed: tuple[str, ...] = (),
    ) -> ReActResult:
        """LEGACY Checkpoint 3.1 deterministic harness with a fixed retrieval query.

        Kept to reproduce Checkpoint 3.1 evidence; it is not model-driven and is not the R1
        production path (``run_model_driven``). Requirements are read from ``state``.
        """
        trace: list[ActionTrace] = []
        tool_calls = int(state.budget_counters.get("tool_calls", 0))
        required_iops = int(state.requirements.iops.value)
        required_throughput = int(state.requirements.throughput_mib_s.value)

        observe = ActionTrace(
            action="observe",
            rationale=f"Interpret gp3 workload: {required_iops} IOPS and {required_throughput} MiB/s",
            arguments={"storage_type": "gp3", "required_iops": required_iops, "required_throughput_mib_s": required_throughput},
            result={"missing_evidence": ["verified gp3 baseline IOPS", "verified gp3 baseline throughput"]},
            source_ids=("workload-fixture",),
        )
        trace.append(observe)
        self._persist_event(state.case_id, observe)

        if not retrieval_enabled:
            event = ActionTrace(
                action="checkpoint31_retrieval",
                rationale="Retrieval disabled by execution policy",
                arguments={"retrieval_enabled": False},
                result={"status": "blocked", "accepted_chunks": []},
                source_ids=(),
            )
            trace.append(event)
            self._persist_event(state.case_id, event)
            paused = state.model_copy(update={"status": "paused", "case_version": "checkpoint31-v1"})
            self.store.save_state(paused)
            return ReActResult(paused, tuple(trace), "paused")

        trace_query = "gp3 baseline IOPS throughput included with storage price"
        assessment = retriever.assess(
            trace_query,
            retrieval_enabled=True,
            evidence_removed=evidence_removed,
        )
        tool_calls += 1
        retrieval_event = ActionTrace(
            action="checkpoint31_retrieval",
            rationale="Retrieve and apply source/SKU/tier applicability controls",
            arguments={"query": trace_query, "sku": "gp3", "evidence_removed": list(evidence_removed)},
            result={
                "status": assessment.response_status,
                "ranked_chunk_ids": [item.chunk.chunk_id for item in assessment.ranked],
                "passed_chunk_ids": [chunk.chunk_id for chunk in assessment.passed_chunks],
            },
            source_ids=tuple(chunk.source_url for chunk in assessment.passed_chunks),
        )
        trace.append(retrieval_event)
        self._persist_event(state.case_id, retrieval_event)

        if assessment.additional_iops is None or assessment.additional_throughput is None:
            paused_event = ActionTrace(
                action="pause_missing_evidence",
                rationale="Both validated baseline parameters are required before sizing",
                arguments={"evidence_removed": list(evidence_removed)},
                result={"status": "human_review"},
            )
            trace.append(paused_event)
            self._persist_event(state.case_id, paused_event)
            paused = state.model_copy(update={
                "status": "paused",
                "case_version": "checkpoint31-v1",
                "budget_counters": {**state.budget_counters, "tool_calls": tool_calls},
            })
            self.store.save_state(paused)
            return ReActResult(paused, tuple(trace), "paused")

        from diligence.retrieval.evidence_calculation import derive_gp3_baselines

        baselines = derive_gp3_baselines(tuple(assessment.passed_chunks))
        if baselines is None:
            paused_event = ActionTrace(
                action="pause_missing_evidence_parameters",
                rationale="Accepted evidence does not contain both valid gp3 baseline parameters",
                arguments={"required_parameters": ["baseline_iops", "baseline_throughput"]},
                result={"status": "human_review"},
            )
            trace.append(paused_event)
            self._persist_event(state.case_id, paused_event)
            paused = state.model_copy(update={
                "status": "paused",
                "case_version": "checkpoint31-v1",
                "budget_counters": {**state.budget_counters, "tool_calls": tool_calls},
            })
            self.store.save_state(paused)
            return ReActResult(paused, tuple(trace), "paused")

        additional_iops = required_iops - baselines.iops.value
        additional_throughput = required_throughput - baselines.throughput.value
        if additional_iops < 0 or additional_throughput < 0:
            paused_event = ActionTrace(
                action="pause_invalid_requirement",
                rationale="Required performance is below an evidence-derived baseline",
                arguments={"baseline_iops": baselines.iops.value, "baseline_throughput": baselines.throughput.value},
                result={"status": "human_review"},
            )
            trace.append(paused_event)
            self._persist_event(state.case_id, paused_event)
            paused = state.model_copy(update={"status": "paused", "case_version": "checkpoint31-v1"})
            self.store.save_state(paused)
            return ReActResult(paused, tuple(trace), "paused")

        calculation_event = ActionTrace(
            action="checkpoint31_calculation",
            rationale="Calculate additional performance only from accepted evidence-derived baselines",
            arguments={
                "required_iops": required_iops,
                "baseline_iops": baselines.iops.value,
                "required_throughput_mib_s": required_throughput,
                "baseline_throughput_mib_s": baselines.throughput.value,
                "iops_evidence_id": baselines.iops.evidence_id,
                "throughput_evidence_id": baselines.throughput.evidence_id,
                "evidence_ids": [chunk.chunk_id for chunk in assessment.passed_chunks],
            },
            result={
                "additional_iops": additional_iops,
                "additional_throughput_mib_s": additional_throughput,
            },
            source_ids=tuple(chunk.source_url for chunk in assessment.passed_chunks),
        )
        trace.append(calculation_event)
        self._persist_event(state.case_id, calculation_event)

        terminate = ActionTrace(
            action="terminate",
            rationale="Evidence-grounded recommendation is conditional on instance, volume and pricing constraints",
            arguments={"status": "ready"},
            result={"status": "ready", "response": assessment.response},
            source_ids=tuple(chunk.source_url for chunk in assessment.passed_chunks),
        )
        trace.append(terminate)
        self._persist_event(state.case_id, terminate)

        ready = state.model_copy(update={
            "status": "ready_for_human",
            "case_version": "checkpoint31-v1",
            "budget_counters": {**state.budget_counters, "tool_calls": tool_calls + 1},
        })
        self.store.save_state(ready)
        return ReActResult(ready, tuple(trace), "ready")

    def _observe(self, state: AssessmentState, rationale: str) -> ActionTrace:
        return ActionTrace(
            action="observe",
            rationale=rationale,
            arguments={"workload_id": state.requirements.workload_id},
            result={"missing_inputs": list(state.requirements.missing_inputs)},
            source_ids=("workload-fixture",),
        )

    def _persist_event(self, case_id: str, event: ActionTrace) -> None:
        self.store.save_action_trace(
            case_id,
            event.action,
            event.rationale,
            event.arguments,
            event.result,
            event.source_ids,
        )

    def _pause_budget(self, state: AssessmentState, trace: list[ActionTrace]) -> ReActResult:
        event = ActionTrace(
            action="pause_budget",
            rationale="Configured step or tool-call limit was reached",
            arguments={"budget_counters": dict(state.budget_counters)},
            result={"status": "paused"},
        )
        trace.append(event)
        self._persist_event(state.case_id, event)
        paused = state.model_copy(update={"status": "paused", "case_version": "m2-v1"})
        self.store.save_state(paused)
        return ReActResult(paused, tuple(trace), "paused")

    def _pause_timeout(self, state: AssessmentState, trace: list[ActionTrace]) -> ReActResult:
        event = ActionTrace(
            action="pause_timeout",
            rationale="Configured execution deadline was reached",
            arguments={"deadline_exceeded": True},
            result={"status": "paused"},
        )
        trace.append(event)
        self._persist_event(state.case_id, event)
        paused = state.model_copy(update={"status": "paused", "case_version": "m2-v1"})
        self.store.save_state(paused)
        return ReActResult(paused, tuple(trace), "paused")
