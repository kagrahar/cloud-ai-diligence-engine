from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Units(str, Enum):
    VCPU = "vcpu"
    GIB = "GiB"
    GIB_PER_SECOND = "GiB/s"
    MIB_PER_SECOND = "MiB/s"
    IOPS = "IOPS"
    GBPS = "Gbps"
    MS = "ms"
    HOURS = "hours"
    PERCENT = "percent"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


class EvidenceTier(str, Enum):
    TIER_1 = "tier-1"
    TIER_2 = "tier-2"
    TIER_3 = "tier-3"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    PENDING = "pending"
    REJECTED = "rejected"


class MeasuredValue(FrozenModel):
    value: Decimal
    unit: Units


class WorkloadRequirements(FrozenModel):
    workload_id: str = Field(min_length=1)
    allowed_regions: tuple[str, ...] = Field(min_length=1)
    cpu_vcpu: MeasuredValue
    ram_gib: MeasuredValue
    gpu_count: int | None = Field(default=None, ge=0)
    gpu_vram_gib: MeasuredValue | None = None
    # per_gpu: every GPU must hold gpu_vram_gib (model not split across GPUs).
    # aggregate: gpu_vram_gib is the total across gpu_count GPUs; only valid when the serving stack
    # can split the model across GPUs (gpu_model_sharding_supported=True).
    gpu_memory_scope: Literal["per_gpu", "aggregate"] | None = None
    gpu_model_sharding_supported: bool | None = None
    storage_type: str | None = None
    storage_gib: MeasuredValue
    iops: MeasuredValue
    throughput_mib_s: MeasuredValue
    network_traffic_gib_per_month: MeasuredValue | None = None
    latency_ms: MeasuredValue | None = None
    availability_percent: MeasuredValue
    rto_hours: MeasuredValue
    rpo_hours: MeasuredValue
    data_sovereignty: tuple[str, ...] = ()
    budget_usd: Decimal | None = Field(default=None, ge=0)
    # How budget_usd is compared with costs (R2): per month or for the whole term_months, and on an
    # amortized basis (upfront fees spread over their commitment, as in AWS Cost Explorer's
    # amortized view) or on a cash basis (upfront fees counted when paid).
    # None = not stated by the workload: compared as monthly / amortized and reported as an open issue.
    budget_period: Literal["monthly", "term"] | None = None
    budget_cost_view: Literal["amortized", "cash"] | None = None
    upfront_cash_limit_usd: Decimal | None = Field(default=None, ge=0)
    currency: Units = Units.USD
    term_months: int = Field(ge=1, le=60)
    hard_constraints: tuple[str, ...] = ()
    preferences: tuple[str, ...] = ()
    missing_inputs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_required_units_and_conflicts(self) -> "WorkloadRequirements":
        expected = {
            "cpu_vcpu": Units.VCPU,
            "ram_gib": Units.GIB,
            "storage_gib": Units.GIB,
            "iops": Units.IOPS,
            "throughput_mib_s": Units.MIB_PER_SECOND,
            "availability_percent": Units.PERCENT,
            "rto_hours": Units.HOURS,
            "rpo_hours": Units.HOURS,
        }
        for field_name, expected_unit in expected.items():
            value = getattr(self, field_name)
            if value.unit != expected_unit:
                raise ValueError(f"{field_name} must use {expected_unit.value}, got {value.unit.value}")
        if any(getattr(self, field_name).value < 0 for field_name in (
            "cpu_vcpu", "ram_gib", "storage_gib", "iops", "throughput_mib_s",
            "availability_percent", "rto_hours", "rpo_hours",
        )):
            raise ValueError("Workload capacities and constraints must be non-negative")
        if self.cpu_vcpu.value <= 0 or self.ram_gib.value <= 0:
            raise ValueError("CPU and RAM values must be positive")
        if not self.hard_constraints:
            raise ValueError("At least one hard constraint is required")
        if self.gpu_count:
            if self.gpu_vram_gib is None:
                raise ValueError("gpu_vram_gib is required when GPU count is positive")
            if self.gpu_vram_gib.unit != Units.GIB:
                raise ValueError("gpu_vram_gib must use GiB")
        if self.rto_hours.value < 0 or self.rpo_hours.value < 0:
            raise ValueError("RTO and RPO must be non-negative")
        return self


