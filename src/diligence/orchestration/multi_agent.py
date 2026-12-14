"""R3 five-agent assessment graph (LangGraph).

Supervisor-hub topology: every specialist returns control to the supervisor, which decides the next
step from the typed shared state (AssessmentRun):

    START -> supervisor -> evidence_researcher -> supervisor -> architecture_specialist -> supervisor
          -> financial_analyst x N (parallel Send fan-out, one per selected candidate) -> financial_fanin
          -> supervisor (assembles memo) -> independent_reviewer -> supervisor
          -> [targeted revision: back to the agent the findings point at, at most 2 times]
          -> human_gate (status awaiting_human) | END (escalated / incomplete)

Every tool call goes through the ToolGateway (runtime guardrails); evidence retrieval and branch
records go through the MCP server. After every step the whole AssessmentRun is checkpointed to
SQLite; an interrupted run resumes from its latest checkpoint, and the human decision is recorded
against the checkpointed case version.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import time
from typing import Annotated, Any, Iterable, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from diligence.agents.architecture_specialist import ArchitectureSpecialist
from diligence.agents.evidence_researcher import EvidenceResearcher
from diligence.agents.financial_analyst import FinancialAnalyst
from diligence.agents.gateway import BudgetExhausted, GuardrailViolation
from diligence.agents.mcp_client import MCPClient
from diligence.agents.reviewer import IndependentReviewer
from diligence.agents.runtime import AgentRuntime, FaultPlan, build_gateway
from diligence.agents.state import (AssessmentRequest, AssessmentRun, FinancialRecord, HumanReviewRequest,
                                    ToolCallRecord)
from diligence.agents.supervisor import Supervisor, add_event
from diligence.domain.schemas import HumanApproval, WorkloadRequirements
from diligence.infrastructure.mcp_evidence_server import build_server
from diligence.infrastructure.run_store import RunStore
from diligence.safety.guardrails import ApprovalError, M6Guardrails
from diligence.orchestration.architecture_run import load_rate_card

DEFAULT_PRICING = "data/pricing/aws-public-price-snapshot.json"
DEFAULT_CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"
RECURSION_LIMIT = 80
_RETRIEVERS: dict[str, Any] = {}


def _merge_parts(left: list | None, right: list | None) -> list:
    """Fan-in reducer: parallel financial analyses append; None clears after aggregation."""
    if right is None:
        return []
    return list(left or []) + list(right)


class GraphState(TypedDict, total=False):
    run: AssessmentRun
    route: str
    financial_parts: Annotated[list, _merge_parts]


@dataclass
class AssessmentConfig:
    db_path: str | Path
    pricing_path: str | Path = DEFAULT_PRICING
    corpus_path: str | Path = DEFAULT_CORPUS
    transport: str = "memory"  # memory | stdio
    model: Any = None
    search_limits: Any = None
    faults: Iterable[str] = ()


def _retriever(corpus_path: str | Path):
    key = str(Path(corpus_path).resolve())
    if key not in _RETRIEVERS:
        from diligence.retrieval.checkpoint31 import Checkpoint31Retriever

        _RETRIEVERS[key] = Checkpoint31Retriever(corpus_path)
    return _RETRIEVERS[key]


def _open_mcp(request: AssessmentRequest, config: AssessmentConfig) -> MCPClient:
    if config.transport == "stdio":
        client = MCPClient.stdio(case_id=request.case_id, db_path=config.db_path, corpus_path=config.corpus_path)
    elif config.transport == "memory":
        server = build_server(case_id=request.case_id, db_path=config.db_path, corpus_path=config.corpus_path,
                              retriever=_retriever(config.corpus_path))
        client = MCPClient.in_memory(server)
    else:
        raise ValueError("transport must be memory or stdio")
    return client.start()


class AssessmentGraph:
    def __init__(self, runtime: AgentRuntime, store: RunStore, prior_tool_calls: tuple[ToolCallRecord, ...] = ()):
        self.runtime = runtime
        self.store = store
        self.prior_tool_calls = prior_tool_calls
        self.supervisor = Supervisor()
        self.researcher = EvidenceResearcher()
        self.architect = ArchitectureSpecialist()
        self.analyst = FinancialAnalyst()
        self.reviewer = IndependentReviewer()
        self.started = time.monotonic()
        self.graph = self._build()

    # -- helpers --------------------------------------------------------------------------------
    def _checkpoint(self, run: AssessmentRun, node: str) -> AssessmentRun:
        run = run.model_copy(update={"tool_calls": self.prior_tool_calls + self.runtime.gateway.records})
        self.store.save(run, node)
        return run

    def _finalize(self, run: AssessmentRun, status: str, reasons: tuple[str, ...], detail: str) -> AssessmentRun:
        run = run.model_copy(update={"status": status,
                                     "escalation_reasons": tuple(dict.fromkeys(run.escalation_reasons + reasons))})
        return add_event(run, "supervisor", "finalize", status, detail + (f": {'; '.join(reasons)}" if reasons else ""))

    def _guarded(self, run: AssessmentRun, agent: str, step):
        """Run one specialist step; a denied tool call or exhausted budget ends the run safely."""
        try:
            return step()
        except BudgetExhausted as error:
            return self._finalize(run, "incomplete", (f"{agent}: {error}",), "budget exhausted")
        except GuardrailViolation as error:
            return self._finalize(run, "escalated", (f"guardrail denied a tool call: {error}",),
                                  "guardrail violation")

    # -- nodes ----------------------------------------------------------------------------------
    def _supervisor(self, state: GraphState) -> GraphState:
        run, route = self._decide(state["run"])
        return {"run": self._checkpoint(run, f"supervisor->{route}"), "route": route}

    def _decide(self, run: AssessmentRun) -> tuple[AssessmentRun, str]:
        sup = self.supervisor
        budgets = run.request.budgets
        if run.status != "running":
            return run, END
        if run.plan is None:
            plan = sup.plan(run)
            run = run.model_copy(update={"plan": plan})
            run = add_event(run, "supervisor", "plan", "planned",
                            f"{len(plan.tasks)} tasks; evidence needs {list(plan.evidence_needs)}; "
                            f"declared missing inputs {list(plan.critical_missing_inputs)}")
        if self.runtime.gateway.calls_used >= budgets.max_tool_calls:
            return self._finalize(run, "incomplete", ("tool-call budget exhausted",), "budget exhausted"), END
        if time.monotonic() - self.started > budgets.max_seconds:
            return self._finalize(run, "incomplete", ("time budget exhausted",), "budget exhausted"), END
        if run.evidence is None:
            return add_event(run, "supervisor", "evidence", "delegate", "evidence researcher: retrieve and validate"), \
                "evidence_researcher"
        if run.architecture is None:
            return add_event(run, "supervisor", "architecture", "delegate",
                             "architecture specialist: bounded Tree-of-Thought search"), "architecture_specialist"
        missing = sup.missing_financial(run)
        if missing:
            return add_event(run, "supervisor", "financial", "delegate",
                             f"financial analyst fan-out over {list(missing)}"), "financial"
        if run.memo is None:
            memo = sup.assemble_memo(run, self.runtime)
            run = run.model_copy(update={"memo": memo, "pending_rerun": ()})
            return add_event(run, "supervisor", "memo", "assembled",
                             f"draft memo revision {memo.revision}; {len(memo.cited_evidence_ids)} citations"), \
                "independent_reviewer"
        if not any(review.review_round == run.revision_count for review in run.reviews):
            return run, "independent_reviewer"
        review = run.reviews[-1]
        if review.decision == "request_revision":
            if run.revision_count >= budgets.max_revisions:
                persisting = tuple(f"{f.check}: {f.detail}" for f in review.findings)
                reasons = (f"revision cap ({budgets.max_revisions}) reached with {len(persisting)} finding(s) unresolved",
                           *persisting)
                return self._finalize(run, "escalated", reasons, "revision cap reached"), END
            run = sup.apply_revision(run)
            run = add_event(run, "supervisor", "review", "revision",
                            f"revision {run.revision_count}: rerun {list(run.pending_rerun)}")
            return self._decide(run)
        if review.decision in ("escalate", "block"):
            reasons = tuple(f"{f.check}: {f.detail}" for f in review.findings if not f.fixable_by_revision)
            return self._finalize(run, "escalated", reasons + sup.escalation_reasons(run), "reviewer escalated"), END
        reasons = sup.escalation_reasons(run)
        if reasons:
            return self._finalize(run, "escalated", reasons, "escalated for human resolution"), END
        return run, "human_gate"

    def _evidence(self, state: GraphState) -> GraphState:
        run = state["run"]

        def step():
            finding = self.researcher.run(run, self.runtime, revision=run.revision_count)
            updated = run.model_copy(update={"evidence": finding})
            return add_event(updated, "evidence_researcher", "evidence", "retrieved",
                             f"{len(finding.queries)} MCP {finding.transport} queries; accepted "
                             f"{list(finding.accepted_evidence_ids)}; {len(finding.conflicts)} conflict(s); "
                             f"{len(finding.missing_parameters)} missing parameter(s)")
        return {"run": self._checkpoint(self._guarded(run, "evidence_researcher", step), "evidence_researcher")}

    def _architecture(self, state: GraphState) -> GraphState:
        run = state["run"]

        def step():
            finding, notes = self.architect.run(run, self.runtime, revision=run.revision_count)
            updated = run.model_copy(update={"architecture": finding})
            updated = add_event(updated, "architecture_specialist", "architecture", "searched",
                                f"search {finding.search_status}; {finding.evaluated_count} configurations evaluated; "
                                f"selected {[f'{c.candidate_id}:{c.status}' for c in finding.selected]}; "
                                f"model proposals: {notes['model_proposals']['status'] if notes['model_proposals'] else 'not used'}")
            if finding.selected and self.runtime.faults.take("unsupported_evidence_once"):
                first = finding.selected[0]
                tampered = first.model_copy(update={"evidence_ids": first.evidence_ids + ("vendor-gp3-untrue-1",)})
                finding = finding.model_copy(update={"selected": (tampered,) + finding.selected[1:]})
                updated = updated.model_copy(update={"architecture": finding})
                updated = add_event(updated, "architecture_specialist", "architecture", "FAULT INJECTED (test)",
                                    f"{first.candidate_id} now cites unaccepted evidence vendor-gp3-untrue-1")
            return updated
        return {"run": self._checkpoint(self._guarded(run, "architecture_specialist", step), "architecture_specialist")}

    def _fan_out(self, state: GraphState):
        route = state["route"]
        if route != "financial":
            return route
        run = state["run"]
        return [Send("financial_analyst", {"run": run, "candidate_id": cid})
                for cid in self.supervisor.missing_financial(run)]

    def _financial(self, payload: dict) -> GraphState:
        run: AssessmentRun = payload["run"]
        candidate = next(c for c in run.architecture.selected if c.candidate_id == payload["candidate_id"])
        try:
            record, _notes = self.analyst.run(run, self.runtime, candidate, revision=run.revision_count)
        except (BudgetExhausted, GuardrailViolation) as error:
            return {"financial_parts": [("error", candidate.candidate_id, str(error))]}
        return {"financial_parts": [record]}

    def _fan_in(self, state: GraphState) -> GraphState:
        run = state["run"]
        parts = state.get("financial_parts", [])
        errors = [part for part in parts if isinstance(part, tuple)]
        records = [part for part in parts if isinstance(part, FinancialRecord)]
        new_ids = {record.candidate_id for record in records}
        order = [c.candidate_id for c in run.architecture.selected]
        merged = [r for r in run.financial if r.candidate_id not in new_ids] + records
        merged.sort(key=lambda r: order.index(r.candidate_id) if r.candidate_id in order else len(order))
        run = run.model_copy(update={"financial": tuple(merged)})
        for record in records:
            run = add_event(run, "financial_analyst", "financial", "calculated",
                            f"{record.candidate_id}: known run-rate {record.monthly_run_rate_known_usd} USD/month; "
                            f"terms {dict((k, str(v)) for k, v in record.term_known_usd.items())}; "
                            f"{len(record.unknown_cost_items)} unknown cost item(s)"
                            + (f"; notes: {list(record.notes)}" if record.notes else ""))
        run = add_event(run, "supervisor", "financial", "fan-in",
                        f"aggregated {len(records)} financial record(s) from parallel analyses")
        if errors:
            run = self._finalize(run, "incomplete", tuple(f"financial_analyst {cid}: {msg}" for _, cid, msg in errors),
                                 "financial analysis stopped")
        return {"run": self._checkpoint(run, "financial_fanin"), "financial_parts": None}

    def _review(self, state: GraphState) -> GraphState:
        run = state["run"]

        def step():
            outcome = self.reviewer.run(run, self.runtime)
            updated = run.model_copy(update={"reviews": run.reviews + (outcome,)})
            return add_event(updated, "independent_reviewer", "review", outcome.decision,
                             f"round {outcome.review_round}: {len(outcome.findings)} finding(s) "
                             f"{[f'{f.check}->{f.target}' for f in outcome.findings]}")
        return {"run": self._checkpoint(self._guarded(run, "independent_reviewer", step), "independent_reviewer")}

    def _human_gate(self, state: GraphState) -> GraphState:
        run = state["run"].model_copy(update={"status": "awaiting_human"})
        run = add_event(run, "supervisor", "human_gate", "paused",
                        "draft ready; waiting for an authorized human decision (no approval is inferred)")
        return {"run": self._checkpoint(run, "human_gate")}

    def _build(self):
        graph = StateGraph(GraphState)
        graph.add_node("supervisor", self._supervisor)
        graph.add_node("evidence_researcher", self._evidence)
        graph.add_node("architecture_specialist", self._architecture)
        graph.add_node("financial_analyst", self._financial)
        graph.add_node("financial_fanin", self._fan_in)
        graph.add_node("independent_reviewer", self._review)
        graph.add_node("human_gate", self._human_gate)
        graph.add_edge(START, "supervisor")
        graph.add_conditional_edges("supervisor", self._fan_out,
                                    ["evidence_researcher", "architecture_specialist", "financial_analyst",
                                     "independent_reviewer", "human_gate", END])
        graph.add_edge("evidence_researcher", "supervisor")
        graph.add_edge("architecture_specialist", "supervisor")
        graph.add_edge("financial_analyst", "financial_fanin")
        graph.add_edge("financial_fanin", "supervisor")
        graph.add_edge("independent_reviewer", "supervisor")
        graph.add_edge("human_gate", END)
        return graph.compile()

    def invoke(self, run: AssessmentRun) -> AssessmentRun:
        final = self.graph.invoke({"run": run, "financial_parts": []}, config={"recursion_limit": RECURSION_LIMIT})
        return final["run"]


def _execute(run: AssessmentRun, config: AssessmentConfig, store: RunStore) -> AssessmentRun:
    request = run.request
    rate_card = load_rate_card(config.pricing_path)
    try:
        mcp = _open_mcp(request, config)
    except Exception as error:  # evidence service unavailable: no evidence, so no assessment; resumable later
        failed = run.model_copy(update={
            "status": "incomplete",
            "escalation_reasons": tuple(dict.fromkeys(
                run.escalation_reasons + (f"evidence service unavailable: {error}",)))})
        failed = add_event(failed, "supervisor", "finalize", "incomplete",
                           f"evidence service (MCP {config.transport}) could not be started; "
                           f"no evidence was retrieved and nothing was assessed: {error}")
        store.save(failed, "evidence_service_unavailable")
        return failed
    prior = run.tool_calls
    try:
        gateway = build_gateway(request, rate_card, mcp, config.search_limits, config.model,
                                prior_calls=len(prior))
        runtime = AgentRuntime(request=request, rate_card=rate_card, mcp=mcp, gateway=gateway,
                               search_limits=config.search_limits, model=config.model,
                               faults=FaultPlan(frozenset(config.faults)))
        engine = AssessmentGraph(runtime, store, prior)
        try:
            return engine.invoke(run)
        except Exception as error:  # interrupted: keep the last checkpoint and mark it resumable
            latest = store.latest(request.case_id)
            latest = latest.model_copy(update={"status": "incomplete",
                                               "escalation_reasons": latest.escalation_reasons
                                               + (f"interrupted: {error}",)})
            latest = add_event(latest, "supervisor", "finalize", "interrupted", f"resumable from checkpoint: {error}")
            store.save(latest, "interrupted")
            return latest
    finally:
        mcp.close()


def run_assessment(request: AssessmentRequest, config: AssessmentConfig) -> AssessmentRun:
    store = RunStore(config.db_path)
    run = AssessmentRun(request=request)
    store.save(run, "created")
    return _execute(run, config, store)


def resume_assessment(case_id: str, config: AssessmentConfig) -> AssessmentRun:
    """Continue an interrupted or incomplete run from its latest checkpoint; completed steps are reused."""
    store = RunStore(config.db_path)
    run = store.latest(case_id)
    if run.status not in ("incomplete", "running"):
        raise ValueError(f"case {case_id} is {run.status}; only incomplete runs can be resumed")
    reasons = tuple(r for r in run.escalation_reasons if not r.startswith("interrupted:"))
    run = run.model_copy(update={"status": "running", "escalation_reasons": reasons})
    run = add_event(run, "supervisor", "plan", "resumed", "resumed from the latest checkpoint")
    store.save(run, "resumed")
    return _execute(run, config, store)


def request_human_review(case_id: str, requested_by: str, note: str, db_path: str | Path) -> AssessmentRun:
    """Record that a named person asked for human review of the current case version.

    Only finished runs that need a human (a reviewed draft or an escalation) can be put up for review.
    The request is checkpointed with the run; the requester may not later approve it (separation of
    duties in record_human_decision).
    """
    store = RunStore(db_path)
    run = store.latest(case_id)
    if run.status not in ("awaiting_human", "escalated"):
        raise ApprovalError(f"human review can be requested only for a reviewed draft or an escalation "
                            f"(status {run.status})")
    requested_by = requested_by.strip()
    if not requested_by:
        raise ApprovalError("a named requester is required")
    from datetime import datetime, timezone

    guardrails = M6Guardrails()
    request = HumanReviewRequest(case_version=run.request.case_version, requested_by=requested_by,
                                 requested_at=datetime.now(timezone.utc), note=guardrails.redact(note.strip()))
    run = run.model_copy(update={"review_request": request})
    run = add_event(run, "supervisor", "human_gate", "human review requested",
                    f"{guardrails.redact(requested_by)} requested review of {run.request.case_version}"
                    + (f": {request.note}" if request.note else ""))
    store.save(run, "human:review_requested")
    return run


def record_human_decision(case_id: str, approval: HumanApproval, actor: str, db_path: str | Path) -> AssessmentRun:
    """Record an authorized human decision on the checkpointed case version (never inferred)."""
    store = RunStore(db_path)
    run = store.latest(case_id)
    guardrails = M6Guardrails()
    if approval.case_id != case_id or approval.case_version != run.request.case_version:
        raise ApprovalError("decision does not match the current case version")
    if approval.authorized_reviewer != actor:
        raise ApprovalError("decision reviewer does not match the authenticated actor")
    if (approval.action == "approved" and run.review_request is not None
            and run.review_request.case_version == run.request.case_version
            and run.review_request.requested_by.casefold() == actor.strip().casefold()):
        raise ApprovalError("the person who requested the review cannot approve it (separation of duties)")
    if approval.action == "approved":
        if run.status != "awaiting_human":
            raise ApprovalError(f"only a reviewed draft awaiting human review can be approved (status {run.status})")
        guardrails.validate_approval(approval, case_id=case_id, case_version=run.request.case_version, actor=actor)
        status = "human_approved"
    elif approval.action == "rejected":
        if run.status not in ("awaiting_human", "escalated"):
            raise ApprovalError(f"nothing to reject (status {run.status})")
        status = "human_rejected"
    else:
        if run.status not in ("awaiting_human", "escalated"):
            raise ApprovalError(f"nothing to revise (status {run.status})")
        status = "superseded"
    run = run.model_copy(update={"status": status, "human_decision": approval})
    run = add_event(run, "supervisor", "human_gate", f"human {approval.action}",
                    f"{guardrails.redact(approval.authorized_reviewer)}: {guardrails.redact(approval.reason)}")
    store.save(run, f"human:{approval.action}")
    return run


def revise_and_rerun(case_id: str, config: AssessmentConfig, *, requirements: WorkloadRequirements | None = None,
                     vendor_claims=None, daily_change_fraction=None, as_of: date | None = None) -> AssessmentRun:
    """Rerun a case as a new version after a requirements change (prior approvals do not carry over)."""
    store = RunStore(config.db_path)
    previous = store.latest(case_id)
    if previous.status == "human_approved":
        raise ApprovalError("an approved case version cannot be changed; open a new case")
    if previous.status not in ("superseded",):
        previous = add_event(previous.model_copy(update={"status": "superseded"}), "supervisor", "finalize",
                             "superseded", "requirements changed; a new case version is assessed")
        store.save(previous, "superseded")
    number = int(previous.request.case_version.lstrip("v") or "1") + 1
    update: dict = {"case_version": f"v{number}"}
    if requirements is not None:
        update["requirements"] = requirements
    if vendor_claims is not None:
        update["vendor_claims"] = tuple(vendor_claims)
    if daily_change_fraction is not None:
        update["daily_change_fraction"] = daily_change_fraction
    if as_of is not None:
        update["as_of"] = as_of
    request = previous.request.model_copy(update=update)
    request = AssessmentRequest.model_validate(request.model_dump())
    return run_assessment(request, config)
