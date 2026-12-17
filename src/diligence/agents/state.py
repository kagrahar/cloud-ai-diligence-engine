"""Typed shared state for the R3 five-agent assessment.

Every agent reads its inputs from and writes its outputs to these models; nothing is passed between
agents as free text. The models are frozen Pydantic models so a checkpoint is an exact JSON snapshot
that can be persisted, reloaded and resumed.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from diligence.domain.architecture import ArchitectureCandidate, CandidateTCO, CapacityLine
from diligence.domain.schemas import FrozenModel, HumanApproval, WorkloadRequirements

AgentName = Literal["supervisor", "evidence_researcher", "architecture_specialist", "financial_analyst",
                    "independent_reviewer"]
RunStatus = Literal["running", "awaiting_human", "escalated", "incomplete", "human_approved", "human_rejected",
                    "superseded"]
Stage = Literal["plan", "evidence", "architecture", "financial", "memo", "review", "human_gate", "finalize"]


class VendorClaim(FrozenModel):
    """A statement from a vendor proposal, checked against authoritative evidence (never trusted)."""

    claim_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source: str = Field(min_length=1)
    sku: str | None = None


class AssessmentBudgets(FrozenModel):
    max_seconds: float = Field(default=300, gt=0)
    max_tool_calls: int = Field(default=250, ge=1)
    max_revisions: int = Field(default=2, ge=0, le=2)
    max_evidence_age_days: int = Field(default=365, ge=1)


class AssessmentRequest(FrozenModel):
    case_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9._-]+$")
    case_version: str = Field(default="v1", min_length=1)
    requirements: WorkloadRequirements
    vendor_claims: tuple[VendorClaim, ...] = ()
    daily_change_fraction: Decimal | None = Field(default=None, ge=0, le=1)
    annual_storage_growth: Decimal = Field(default=Decimal("0"), ge=0)
    as_of: date
    budgets: AssessmentBudgets = Field(default_factory=AssessmentBudgets)
    # Source conflicts are checked only for the storage SKUs the plan covers, unless the requester
    # explicitly asks for cross-SKU discovery (R6, OI-04).
    cross_sku_conflict_discovery: bool = False


class PlannedTask(FrozenModel):
    task_id: str
    agent: AgentName
    action: str
    reason: str


class ExecutionPlan(FrozenModel):
    tasks: tuple[PlannedTask, ...]
    volume_types: tuple[str, ...]
    evidence_needs: tuple[str, ...]
    critical_missing_inputs: tuple[str, ...] = ()
    requirement_open_issues: tuple[str, ...] = ()
    # Intake findings that make an approvable draft impossible; each becomes an escalation reason.
    unsupported_requirements: tuple[str, ...] = ()
    uninterpretable_constraints: tuple[str, ...] = ()
    # vendor_claims the guardrail quarantined: claim_id -> reason. They are never used as claims.
    quarantined_vendor_claims: dict[str, str] = Field(default_factory=dict)


class RetrievedPassage(FrozenModel):
    """One ranked passage returned by the Checkpoint 3.1 hybrid retriever (via MCP)."""

    evidence_id: str
    query: str
    need: str
    document_title: str
    section: str
    source_url: str
    source_tier: int
    provider: str
    sku: str | None
    region: str | None
    retrieval_date: str
    publication_date: str | None
    excerpt: str
    verification_status: str
    source_type: str
    content_hash: str
    rrf_score: float
    retriever_accepted: bool
    retriever_rejection: str | None = None
    applicable: bool = False
    rejection: str | None = None


class SourceConflict(FrozenModel):
    conflict_id: str
    parameter: str
    claimed_value: Decimal
    unit: str
    claim_source: str
    claim_text: str
    authoritative_value: Decimal | None
    authoritative_evidence_id: str | None
    severity: Literal["high", "medium"]
    # unresolved_measurement_conditions: a benchmark under stated test conditions (I/O size, queue depth)
    # cannot be overruled by a documented specification; reconciling them needs a person or a benchmark.
    resolution: Literal["authoritative_source_preferred", "unresolved_no_authoritative_value",
                        "unresolved_measurement_conditions"]
    # R6.1 structured claim (OI-12): what kind of statement the figure is, and its stated operating condition.
    claim_kind: str | None = None
    condition: str | None = None


class UnresolvedClaim(FrozenModel):
    """A vendor technical figure that cannot be compared with the documentation as stated (R6.1, OI-12)."""
    claim_source: str
    resource: str | None
    property: str
    claimed_value: Decimal
    unit: str
    claim_kind: str
    reason: str
    claim_text: str


class MissingParameter(FrozenModel):
    parameter: str
    needed_for: str
    resolution: Literal["public_documentation", "benchmark_or_measurement", "human_decision", "cost_input"]


class EvidenceFinding(FrozenModel):
    revision: int = 0
    queries: tuple[str, ...]
    passages: tuple[RetrievedPassage, ...]
    accepted_evidence_ids: tuple[str, ...]
    quarantined_evidence_ids: tuple[str, ...] = ()
    conflicts: tuple[SourceConflict, ...] = ()
    missing_parameters: tuple[MissingParameter, ...] = ()
    transport: str
    # Claims about SKUs outside the plan, not conflict-checked: "<source> (<sku>): reason".
    out_of_scope_claims: tuple[str, ...] = ()
    # Ambiguous technical claims (R6.1, OI-12): escalated for a person, never counted as conflicts.
    unresolved_claims: tuple["UnresolvedClaim", ...] = ()


class VendorDesignFinding(FrozenModel):
    category: str
    status: Literal["fail", "unverified"]
    detail: str


class VendorDesignReview(FrozenModel):
    """The design a vendor proposal states, checked with the system's own tools (never trusted)."""

    stated: dict[str, str]
    findings: tuple[VendorDesignFinding, ...]
    cost_basis: dict[str, str] = Field(default_factory=dict)
    not_stated: tuple[str, ...] = ()


