"""R2 domain models: structured architecture candidates, constraint results and multi-term TCO.

Every candidate carries its full configuration (provider, region, compute, storage, networking,
availability/recovery topology), required vs provisioned capacity, evidence and rate references,
pricing assumptions, calculated costs (with unknown costs listed, never silently zero) and
constraint validation results.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from diligence.domain.schemas import FrozenModel

PricingBasis = Literal["verified_public", "synthetic"]
PurchaseOption = Literal[
    "on_demand",
    "reserved_1yr_no_upfront",
    "reserved_3yr_no_upfront",
    "reserved_1yr_all_upfront",
    "reserved_3yr_all_upfront",
]
TopologyPattern = Literal[
    "single_az",
    "multi_az",
    "multi_az_cross_region_backup",
    "cross_region_warm_standby",
]
ConstraintStatus = Literal["pass", "fail", "unknown"]
CandidateStatus = Literal["feasible", "conditional", "infeasible"]


class RateReference(FrozenModel):
    rate_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    price_usd: Decimal = Field(ge=0)
    basis: PricingBasis
    source_url: str = Field(min_length=1)
    source_version: str | None = None
    retrieval_date: date | None = None
    sku: str | None = None
    begin_range: Decimal | None = None
    end_range: Decimal | None = None


class InstanceSpec(FrozenModel):
    instance_type: str = Field(min_length=1)
    vcpu: int = Field(ge=1)
    memory_gib: Decimal = Field(gt=0)
    gpu_count: int = Field(default=0, ge=0)
    gpu_memory_gib_per_gpu: Decimal | None = None
    ebs_bandwidth_mbps: Decimal | None = None
    ebs_bandwidth_burst_only: bool = False
    spec_source: str = Field(min_length=1)


class ComputeConfig(FrozenModel):
    spec: InstanceSpec
    instance_count: int = Field(ge=1)
    purchase_option: PurchaseOption = "on_demand"


class StorageConfig(FrozenModel):
    volume_type: Literal["gp3", "io2"]
    volume_count: int = Field(ge=1)
    size_gib_per_volume: int = Field(ge=1)
    provisioned_iops_per_volume: int = Field(ge=0)
    provisioned_throughput_mib_s_per_volume: int | None = Field(default=None, ge=0)

    @property
    def total_size_gib(self) -> int:
        return self.size_gib_per_volume * self.volume_count

    @property
    def total_iops(self) -> int:
        return self.provisioned_iops_per_volume * self.volume_count


class NetworkAssumptions(FrozenModel):
    internet_egress_gib_month: Decimal | None = Field(default=None, ge=0)
    replication_change_gib_month: Decimal | None = Field(default=None, ge=0)
    notes: tuple[str, ...] = ()


class ResilienceTopology(FrozenModel):
    pattern: TopologyPattern
    primary_region: str = Field(min_length=1)
    dr_region: str | None = None
    standby_compute_fraction: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    snapshot_interval_hours: Decimal | None = Field(default=None, gt=0)
    design_rpo_hours: Decimal | None = None
    design_rto_hours: Decimal | None = None
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def dr_region_matches_pattern(self) -> "ResilienceTopology":
        cross_region = self.pattern in {"multi_az_cross_region_backup", "cross_region_warm_standby"}
        if cross_region and not self.dr_region:
            raise ValueError(f"{self.pattern} requires dr_region")
        if not cross_region and self.dr_region:
            raise ValueError(f"{self.pattern} must not set dr_region")
        return self


class CapacityLine(FrozenModel):
    dimension: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    required: Decimal
    provisioned: Decimal | None

    @property
    def ratio(self) -> Decimal | None:
        if self.provisioned is None or self.required == 0:
            return None
        return self.provisioned / self.required


class ConstraintResult(FrozenModel):
    constraint: str = Field(min_length=1)
    category: Literal["capacity", "performance", "limit", "budget", "region", "compliance",
                      "availability", "recovery", "latency"]
    hard: bool = True
    status: ConstraintStatus
    detail: str = Field(min_length=1)
    evidence_ids: tuple[str, ...] = ()


class CostLine(FrozenModel):
    category: Literal["compute", "storage", "storage_performance", "backup", "network", "dr",
                      "licensing", "operations", "migration"]
    description: str = Field(min_length=1)
    status: Literal["calculated", "unknown"]
    monthly_usd: Decimal | None = Field(default=None, ge=0)
    one_time_usd: Decimal | None = Field(default=None, ge=0)
    commitment_months: int | None = Field(default=None, ge=1)
    in_run_rate: bool = True
    compute: bool = False
    grows_with_storage: bool = False
    rate_ids: tuple[str, ...] = ()
    formula: str = Field(min_length=1)
    reason_unknown: str | None = None

    @model_validator(mode="after")
    def unknown_has_reason(self) -> "CostLine":
        if self.status == "unknown" and not self.reason_unknown:
            raise ValueError("unknown cost lines must state why")
        if self.status == "calculated" and self.monthly_usd is None and self.one_time_usd is None:
            raise ValueError("calculated cost lines need an amount")
        return self


class TermTCO(FrozenModel):
    term_months: int = Field(ge=1, le=120)
    known_total_usd: Decimal = Field(ge=0)
    amortized_known_total_usd: Decimal = Field(ge=0)
    by_category_usd: dict[str, Decimal]
    unknown_items: tuple[str, ...] = ()
    committed_beyond_term_usd: Decimal = Field(default=Decimal("0"), ge=0)

    @property
    def complete(self) -> bool:
        return not self.unknown_items


class CandidateTCO(FrozenModel):
    pricing_bases: tuple[PricingBasis, ...]
    monthly_run_rate_known_usd: Decimal = Field(ge=0)
    month_one_cash_known_usd: Decimal = Field(ge=0)
    upfront_commitment_usd: Decimal = Field(default=Decimal("0"), ge=0)
    run_rate_unknown_items: tuple[str, ...] = ()
    lines: tuple[CostLine, ...]
    terms: tuple[TermTCO, ...]
    annual_storage_growth: Decimal = Field(ge=0)
    assumptions: tuple[str, ...] = ()

    def term(self, months: int) -> TermTCO:
        return next(term for term in self.terms if term.term_months == months)

    @property
    def complete(self) -> bool:
        return all(line.status == "calculated" for line in self.lines)

    @property
    def run_rate_complete(self) -> bool:
        return not self.run_rate_unknown_items


class ArchitectureCandidate(FrozenModel):
    candidate_id: str = Field(min_length=1)
    parent_id: str | None = None
    objective_profile: Literal["cost", "performance", "balanced-resilience"]
    depth: int = Field(ge=1, le=3)
    change_summary: str = Field(min_length=1)
    provider: str = "AWS"
    region: str = Field(min_length=1)
    compute: ComputeConfig
    storage: StorageConfig
    network: NetworkAssumptions
    resilience: ResilienceTopology
    capacity: tuple[CapacityLine, ...]
    evidence_ids: tuple[str, ...]
    rate_ids: tuple[str, ...]
    pricing_assumptions: tuple[str, ...]
    tco: CandidateTCO
    constraints: tuple[ConstraintResult, ...]
    objectives: dict[str, Decimal]
    scores: dict[str, Decimal]
    weighted_score: Decimal
    status: CandidateStatus
    commitment_dependency: str | None = None
    # Where the configuration came from: the deterministic search, or a model proposal that the same
    # deterministic tools sized, priced and checked (R6, OI-03). Shown in the memo and UI.
    origin: Literal["search", "model_proposal"] = "search"
