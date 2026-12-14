"""Candidate-specific, multi-term TCO from cited rates.

Every cost line cites its rate IDs and formula. A cost whose rate or driving quantity is not known
is an explicit "unknown" line with a reason; it is never treated as zero. Totals report the known
part and list the unknown items next to it.

Accounting boundaries (documented, configurable through CostAssumptions):
- 730 hours per month; costs are list prices from the rate card's basis (verified public or synthetic).
- Monthly run-rate = recurring monthly lines + upfront fees amortized over their commitment.
- Term TCO = cash paid within the term: recurring lines for each month, every upfront fee whose
  commitment starts inside the term, and one-time lines once. Recurring obligations that fall after
  the term (no-upfront reservations that outlast it) are reported separately, not added.
- Storage growth compounds yearly; billed volume size is max(provisioned, grown data); snapshot
  baselines track grown data.
- The free data-transfer tier is not applied (conservative).
- Operations and migration effort are outside R2's evidence and are always reported as unknown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import math
from typing import Callable

from diligence.domain.architecture import (
    CandidateTCO,
    ComputeConfig,
    CostLine,
    NetworkAssumptions,
    ResilienceTopology,
    StorageConfig,
    TermTCO,
)
from diligence.domain.schemas import WorkloadRequirements
from diligence.tools.pricing import HOURS_PER_MONTH, RateCard, tiered_cost
from diligence.tools.volume_limits import VolumeLimits

CENT = Decimal("0.01")
DAYS_PER_MONTH = Decimal("30")


@dataclass(frozen=True)
class CostAssumptions:
    terms_months: tuple[int, ...] = (36, 60)
    annual_storage_growth: Decimal = Decimal("0")
    daily_change_fraction: Decimal | None = None
    snapshot_retention_days: int = 7
    standby_purchase_option: str = "on_demand"

    def describe(self) -> tuple[str, ...]:
        change = ("not provided: change-driven backup and replication costs are unknown"
                  if self.daily_change_fraction is None else f"{self.daily_change_fraction * 100}% of data per day")
        return (
            "730 hours per month; AWS Price List 'GB' billing units treated as GiB (2^30 bytes)",
            f"annual storage growth {self.annual_storage_growth * 100}% (compounded yearly)",
            f"daily changed data {change}",
            f"incremental snapshot retention {self.snapshot_retention_days} days",
            "workload network_traffic_gib_per_month treated as internet egress; free tier not applied",
            "budget compared per the workload's budget_period and budget_cost_view (default: monthly, amortized); "
            "operations and migration excluded",
            "Linux/UNIX price-list rows with 'No License required' (OS licence included in the hourly rate)",
        )


@dataclass
class _Line:
    category: str
    description: str
    formula: str
    rate_ids: tuple[str, ...] = ()
    monthly: Callable[[int], Decimal] | None = None
    one_time: Decimal | None = None
    commitment_months: int | None = None
    in_run_rate: bool = True
    grows: bool = False
    reason_unknown: str | None = None
    recurring_upfront: bool = False
    compute: bool = False

    @property
    def known(self) -> bool:
        return self.reason_unknown is None


@dataclass
class _Builder:
    lines: list[_Line] = field(default_factory=list)
    bases: set[str] = field(default_factory=set)

    def add(self, line: _Line, *rates) -> None:
        for rate in rates:
            if rate is not None:
                self.bases.add(rate.basis)
        self.lines.append(line)

    def unknown(self, category: str, description: str, reason: str, in_run_rate: bool = True) -> None:
        self.lines.append(_Line(category, description, "not calculable", reason_unknown=reason, in_run_rate=in_run_rate))


def _grown_data(requirements: WorkloadRequirements, growth: Decimal) -> Callable[[int], Decimal]:
    base = requirements.storage_gib.value

    def at(month: int) -> Decimal:
        return base * (1 + growth) ** ((month - 1) // 12)

    return at


def _compute_lines(builder: _Builder, rate_card: RateCard, region: str, compute: ComputeConfig,
                   count: int, category: str, label: str, purchase_option: str) -> None:
    instance_type = compute.spec.instance_type
    rate = rate_card.compute_rate(region, instance_type, purchase_option)
    if rate is None:
        builder.lines.append(_Line(category, f"{label}: {count} x {instance_type} ({purchase_option}) in {region}",
                                   "not calculable", compute=True,
                                   reason_unknown=f"no {purchase_option} rate for {instance_type} in {region} in the price snapshot"))
        return
    hourly = rate.hourly.price_usd
    builder.add(_Line(
        category, f"{label}: {count} x {instance_type} ({purchase_option}) in {region}",
        f"{count} x {hourly} USD/h x 730 h",
        (rate.hourly.rate_id,), monthly=lambda _m: count * hourly * HOURS_PER_MONTH,
        commitment_months=rate.commitment_months, compute=True,
    ), rate.hourly)
    if rate.upfront is not None:
        upfront = rate.upfront.price_usd * count
        builder.add(_Line(
            category, f"{label}: upfront fee, {count} x {instance_type} ({purchase_option})",
            f"{count} x {rate.upfront.price_usd} USD per {rate.commitment_months}-month commitment",
            (rate.upfront.rate_id,), one_time=upfront, commitment_months=rate.commitment_months,
            recurring_upfront=True, compute=True,
        ), rate.upfront)


def _storage_lines(builder: _Builder, rate_card: RateCard, region: str, storage: StorageConfig,
                   limits: VolumeLimits, data_at: Callable[[int], Decimal], category: str, label: str) -> None:
    volume = storage.volume_type
    n = storage.volume_count
    provisioned = Decimal(storage.total_size_gib)
    rate = rate_card.ebs_storage_rate(region, volume)
    if rate is None:
        builder.unknown(category, f"{label}: {volume} storage in {region}", f"no {volume} storage rate for {region}")
    else:
        price = rate.price_usd
        builder.add(_Line(
            category, f"{label}: {volume} storage {n} x {storage.size_gib_per_volume} GiB in {region}",
            f"max(provisioned {provisioned} GiB, grown data) x {price} USD/GiB-month",
            (rate.rate_id,), monthly=lambda m: max(provisioned, data_at(m)) * price, grows=True,
        ), rate)

    perf_category = "storage_performance" if category == "storage" else category
    if volume == "gp3":
        extra = [
            ("IOPS", storage.provisioned_iops_per_volume, limits.baseline_iops, rate_card.gp3_iops_rate(region)),
            ("throughput MiB/s", storage.provisioned_throughput_mib_s_per_volume or 0,
             limits.baseline_throughput_mib_s, rate_card.gp3_throughput_rate(region)),
        ]
        for name, per_volume, baseline, perf_rate in extra:
            if baseline is None:
                builder.unknown(perf_category, f"{label}: gp3 {name} above baseline",
                                f"no authoritative evidence for the gp3 baseline {name}")
                continue
            above = max(Decimal(per_volume) - baseline.value, Decimal("0"))
            if above == 0:
                continue
            if perf_rate is None:
                builder.unknown(perf_category, f"{label}: gp3 {name} above baseline", f"no gp3 {name} rate for {region}")
                continue
            amount = above * n * perf_rate.price_usd
            builder.add(_Line(
                perf_category, f"{label}: gp3 {name} above baseline ({above} per volume x {n})",
                f"({per_volume} - baseline {baseline.value} [{baseline.evidence_id}]) x {n} x {perf_rate.price_usd}",
                (perf_rate.rate_id,), monthly=lambda _m, amount=amount: amount,
            ), perf_rate)
    else:
        tiers = rate_card.io2_iops_tiers(region)
        if tiers is None:
            builder.unknown(perf_category, f"{label}: io2 provisioned IOPS", f"no io2 IOPS tiers for {region}")
        else:
            per_volume = tiered_cost(Decimal(storage.provisioned_iops_per_volume), tiers)
            amount = per_volume * n
            builder.add(_Line(
                perf_category, f"{label}: io2 provisioned IOPS ({storage.provisioned_iops_per_volume} per volume x {n})",
                f"tiered io2 IOPS price per volume x {n}", tuple(tier.rate_id for tier in tiers),
                monthly=lambda _m, amount=amount: amount,
            ), *tiers)


def _transfer_line(builder: _Builder, category: str, description: str, rate, quantity_monthly,
                   multiplier: Decimal = Decimal("1"), reason_missing_rate: str = "") -> None:
    if rate is None:
        builder.unknown(category, description, reason_missing_rate)
        return
    builder.add(_Line(
        category, description, f"changed GiB/month x {multiplier} x {rate.price_usd} USD/GiB", (rate.rate_id,),
        monthly=lambda m: quantity_monthly(m) * multiplier * rate.price_usd, grows=True,
    ), rate)


def calculate_candidate_tco(*, requirements: WorkloadRequirements, compute: ComputeConfig,
                            storage: StorageConfig, resilience: ResilienceTopology,
                            network: NetworkAssumptions, rate_card: RateCard, limits: VolumeLimits,
                            assumptions: CostAssumptions) -> CandidateTCO:
    builder = _Builder()
    primary = resilience.primary_region
    dr = resilience.dr_region
    data_at = _grown_data(requirements, assumptions.annual_storage_growth)
    change = assumptions.daily_change_fraction

    def changed_monthly(m: int) -> Decimal:
        return data_at(m) * change * DAYS_PER_MONTH

    # Compute and storage in the primary AZ.
    _compute_lines(builder, rate_card, primary, compute, compute.instance_count, "compute", "primary compute",
                   compute.purchase_option)
    _storage_lines(builder, rate_card, primary, storage, limits, data_at, "storage", "primary")

    # Backups: a full snapshot baseline plus change-driven incremental snapshots.
    snapshot = rate_card.snapshot_rate(primary)
    if snapshot is None:
        builder.unknown("backup", f"EBS snapshots in {primary}", f"no snapshot rate for {primary}")
    else:
        builder.add(_Line(
            "backup", f"EBS snapshot baseline (full copy of data) in {primary}",
            f"grown data GiB x {snapshot.price_usd} USD/GiB-month", (snapshot.rate_id,),
            monthly=lambda m: data_at(m) * snapshot.price_usd, grows=True,
        ), snapshot)
        if change is None:
            builder.unknown("backup", "incremental snapshot storage", "daily change rate not provided")
        else:
            retention = Decimal(assumptions.snapshot_retention_days)
            builder.add(_Line(
                "backup", f"incremental snapshot storage ({assumptions.snapshot_retention_days}-day retention)",
                f"grown data x {change} x {retention} days x {snapshot.price_usd}", (snapshot.rate_id,),
                monthly=lambda m: data_at(m) * change * retention * snapshot.price_usd, grows=True,
            ), snapshot)

    pattern = resilience.pattern
    if pattern in {"multi_az", "multi_az_cross_region_backup"}:
        _compute_lines(builder, rate_card, primary, compute, compute.instance_count, "dr",
                       "second-AZ standby compute", compute.purchase_option)
        _storage_lines(builder, rate_card, primary, storage, limits, data_at, "dr", "second-AZ replica")
        description = "cross-AZ replication transfer (charged in and out)"
        if change is None:
            builder.unknown("dr", description, "daily change rate not provided")
        else:
            _transfer_line(builder, "dr", description, rate_card.intra_region_rate(primary), changed_monthly,
                           Decimal("2"), f"no intra-region transfer rate for {primary}")

    if pattern in {"multi_az_cross_region_backup", "cross_region_warm_standby"}:
        inter = rate_card.inter_region_rate(primary, dr)
        if inter is None:
            builder.unknown("dr", f"initial copy {primary} -> {dr}", f"no inter-region rate {primary} -> {dr}")
        else:
            builder.add(_Line(
                "dr", f"initial full copy {primary} -> {dr} (one-time)",
                f"data GiB x {inter.price_usd} USD/GiB", (inter.rate_id,),
                one_time=requirements.storage_gib.value * inter.price_usd, in_run_rate=False,
            ), inter)
        description = f"ongoing change transfer {primary} -> {dr}"
        if change is None:
            builder.unknown("dr", description, "daily change rate not provided")
        else:
            _transfer_line(builder, "dr", description, inter, changed_monthly,
                           reason_missing_rate=f"no inter-region rate {primary} -> {dr}")

    if pattern == "multi_az_cross_region_backup":
        dr_snapshot = rate_card.snapshot_rate(dr)
        if dr_snapshot is None:
            builder.unknown("dr", f"snapshot copies in {dr}", f"no snapshot rate for {dr}")
        else:
            builder.add(_Line(
                "dr", f"snapshot copy baseline in {dr}", f"grown data GiB x {dr_snapshot.price_usd} USD/GiB-month",
                (dr_snapshot.rate_id,), monthly=lambda m: data_at(m) * dr_snapshot.price_usd, grows=True,
            ), dr_snapshot)

    if pattern == "cross_region_warm_standby":
        standby = max(1, math.ceil(compute.instance_count * resilience.standby_compute_fraction))
        _compute_lines(builder, rate_card, dr, compute, standby, "dr", "warm-standby compute",
                       assumptions.standby_purchase_option)
        _storage_lines(builder, rate_card, dr, storage, limits, data_at, "dr", f"warm-standby replica in {dr}")

    # Network egress.
    egress = network.internet_egress_gib_month
    if egress is None:
        builder.unknown("network", "internet egress", "workload does not state monthly egress volume")
    else:
        tiers = rate_card.internet_egress_tiers(primary)
        if tiers is None:
            builder.unknown("network", "internet egress", f"no egress rates for {primary}")
        else:
            amount = tiered_cost(egress, tiers)
            builder.add(_Line(
                "network", f"internet egress {egress} GiB/month from {primary}",
                f"tiered egress price for {egress} GiB (free tier not applied)",
                tuple(tier.rate_id for tier in tiers), monthly=lambda _m: amount,
            ), *tiers)

    builder.add(_Line("licensing", "operating system licence", "0: Linux 'No License required' price rows",
                      monthly=lambda _m: Decimal("0")))
    builder.unknown("operations", "operations, monitoring and support labour",
                    "no evidence or input for operating costs in R2", in_run_rate=False)
    builder.unknown("migration", "migration effort and cut-over", "migration effort is not estimated in R2",
                    in_run_rate=False)

    return _assemble(builder, requirements, assumptions)


def _assemble(builder: _Builder, requirements: WorkloadRequirements, assumptions: CostAssumptions) -> CandidateTCO:
    lines: list[CostLine] = []
    run_rate = Decimal("0")
    month_one_cash = Decimal("0")
    upfront_commitment = Decimal("0")
    run_rate_unknown: list[str] = []
    for line in builder.lines:
        if not line.known:
            lines.append(CostLine(category=line.category, description=line.description, status="unknown",
                                  formula=line.formula, reason_unknown=line.reason_unknown,
                                  in_run_rate=line.in_run_rate, compute=line.compute))
            if line.in_run_rate:
                run_rate_unknown.append(line.description)
            continue
        monthly = line.monthly(1) if line.monthly else None
        lines.append(CostLine(
            category=line.category, description=line.description, status="calculated",
            monthly_usd=None if monthly is None else monthly.quantize(CENT),
            one_time_usd=None if line.one_time is None else line.one_time.quantize(CENT),
            commitment_months=line.commitment_months, in_run_rate=line.in_run_rate, compute=line.compute,
            grows_with_storage=line.grows, rate_ids=line.rate_ids, formula=line.formula,
        ))
        if monthly is not None:
            month_one_cash += monthly
        if line.one_time is not None:
            month_one_cash += line.one_time
            if line.recurring_upfront:
                upfront_commitment += line.one_time
        if line.in_run_rate:
            if monthly is not None:
                run_rate += monthly
            if line.recurring_upfront and line.one_time is not None:
                run_rate += line.one_time / line.commitment_months

    terms = []
    for months in sorted(set(assumptions.terms_months) | {requirements.term_months}):
        by_category: dict[str, Decimal] = {}
        beyond = Decimal("0")
        prepaid_beyond = Decimal("0")
        for line in builder.lines:
            if not line.known:
                continue
            total = Decimal("0")
            if line.monthly is not None:
                total += sum((line.monthly(m) for m in range(1, months + 1)), Decimal("0"))
                if line.commitment_months:
                    covered = math.ceil(months / line.commitment_months) * line.commitment_months
                    beyond += line.monthly(months) * (covered - months)
            if line.one_time is not None:
                purchases = math.ceil(months / line.commitment_months) if line.recurring_upfront else 1
                total += line.one_time * purchases
                if line.recurring_upfront:
                    unused = purchases * line.commitment_months - months
                    prepaid_beyond += line.one_time * unused / line.commitment_months
            by_category[line.category] = by_category.get(line.category, Decimal("0")) + total
        # Totals are rounded once from the exact sum (the M2 accounting convention); the per-category
        # figures are rounded for display and may differ from the total by a few cents in aggregate.
        exact_total = sum(by_category.values(), Decimal("0"))
        terms.append(TermTCO(
            term_months=months,
            known_total_usd=exact_total.quantize(CENT),
            amortized_known_total_usd=(exact_total - prepaid_beyond).quantize(CENT),
            by_category_usd={key: value.quantize(CENT) for key, value in sorted(by_category.items())},
            unknown_items=tuple(line.description for line in builder.lines if not line.known),
            committed_beyond_term_usd=beyond.quantize(CENT),
        ))

    return CandidateTCO(
        pricing_bases=tuple(sorted(builder.bases)),
        monthly_run_rate_known_usd=run_rate.quantize(CENT),
        month_one_cash_known_usd=month_one_cash.quantize(CENT),
        upfront_commitment_usd=upfront_commitment.quantize(CENT),
        run_rate_unknown_items=tuple(run_rate_unknown),
        lines=tuple(lines),
        terms=tuple(terms),
        annual_storage_growth=assumptions.annual_storage_growth,
        assumptions=assumptions.describe(),
    )