class EvidenceRecord(FrozenModel):
    evidence_id: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    title: str = Field(min_length=1)
    section: str = Field(min_length=1)
    excerpt: str = Field(min_length=1)
    tier: EvidenceTier
    provider: str | None = None
    sku: str | None = None
    region: str | None = None
    publication_date: date
    retrieval_date: date
    version: str = Field(min_length=1)
    benchmark_conditions: dict[str, Any] = Field(default_factory=dict)
    content_hash: str = Field(min_length=1)
    verification_status: VerificationStatus


class Claim(FrozenModel):
    claim_id: str = Field(min_length=1)
    parameter: str = Field(min_length=1)
    value: MeasuredValue
    evidence_ids: tuple[str, ...] = ()
    applicability: str = Field(min_length=1)
    verification_score: Decimal = Field(ge=0, le=100)
    reasons: tuple[str, ...] = ()
    conflict_status: Literal["none", "conflicting", "unresolved"] = "none"


class CostLineItem(FrozenModel):
    category: Literal["compute", "storage", "network", "licensing", "operations", "migration", "dr"]
    amount: Decimal = Field(ge=0)
    currency: Units
    billing_period: Literal["monthly", "yearly", "one-time"]
    region: str
    effective_date: date
    rate_source: str = Field(min_length=1)


class TCOResult(FrozenModel):
    tco_id: str = Field(min_length=1)
    inputs: dict[str, Any]
    line_items: tuple[CostLineItem, ...] = ()
    monthly_total: Decimal = Field(ge=0)
    yearly_total: Decimal = Field(ge=0)
    term_months: int = Field(ge=1, le=60)
    omissions: tuple[str, ...] = ()
    rounding_policy: str = "Decimal; 2 decimal places at reporting boundary"

    @model_validator(mode="after")
    def validate_totals_are_not_negative(self) -> "TCOResult":
        if self.monthly_total < 0 or self.yearly_total < 0:
            raise ValueError("TCO totals must be non-negative")
        return self


class Candidate(FrozenModel):
    candidate_id: str = Field(min_length=1)
    parent_id: str | None = None
    objective_profile: Literal["cost", "performance", "balanced-resilience"]
    depth: int = Field(ge=0, le=3)
    topology: str = Field(min_length=1)
    quantities: dict[str, int]
    evidence_ids: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    tco: TCOResult | None = None
    objective_scores: dict[str, Decimal] = Field(default_factory=dict)
    status: Literal["pending", "feasible", "infeasible", "escalated"] = "pending"


class ReviewDecision(FrozenModel):
    decision: Literal["approve_draft", "request_revision", "escalate", "block"]
    reasons: tuple[str, ...] = ()
    affected_candidate_ids: tuple[str, ...] = ()
    affected_claim_ids: tuple[str, ...] = ()


class HumanApproval(FrozenModel):
    case_id: str
    case_version: str
    authorized_reviewer: str
    timestamp: datetime
    action: Literal["approved", "rejected", "revision_requested"]
    reason: str


class AssessmentState(FrozenModel):
    case_id: str = Field(min_length=1)
    case_version: str = Field(min_length=1)
    requirements: WorkloadRequirements
    plan: tuple[str, ...] = ()
    evidence_registry: tuple[EvidenceRecord, ...] = ()
    findings: tuple[Claim, ...] = ()
    candidates: tuple[Candidate, ...] = ()
    review: ReviewDecision | None = None
    budget_counters: dict[str, int] = Field(default_factory=dict)
    status: Literal["draft", "paused", "ready_for_human", "approved", "rejected"] = "draft"
    audit_references: tuple[str, ...] = ()
