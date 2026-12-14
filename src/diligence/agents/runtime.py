"""Runtime resources shared by the R3 agents and the tool registrations behind the gateway.

Agents receive an AgentRuntime; they never hold tool implementations themselves. Every tool below is
registered with a typed argument schema and called through ToolGateway.call().
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import threading
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from diligence.agents.gateway import ToolGateway, ToolSpec
from diligence.agents.mcp_client import MCPClient
from diligence.agents.state import AssessmentRequest
from diligence.domain.architecture import ArchitectureCandidate, CapacityLine
from diligence.retrieval.checkpoint31 import EvidenceChunk
from diligence.safety.policy import ToolPolicy
from diligence.tools.architecture_sizing import StorageLayout, capacity_lines, throughput_capacity_per_volume
from diligence.tools.architecture_tco import CostAssumptions, calculate_candidate_tco
from diligence.tools.pricing import RateCard
from diligence.tools.vendor_design import parse_vendor_design, review_vendor_design
from diligence.tools.volume_limits import derive_volume_limits

# Writes are refused unless listed here (CLAUDE.md: all writes require an explicit approved tool policy).
R3_WRITE_POLICY = ToolPolicy(
    approved_read_tools=frozenset({"evidence_search", "branch_records_list", "rate_lookup", "case_read"}),
    approved_write_tools=frozenset({"branch_record_put", "checkpoint_write"}),
)

FAULTS = frozenset({"financial_drift_once", "financial_drift_persistent", "unsupported_evidence_once",
                    "crash_in_financial_once"})


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)


class EvidenceSearchArgs(_Args):
    case_id: str
    query: str = Field(min_length=3, max_length=300)
    sku: str = Field(min_length=2, max_length=20)
    limit: int = Field(default=5, ge=1, le=10)


class BranchRecordArgs(_Args):
    case_id: str
    record_id: str = Field(min_length=1, max_length=120)
    record: dict[str, Any]


class CaseArgs(_Args):
    case_id: str


class TotSearchArgs(_Args):
    case_id: str
    evidence: tuple[EvidenceChunk, ...]


class ModelProposalArgs(_Args):
    case_id: str
    search: Any
    context: Any


class VendorDesignArgs(_Args):
    case_id: str
    proposal_text: str
    evidence: tuple[EvidenceChunk, ...]


class TcoArgs(_Args):
    case_id: str
    candidate: ArchitectureCandidate
    evidence: tuple[EvidenceChunk, ...]


class CapacityArgs(_Args):
    case_id: str
    candidate: ArchitectureCandidate
    evidence: tuple[EvidenceChunk, ...]


class RateLookupArgs(_Args):
    region: str
    kind: str = Field(pattern=r"^(compute|ebs_storage|gp3_iops|gp3_throughput|snapshot|egress_tiers)$")
    instance_type: str | None = None
    purchase_option: str | None = None
    volume_type: str | None = None


@dataclass
class FaultPlan:
    """TEST-ONLY fault injection. Every injected fault is recorded as an event labelled FAULT INJECTED."""

    faults: frozenset[str] = frozenset()
    fired: dict[str, int] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        unknown = set(self.faults) - FAULTS
        if unknown:
            raise ValueError(f"unknown faults: {sorted(unknown)}")

    def take(self, name: str) -> bool:
        """True when the fault should fire now (once-faults fire a single time)."""
        if name not in self.faults:
            return False
        with self._lock:
            count = self.fired.get(name, 0)
            self.fired[name] = count + 1
        return not name.endswith("_once") or count == 0


@dataclass
class AgentRuntime:
    request: AssessmentRequest
    rate_card: RateCard
    mcp: MCPClient
    gateway: ToolGateway
    search_limits: Any = None
    model: Any = None
    faults: FaultPlan = field(default_factory=FaultPlan)

    @property
    def assumptions(self) -> CostAssumptions:
        terms = tuple(sorted({36, 60, self.request.requirements.term_months}))
        return CostAssumptions(terms_months=terms, annual_storage_growth=self.request.annual_storage_growth,
                               daily_change_fraction=self.request.daily_change_fraction)


def build_gateway(request: AssessmentRequest, rate_card: RateCard, mcp: MCPClient, search_limits: Any = None,
                  model: Any = None, prior_calls: int = 0) -> ToolGateway:
    from diligence.orchestration.model_proposals import ProposalLimits, run_model_proposals
    from diligence.orchestration.tot import SearchContext, TreeOfThoughtSearch

    gateway = ToolGateway(case_id=request.case_id, budgets=request.budgets, write_policy=R3_WRITE_POLICY,
                          prior_calls=prior_calls)
    assumptions = CostAssumptions(
        terms_months=tuple(sorted({36, 60, request.requirements.term_months})),
        annual_storage_growth=request.annual_storage_growth,
        daily_change_fraction=request.daily_change_fraction,
    )

    def mcp_tool(name: str):
        return lambda args: mcp.call(name, args.model_dump())

    def tot_search(args: TotSearchArgs):
        context = SearchContext(request.requirements, rate_card, tuple(args.evidence), assumptions)
        return TreeOfThoughtSearch(context, search_limits).run(), context

    def model_proposals(args: ModelProposalArgs):
        return run_model_proposals(args.context, args.search, model, ProposalLimits())

    def tco_calculate(args: TcoArgs):
        candidate = args.candidate
        limits = derive_volume_limits(args.evidence, candidate.storage.volume_type)
        return calculate_candidate_tco(requirements=request.requirements, compute=candidate.compute,
                                       storage=candidate.storage, resilience=candidate.resilience,
                                       network=candidate.network, rate_card=rate_card, limits=limits,
                                       assumptions=assumptions)

    def capacity_check(args: CapacityArgs) -> tuple[CapacityLine, ...]:
        candidate = args.candidate
        limits = derive_volume_limits(args.evidence, candidate.storage.volume_type)
        layout = StorageLayout(config=candidate.storage, notes=(),
                               per_volume_throughput_capacity_mib_s=throughput_capacity_per_volume(candidate.storage, limits))
        return capacity_lines(request.requirements, candidate.compute.spec, candidate.compute.instance_count, layout)

    def vendor_design_check(args: VendorDesignArgs):
        design = parse_vendor_design(args.proposal_text)
        limits = (derive_volume_limits(args.evidence, design.volume_type)
                  if design.volume_type in ("gp3", "io2") else None)
        findings, basis = review_vendor_design(design, request.requirements, rate_card, limits)
        return design, findings, basis

    def rate_lookup(args: RateLookupArgs):
        if args.kind == "compute":
            return rate_card.compute_rate(args.region, args.instance_type, args.purchase_option)
        if args.kind == "ebs_storage":
            return rate_card.ebs_storage_rate(args.region, args.volume_type)
        if args.kind == "gp3_iops":
            return rate_card.gp3_iops_rate(args.region)
        if args.kind == "gp3_throughput":
            return rate_card.gp3_throughput_rate(args.region)
        if args.kind == "snapshot":
            return rate_card.snapshot_rate(args.region)
        return rate_card.internet_egress_tiers(args.region)

    for spec in (
        ToolSpec("evidence_search", "read", EvidenceSearchArgs, mcp_tool("evidence_search"),
                 "MCP: Checkpoint 3.1 hybrid retrieval"),
        ToolSpec("branch_record_put", "write", BranchRecordArgs, mcp_tool("branch_record_put"),
                 "MCP: case-scoped Tree-of-Thought branch record"),
        ToolSpec("branch_records_list", "read", CaseArgs, mcp_tool("branch_records_list"),
                 "MCP: list the case's branch records"),
        ToolSpec("tot_search", "compute", TotSearchArgs, tot_search, "bounded Tree-of-Thought search (R2)"),
        ToolSpec("model_proposals", "compute", ModelProposalArgs, model_proposals,
                 "model-proposed configurations checked by the deterministic tools (R2)"),
        ToolSpec("vendor_design_check", "compute", VendorDesignArgs, vendor_design_check,
                 "check the design a vendor proposal states against the workload (capacity, region, cost)"),
        ToolSpec("tco_calculate", "compute", TcoArgs, tco_calculate, "candidate-specific multi-term TCO"),
        ToolSpec("capacity_check", "compute", CapacityArgs, capacity_check, "required vs provisioned capacity"),
        ToolSpec("rate_lookup", "read", RateLookupArgs, rate_lookup, "read one rate from the price snapshot"),
    ):
        gateway.register(spec)
    return gateway


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))
