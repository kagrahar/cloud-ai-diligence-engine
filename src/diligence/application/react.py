from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import json
import os
import re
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
    ) -> ReActResult:
        trace: list[ActionTrace] = []
        accepted_chunks = []
        sizing_result = None
        last_retrieval_signature = None
        tool_calls = int(state.budget_counters.get("tool_calls", 0))
        deadline = time.monotonic() + limits.max_seconds

        observe = ActionTrace(
            action="observe",
            rationale="Structured workload requirements loaded for model planning",
            arguments={
                "workload_id": state.requirements.workload_id,
                "storage_gib": str(state.requirements.storage_gib.value),
                "required_iops": str(state.requirements.iops.value),
                "required_throughput_mib_s": str(state.requirements.throughput_mib_s.value),
                "allowed_regions": list(state.requirements.allowed_regions),
            },
            result={"missing_evidence": list(state.requirements.missing_inputs)},
            source_ids=("workload-fixture",),
        )
        trace.append(observe)
        self._persist_event(state.case_id, observe)

        max_iterations = int(os.getenv("OLLAMA_MAX_ITERATIONS", str(limits.max_steps)))
        max_retries = int(os.getenv("OLLAMA_MAX_RETRIES", "2"))

        for iteration in range(1, max_iterations + 1):
            if tool_calls >= limits.max_tool_calls:
                return self._pause_budget(state, trace)
            if time.monotonic() >= deadline:
                return self._pause_timeout(state, trace)

            from diligence.retrieval.evidence_calculation import derive_gp3_baselines

            calculation_ready = False
            if accepted_chunks:
                baselines = derive_gp3_baselines(tuple(accepted_chunks))
                calculation_ready = baselines is not None

            prompt = (
                "/no_think Choose one ReAct action. "
                + "Workload=" + json.dumps({
                    "storage_type": state.requirements.storage_type or "unknown",
                    "iops": str(state.requirements.iops.value),
                    "throughput_mib_s": str(state.requirements.throughput_mib_s.value),
                })
                + " Evidence=" + json.dumps([chunk.chunk_id for chunk in accepted_chunks])
                + " Sizing=" + json.dumps(sizing_result)
                + (" CALCULATION_READY=true: choose calculate_sizing now." if calculation_ready else " CALCULATION_READY=false: retrieve missing evidence or escalate.")
                + (" CALCULATED=true: choose finish(status=conditional), do not calculate again." if sizing_result is not None else " CALCULATED=false.")
                + " Actions: retrieve_evidence(query,sku); calculate_sizing(required_iops,required_throughput_mib_s,sku); escalate(reason); finish(status)."
                + " Return only JSON: action, arguments, decision_summary."
            )

            model_execution = model_adapter.complete(prompt)
            if getattr(model_execution, "status", "success") != "success":
                event = ActionTrace(
                    action="model_blocked",
                    rationale="Actual model inference is unavailable or blocked",
                    arguments={"iteration": iteration},
                    result={"status": model_execution.status, "provider": model_execution.provider, "model": model_execution.model},
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
                self.store.save_state(paused)
                return ReActResult(paused, tuple(trace), "paused")

            raw_response = getattr(model_execution, "response", "")
            decision = self._parse_model_action(raw_response)
            if decision is None:
                event = ActionTrace(
                    action="model_decision_rejected",
                    rationale="Model response was not a valid permitted JSON action",
                    arguments={"iteration": iteration},
                    result={"raw_summary": raw_response[:500]},
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                if iteration >= max_retries:
                    paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
                    self.store.save_state(paused)
                    return ReActResult(paused, tuple(trace), "paused")
                continue

            action = decision["action"]
            arguments = decision["arguments"]
            summary = decision["decision_summary"]
            if action not in {"retrieve_evidence", "calculate_sizing", "escalate", "finish"}:
                event = ActionTrace(
                    action="invalid_action",
                    rationale="Model selected a non-permitted action",
                    arguments={"action": action, "arguments": arguments},
                    result={"decision_summary": summary},
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
                self.store.save_state(paused)
                return ReActResult(paused, tuple(trace), "paused")

            model_event = ActionTrace(
                action="model_decision",
                rationale="Actual model selected the next bounded action",
                arguments={"action": action, "tool_arguments": arguments},
                result={
                    "decision_summary": summary,
                    "provider": model_execution.provider,
                    "model": model_execution.model,
                    "mode": model_execution.mode,
                    "latency_ms": model_execution.latency_ms,
                },
            )
            trace.append(model_event)
            self._persist_event(state.case_id, model_event)

            if action == "retrieve_evidence":
                query = arguments.get("query")
                sku = arguments.get("sku")
                if not isinstance(query, str) or not query.strip() or not isinstance(sku, str) or not sku.strip():
                    return self._pause_invalid_tool(state, trace, "retrieve_evidence", arguments)
                if state.requirements.storage_type and sku.lower() != state.requirements.storage_type.lower():
                    return self._pause_invalid_tool(state, trace, "retrieve_evidence", arguments)
                retrieval_signature = (query.strip().lower(), sku.lower())
                if last_retrieval_signature == retrieval_signature:
                    event = ActionTrace(
                        action="bounded_retry_exceeded",
                        rationale="Repeated the identical retrieval query and SKU; escalating instead of retrying",
                        arguments={"query": query, "sku": sku},
                        result={"status": "human_review"},
                    )
                    trace.append(event)
                    self._persist_event(state.case_id, event)
                    paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
                    self.store.save_state(paused)
                    return ReActResult(paused, tuple(trace), "paused")
                last_retrieval_signature = retrieval_signature

                ranked = retriever.search(query=query, sku=sku, evidence_removed=evidence_removed)
                accepted_chunks = [item.chunk for item in ranked if item.accepted]
                tool_calls += 1
                event = ActionTrace(
                    action="retrieve_evidence",
                    rationale="Execute model-generated retrieval query",
                    arguments={"query": query, "sku": sku},
                    result={
                        "ranked_chunk_ids": [item.chunk.chunk_id for item in ranked],
                        "accepted_chunk_ids": [chunk.chunk_id for chunk in accepted_chunks],
                        "rejected_chunks": [
                            {"chunk_id": item.chunk.chunk_id, "reason": item.rejection_reason}
                            for item in ranked if not item.accepted
                        ],
                    },
                    source_ids=tuple(chunk.source_url for chunk in accepted_chunks),
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                continue

            if action == "calculate_sizing":
                if sizing_result is not None:
                    return self._pause_invalid_tool(state, trace, "calculate_sizing", {"reason": "repeated calculation after sizing result"})
                required_iops = arguments.get("required_iops")
                required_throughput = arguments.get("required_throughput_mib_s")
                sku = arguments.get("sku")
                if isinstance(required_iops, str) and required_iops.isdigit():
                    required_iops = int(required_iops)
                if isinstance(required_throughput, str) and required_throughput.isdigit():
                    required_throughput = int(required_throughput)
                if required_iops != int(state.requirements.iops.value) or required_throughput != int(state.requirements.throughput_mib_s.value):
                    return self._pause_invalid_tool(state, trace, "calculate_sizing", arguments)
                if not isinstance(required_iops, int) or not isinstance(required_throughput, int) or not isinstance(sku, str):
                    return self._pause_invalid_tool(state, trace, "calculate_sizing", arguments)

                from diligence.retrieval.evidence_calculation import derive_gp3_baselines

                baselines = derive_gp3_baselines(tuple(accepted_chunks)) if sku.lower() == "gp3" else None
                if baselines is None:
                    return self._pause_missing_evidence(state, trace, accepted_chunks)

                additional_iops = required_iops - baselines.iops.value
                additional_throughput = required_throughput - baselines.throughput.value
                if additional_iops < 0 or additional_throughput < 0:
                    return self._pause_invalid_tool(state, trace, "calculate_sizing", arguments)

                sizing_result = {
                    "sku": sku,
                    "required_iops": required_iops,
                    "required_throughput_mib_s": required_throughput,
                    "baseline_iops": baselines.iops.value,
                    "baseline_throughput_mib_s": baselines.throughput.value,
                    "additional_iops": additional_iops,
                    "additional_throughput_mib_s": additional_throughput,
                    "iops_evidence_id": baselines.iops.evidence_id,
                    "throughput_evidence_id": baselines.throughput.evidence_id,
                }
                tool_calls += 1
                event = ActionTrace(
                    action="calculate_sizing",
                    rationale="Execute evidence-derived deterministic sizing",
                    arguments={
                        "required_iops": required_iops,
                        "required_throughput_mib_s": required_throughput,
                        "sku": sku,
                    },
                    result=sizing_result,
                    source_ids=(baselines.iops.source_url, baselines.throughput.source_url),
                )
                trace.append(event)
                self._persist_event(state.case_id, event)

                finish = ActionTrace(
                    action="finish",
                    rationale="Evidence-derived sizing completed; no further model action is needed",
                    arguments={"status": "conditional"},
                    result={"status": "ready", "sizing": sizing_result},
                    source_ids=(baselines.iops.source_url, baselines.throughput.source_url),
                )
                trace.append(finish)
                self._persist_event(state.case_id, finish)
                ready = state.model_copy(update={
                    "status": "ready_for_human",
                    "case_version": "r1-v1",
                    "budget_counters": {**state.budget_counters, "tool_calls": tool_calls},
                })
                self.store.save_state(ready)
                return ReActResult(ready, tuple(trace), "ready")

            if action == "escalate":
                reason = arguments.get("reason")
                event = ActionTrace(
                    action="escalate",
                    rationale="Model identified a requirement for human review",
                    arguments={"reason": str(reason or "unspecified")},
                    result={"status": "human_review"},
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
                self.store.save_state(paused)
                return ReActResult(paused, tuple(trace), "paused")

            if action == "finish":
                if sizing_result is None:
                    return self._pause_missing_evidence(state, trace, accepted_chunks)
                ready = state.model_copy(update={
                    "status": "ready_for_human",
                    "case_version": "r1-v1",
                    "budget_counters": {**state.budget_counters, "tool_calls": tool_calls},
                })
                event = ActionTrace(
                    action="finish",
                    rationale="Model produced a grounded recommendation from retrieval and sizing observations",
                    arguments=arguments,
                    result={"status": "ready", "sizing": sizing_result},
                    source_ids=tuple(
                        chunk.source_url for chunk in accepted_chunks
                        if chunk.chunk_id in {
                            sizing_result["iops_evidence_id"],
                            sizing_result["throughput_evidence_id"],
                        }
                    ),
                )
                trace.append(event)
                self._persist_event(state.case_id, event)
                self.store.save_state(ready)
                return ReActResult(ready, tuple(trace), "ready")

        paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
        self.store.save_state(paused)
        return ReActResult(paused, tuple(trace), "paused")

    @staticmethod
    def _parse_model_action(response: str) -> dict | None:
        try:
            decision = json.loads(response)
        except json.JSONDecodeError:
            decision = None
            decoder = json.JSONDecoder()
            for index, character in enumerate(response):
                if character != "{":
                    continue
                try:
                    candidate, _end = decoder.raw_decode(response, index)
                except json.JSONDecodeError:
                    continue
                if isinstance(candidate, dict) and candidate.get("action") in {
                    "retrieve_evidence", "calculate_sizing", "escalate", "finish"
                }:
                    decision = candidate
                    break
        if not isinstance(decision, dict):
            return None
        if "action" not in decision or "arguments" not in decision:
            return None
        if "decision_summary" not in decision:
            decision["decision_summary"] = "No summary supplied"
        return decision

    def _pause_invalid_tool(self, state, trace, tool_name, arguments):
        event = ActionTrace(
            action="invalid_tool_arguments",
            rationale="Model tool arguments failed typed validation",
            arguments={"tool": tool_name, "arguments": arguments},
            result={"status": "human_review"},
        )
        trace.append(event)
        self._persist_event(state.case_id, event)
        paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
        self.store.save_state(paused)
        return ReActResult(paused, tuple(trace), "paused")

    def _pause_missing_evidence(self, state, trace, accepted_chunks):
        event = ActionTrace(
            action="pause_missing_evidence",
            rationale="Required evidence-derived sizing parameters are unavailable",
            arguments={"accepted_chunk_ids": [chunk.chunk_id for chunk in accepted_chunks]},
            result={"status": "human_review"},
        )
        trace.append(event)
        self._persist_event(state.case_id, event)
        paused = state.model_copy(update={"status": "paused", "case_version": "r1-v1"})
        self.store.save_state(paused)
        return ReActResult(paused, tuple(trace), "paused")

    def run_checkpoint31(
        self,
        state: AssessmentState,
        retriever,
        retrieval_enabled: bool,
        limits: ExecutionLimits,
        evidence_removed: tuple[str, ...] = (),
    ) -> ReActResult:
        trace: list[ActionTrace] = []
        tool_calls = int(state.budget_counters.get("tool_calls", 0))

        observe = ActionTrace(
            action="observe",
            rationale="Interpret gp3 workload: 6000 IOPS and 250 MiB/s",
            arguments={"storage_type": "gp3", "required_iops": 6000, "required_throughput_mib_s": 250},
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

        additional_iops = 6000 - baselines.iops.value
        additional_throughput = 250 - baselines.throughput.value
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
                "required_iops": 6000,
                "baseline_iops": baselines.iops.value,
                "required_throughput_mib_s": 250,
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