class ArchitectureFinding(FrozenModel):
    revision: int = 0
    search_status: str
    stop_reason: str | None
    selected: tuple[ArchitectureCandidate, ...]
    evaluated_count: int
    pareto_front: tuple[str, ...]
    ranking: tuple[str, ...]
    profiles_without_feasible: tuple[str, ...]
    open_issues: tuple[str, ...]
    counters: dict[str, float]
    evidence_ids_used: tuple[str, ...]
    branch_record_ids: tuple[str, ...] = ()
    vendor_design: VendorDesignReview | None = None
    # Live model-proposal step (R2), when a model was configured: model name, latency, tokens, the raw
    # response and each proposal with the deterministic tools' verdict. None when no model was used.
    model_proposals: dict[str, Any] | None = None
    # One compact record per Pareto-front member, displayed or not (R6.1, OI-19), so every candidate the memo names
    # can be traced: id, profile, origin, status, configuration, objective values.
    pareto_records: tuple[dict[str, Any], ...] = ()


class FinancialRecord(FrozenModel):
    candidate_id: str
    revision: int = 0
    tco: CandidateTCO
    capacity: tuple[CapacityLine, ...] = ()
    monthly_run_rate_known_usd: Decimal
    term_known_usd: dict[str, Decimal]
    unknown_cost_items: tuple[str, ...]
    rate_ids: tuple[str, ...]
    matches_search_tco: bool
    notes: tuple[str, ...] = ()


class ReviewFinding(FrozenModel):
    finding_id: str
    check: str
    severity: Literal["blocking", "major", "minor"]
    target: Literal["evidence", "architecture", "financial", "memo", "human"]
    fixable_by_revision: bool
    candidate_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    detail: str


class ReviewOutcome(FrozenModel):
    review_round: int
    decision: Literal["approve_draft", "request_revision", "escalate", "block"]
    findings: tuple[ReviewFinding, ...]
    checks_run: tuple[str, ...]


class MemoDraft(FrozenModel):
    revision: int = 0
    status_label: str
    markdown: str
    cited_evidence_ids: tuple[str, ...]
    candidate_ids: tuple[str, ...]
    figures: dict[str, str]
    # Untrusted passages the memo quotes (attributed inline as [quoted:<id>]) but does not rely on (R6.1, OI-17).
    quoted_evidence_ids: tuple[str, ...] = ()


class AgentEvent(FrozenModel):
    seq: int
    agent: AgentName
    stage: Stage
    action: str
    detail: str


class ToolCallRecord(FrozenModel):
    seq: int
    agent: AgentName
    tool: str
    operation: Literal["read", "write", "compute"]
    allowed: bool
    reason: str
    arguments: dict[str, str]
    duration_ms: int = 0


class HumanReviewRequest(FrozenModel):
    """A request, recorded in the run, that a named person review this case version (R4)."""

    case_version: str = Field(min_length=1)
    requested_by: str = Field(min_length=1)
    requested_at: datetime
    note: str = ""


class AssessmentRun(FrozenModel):
    request: AssessmentRequest
    plan: ExecutionPlan | None = None
    evidence: EvidenceFinding | None = None
    architecture: ArchitectureFinding | None = None
    financial: tuple[FinancialRecord, ...] = ()
    memo: MemoDraft | None = None
    reviews: tuple[ReviewOutcome, ...] = ()
    revision_count: int = 0
    pending_rerun: tuple[str, ...] = ()
    status: RunStatus = "running"
    escalation_reasons: tuple[str, ...] = ()
    events: tuple[AgentEvent, ...] = ()
    tool_calls: tuple[ToolCallRecord, ...] = ()
    review_request: HumanReviewRequest | None = None
    human_decision: HumanApproval | None = None

    @property
    def case_id(self) -> str:
        return self.request.case_id

    def financial_for(self, candidate_id: str) -> FinancialRecord | None:
        return next((record for record in self.financial if record.candidate_id == candidate_id), None)
