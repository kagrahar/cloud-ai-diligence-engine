from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping

from diligence.domain.schemas import CostLineItem, TCOResult, Units, WorkloadRequirements
from diligence.tools.sizing import gp3_capacity_sizing


CENT = Decimal("0.01")


class MissingRateError(ValueError):
    pass


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _required_rate(rates: Mapping[str, Decimal], key: str) -> Decimal:
    rate = rates.get(key)
    if rate is None:
        raise MissingRateError(f"Missing required rate: {key}")
    if rate < 0:
        raise ValueError(f"Negative rate is forbidden: {key}")
    return rate


def calculate_synthetic_tco(
    workload: WorkloadRequirements,
    rates: Mapping[str, Decimal],
    usage: Mapping[str, Decimal],
) -> TCOResult:
    """Calculate a synthetic M2 TCO. Missing rates raise; they never become zero."""
    line_items: list[CostLineItem] = []

    if "compute_hours" in usage:
        compute_hours = Decimal(str(usage["compute_hours"]))
        compute_hourly = _required_rate(rates, "compute_hourly")
        line_items.append(
            CostLineItem(
                category="compute",
                amount=_money(compute_hours * compute_hourly),
                currency=Units.USD,
                billing_period="monthly",
                region=workload.allowed_regions[0],
                effective_date=date(2026, 1, 1),
                rate_source="Synthetic M2 fixture",
            )
        )

    if "storage_gib" in usage:
        storage_gib = Decimal(str(usage["storage_gib"]))
        storage_rate = _required_rate(rates, "gp3_storage_gib_month")
        line_items.append(
            CostLineItem(
                category="storage",
                amount=_money(storage_gib * storage_rate),
                currency=Units.USD,
                billing_period="monthly",
                region=workload.allowed_regions[0],
                effective_date=date(2026, 1, 1),
                rate_source="Synthetic M2 fixture",
            )
        )

        sizing = gp3_capacity_sizing(workload.iops.value, workload.throughput_mib_s.value)
        iops_rate = _required_rate(rates, "gp3_iops_unit_month")
        throughput_rate = _required_rate(rates, "gp3_throughput_mib_s_unit_month")
        line_items.append(
            CostLineItem(
                category="storage",
                amount=_money(sizing.additional_iops * iops_rate),
                currency=Units.USD,
                billing_period="monthly",
                region=workload.allowed_regions[0],
                effective_date=date(2026, 1, 1),
                rate_source="Synthetic M2 gp3 IOPS fixture",
            )
        )
        line_items.append(
            CostLineItem(
                category="storage",
                amount=_money(sizing.additional_throughput_mib_s * throughput_rate),
                currency=Units.USD,
                billing_period="monthly",
                region=workload.allowed_regions[0],
                effective_date=date(2026, 1, 1),
                rate_source="Synthetic M2 gp3 throughput fixture",
            )
        )

    if "egress_gib" in usage:
        egress_gib = Decimal(str(usage["egress_gib"]))
        egress_rate = _required_rate(rates, "egress_gib_month")
        line_items.append(
            CostLineItem(
                category="network",
                amount=_money(egress_gib * egress_rate),
                currency=Units.USD,
                billing_period="monthly",
                region=workload.allowed_regions[0],
                effective_date=date(2026, 1, 1),
                rate_source="Synthetic M2 egress fixture",
            )
        )

    monthly_total = _money(sum((item.amount for item in line_items), Decimal("0")))
    yearly_total = _money(monthly_total * Decimal("12"))
    return TCOResult(
        tco_id=f"tco-{workload.workload_id}",
        inputs={"workload_id": workload.workload_id, "usage": dict(usage)},
        line_items=tuple(line_items),
        monthly_total=monthly_total,
        yearly_total=yearly_total,
        term_months=workload.term_months,
        omissions=("live rates", "reserved commitment", "licensing", "migration", "operations", "DR"),
    )
