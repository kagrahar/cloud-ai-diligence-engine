"""Independent reference TCO for R5 financial-accuracy scoring.

This module is the evaluation's "spreadsheet": it recomputes the monthly cost of a configuration
directly from the raw AWS price-list rows in the snapshot file. It deliberately imports nothing
from ``diligence.tools``, ``diligence.domain.architecture`` or the agents, so an error in the
implementation under test cannot be copied into the reference.

Reference specification (written for R5, from AWS public pricing semantics):

- 730 hours per month (AWS Pricing Calculator convention).
- Compute: Linux, shared tenancy rows already filtered in the snapshot.
  * on_demand: OnDemand hourly price x 730 x instance count.
  * reserved_<1yr|3yr>_no_upfront: standard Reserved "No Upfront" hourly price x 730 x count.
  * reserved_<1yr|3yr>_all_upfront: standard Reserved "All Upfront" upfront fee x count, spread over
    12 or 36 months in the run-rate (amortized view), plus its hourly price (normally 0).
- gp3: storage GiB-month rate x provisioned GiB; IOPS above the documented 3,000 baseline per
  volume x IOPS-month rate; MiB/s above the documented 125 MiB/s baseline per volume x
  (GiBps-month rate / 1024). io2: storage rate plus tiered IOPS-month rates (0-32,000; 32,001-64,000;
  above 64,000) per volume.
- Snapshot baseline: the workload's data GiB x snapshot GB-month rate (one full copy). Incremental
  snapshots need a daily change rate and are not referenced (unknown, as in the system).
- Internet egress: the workload's monthly GiB through the "AWS Outbound / External" tiers; the free
  tier is not applied. No traffic stated -> unknown.
- multi_az: a second-AZ copy of the primary compute, storage and performance with the same purchase
  option.
- multi_az_cross_region_backup (R6): multi_az plus one full snapshot copy of the data in the DR region
  (data GiB x the DR region's snapshot GB-month rate).
- cross_region_warm_standby (R6, OI-10): ceil(instance count x standby fraction), at least one,
  On-Demand instances of the same type in the DR region (the documented standby purchase option),
  plus a full replica of the primary volumes in the DR region at DR-region rates.
- Cross-region data transfer (R6.1, OI-13): the initial full copy of the data to the DR region is a one-time
  charge: data GiB x the source region's standard inter-region outbound rate to the DR region (the price row
  whose usageType ends in "-AWS-Out-Bytes", unit GB; the price list's GB is applied to the workload's GiB, the
  same unit assumption as every other storage line). It is outside the monthly run-rate and counted once in each
  36/60-month total (it is not a commitment and does not renew). Verified against the snapshot row
  USE1-USW2-AWS-Out-Bytes, "$0.02 per GB - US East (Northern Virginia) data transfer to US West (Oregon)".
  Ongoing change transfer needs a daily change rate and stays unknown, not priced. (R6 listed the initial copy as
  unknown; R6 scores are preserved and the corrected rescoring is a separate analysis.)
- Rounding: full precision, rounded half-up to cents once per total. This is the convention of the
  independent M2 spreadsheet baseline (evals/m2_tco_spreadsheet_baseline.json: one formula, then
  ROUND_HALF_UP to 2 decimals). Totals of cent-rounded lines are reported as well, because a reader
  who adds the displayed lines gets that figure.
- Components the system under test declares unknown (for example gp3 performance lines when the
  baseline evidence is missing) can be excluded by name, so both sides compare the same known
  components; the excluded names are reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
import json
from math import ceil
from pathlib import Path
import re

HOURS_PER_MONTH = Decimal("730")
GP3_BASELINE_IOPS = 3000
GP3_BASELINE_MIB_S = 125
CENT = Decimal("0.01")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class ReferenceCost:
    supported: bool = True
    unsupported: list[str] = field(default_factory=list)
    lines: list[dict] = field(default_factory=list)  # {item, monthly, upfront, commitment_months}
    unknown: list[str] = field(default_factory=list)
    one_time: list[dict] = field(default_factory=list)  # {item, amount}: paid once, outside the run-rate (R6.1)

    def add_one_time(self, item: str, amount: Decimal) -> None:
        self.one_time.append({"item": item, "amount": _cents(amount), "amount_exact": amount})

    def _one_time_total(self, per_line_cents: bool) -> Decimal:
        return sum((line["amount" if per_line_cents else "amount_exact"] for line in self.one_time), Decimal("0"))

    def add(self, item: str, monthly: Decimal = Decimal("0"), upfront: Decimal = Decimal("0"),
            commitment_months: int | None = None) -> None:
        self.lines.append({"item": item, "monthly": _cents(monthly), "upfront": _cents(upfront),
                           "commitment_months": commitment_months, "monthly_exact": monthly})

    def _upfront_cash(self, months: int) -> Decimal:
        return sum((line["upfront"] * ceil(months / line["commitment_months"]) for line in self.lines
                    if line["upfront"] and line["commitment_months"]), Decimal("0"))

    def _amortized(self, per_line_cents: bool) -> Decimal:
        parts = [line["upfront"] / line["commitment_months"] for line in self.lines
                 if line["upfront"] and line["commitment_months"]]
        return sum(((_cents(part) if per_line_cents else part) for part in parts), Decimal("0"))

    @property
    def monthly_run_rate(self) -> Decimal:
        """Recurring charges plus upfront fees spread over their commitment (amortized view), rounded once."""
        return _cents(sum((line["monthly_exact"] for line in self.lines), Decimal("0")) + self._amortized(False))

    @property
    def monthly_run_rate_per_line_cents(self) -> Decimal:
        return sum((line["monthly"] for line in self.lines), Decimal("0")) + self._amortized(True)

    def term_cash(self, months: int) -> Decimal:
        """Cash paid within a term with no growth: recurring x months plus every upfront fee whose
        commitment starts within the term (commitments renew when they expire); rounded once."""
        return _cents(sum((line["monthly_exact"] for line in self.lines), Decimal("0")) * months
                      + self._upfront_cash(months) + self._one_time_total(False))

    def term_cash_per_line_cents(self, months: int) -> Decimal:
        return (sum((line["monthly"] for line in self.lines), Decimal("0")) * months + self._upfront_cash(months)
                + self._one_time_total(True))

    def as_dict(self) -> dict:
        return {
            "supported": self.supported,
            "unsupported": list(self.unsupported),
            "unknown": list(self.unknown),
            "lines": [{"item": line["item"], "monthly": str(line["monthly"]), "upfront": str(line["upfront"]),
                       "commitment_months": line["commitment_months"]} for line in self.lines],
            "one_time": [{"item": line["item"], "amount": str(line["amount"])} for line in self.one_time],
            "monthly_run_rate": str(self.monthly_run_rate),
            "monthly_run_rate_per_line_cents": str(self.monthly_run_rate_per_line_cents),
            "term_cash": {str(m): str(self.term_cash(m)) for m in (36, 60)},
            "term_cash_per_line_cents": {str(m): str(self.term_cash_per_line_cents(m)) for m in (36, 60)},
        }


@lru_cache(maxsize=4)
def _snapshot(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


class PriceBook:
    """Look-ups over the raw price rows (independent of diligence.tools.pricing)."""

    def __init__(self, snapshot_path: str | Path):
        self.data = _snapshot(str(Path(snapshot_path).resolve()))

    def _region(self, region: str) -> dict:
        regions = self.data["regions"]
        if region not in regions:
            raise LookupError(f"region {region} is not in the price snapshot")
        return regions[region]

    def ec2(self, region: str, instance_type: str, purchase_option: str) -> tuple[Decimal, Decimal, int | None]:
        """(hourly, upfront fee, commitment months) for one instance."""
        rows = [row for row in self._region(region)["ec2"]["rows"]["ec2"] if row.get("Instance Type") == instance_type]
        if not rows:
            raise LookupError(f"{instance_type} has no price rows in {region}")
        if purchase_option == "on_demand":
            hourly = [row for row in rows if row["TermType"] == "OnDemand" and row["Unit"] == "Hrs"]
            if len(hourly) != 1:
                raise LookupError(f"{instance_type} on-demand rows in {region}: {len(hourly)}")
            return Decimal(hourly[0]["PricePerUnit"]), Decimal("0"), None
        parts = purchase_option.split("_")  # reserved_3yr_all_upfront
        if len(parts) != 4 or parts[0] != "reserved":
            raise LookupError(f"unknown purchase option {purchase_option}")
        lease, upfront_kind = parts[1], parts[2]
        option = {"no": "No Upfront", "all": "All Upfront"}[upfront_kind]
        months = {"1yr": 12, "3yr": 36}[lease]
        matching = [row for row in rows if row["TermType"] == "Reserved" and row.get("LeaseContractLength") == lease
                    and row.get("PurchaseOption") == option and row.get("OfferingClass") == "standard"]
        hourly = [row for row in matching if row["Unit"] == "Hrs"]
        fee = [row for row in matching if row["Unit"] == "Quantity"]
        if len(hourly) != 1:
            raise LookupError(f"{instance_type} {purchase_option} hourly rows in {region}: {len(hourly)}")
        upfront = Decimal(fee[0]["PricePerUnit"]) if fee else Decimal("0")
        return Decimal(hourly[0]["PricePerUnit"]), upfront, months

    def ebs(self, region: str, usage_type: str) -> Decimal:
        # usageType carries a region prefix outside us-east-1, e.g. "EU-EBS:VolumeUsage.gp3".
        pattern = re.compile(r"^(?:[A-Z0-9]+-)?" + re.escape(usage_type) + "$")
        rows = [row for row in self._region(region)["ec2"]["rows"]["ebs"] if pattern.match(row.get("usageType", ""))]
        if len(rows) != 1:
            raise LookupError(f"EBS {usage_type} rows in {region}: {len(rows)}")
        return Decimal(rows[0]["PricePerUnit"])

    def snapshot_rate(self, region: str) -> Decimal:
        rows = self._region(region)["ec2"]["rows"]["ebs_snapshot"]
        if len(rows) != 1:
            raise LookupError(f"snapshot rows in {region}: {len(rows)}")
        return Decimal(rows[0]["PricePerUnit"])

    def inter_region_outbound(self, region: str, to_region: str) -> Decimal:
        """Standard inter-region transfer out of ``region`` to ``to_region``, per GB (usageType *-AWS-Out-Bytes)."""
        rows = [row for row in self._region(region)["data_transfer"]["rows"]
                if row["transferType"] == "InterRegion Outbound" and row.get("toRegionCode") == to_region
                and row.get("usageType", "").endswith("-AWS-Out-Bytes") and row.get("unit") == "GB"]
        if len(rows) != 1:
            raise LookupError(f"standard inter-region rows {region} -> {to_region}: {len(rows)}")
        return Decimal(rows[0]["pricePerUnit_USD"])

    def egress_tiers(self, region: str) -> list[tuple[Decimal, Decimal | None, Decimal]]:
        rows = [row for row in self._region(region)["data_transfer"]["rows"]
                if row["transferType"] == "AWS Outbound" and row["toLocation"] == "External"]
        if not rows:
            raise LookupError(f"no internet egress rows in {region}")
        tiers = []
        for row in rows:
            end = None if row["endRange"] == "Inf" else Decimal(row["endRange"])
            tiers.append((Decimal(row["beginRange"]), end, Decimal(row["pricePerUnit_USD"])))
        return sorted(tiers, key=lambda tier: tier[0])


def _tiered(quantity: Decimal, tiers: list[tuple[Decimal, Decimal | None, Decimal]]) -> Decimal:
    total = Decimal("0")
    for begin, end, price in tiers:
        if quantity <= begin:
            break
        upper = quantity if end is None else min(quantity, end)
        total += (upper - begin) * price
    return total


def _io2_iops_cost(iops: int, book: PriceBook, region: str) -> Decimal:
    tiers = [(0, 32000, book.ebs(region, "EBS:VolumeP-IOPS.io2")),
             (32000, 64000, book.ebs(region, "EBS:VolumeP-IOPS.io2.tier2")),
             (64000, None, book.ebs(region, "EBS:VolumeP-IOPS.io2.tier3"))]
    total = Decimal("0")
    for begin, end, price in tiers:
        if iops <= begin:
            break
        upper = iops if end is None else min(iops, end)
        total += Decimal(upper - begin) * price
    return total


def _storage_lines(cost: ReferenceCost, book: PriceBook, region: str, storage: dict, prefix: str) -> None:
    volume = storage["volume_type"]
    count = int(storage["volume_count"])
    size = int(storage["size_gib_per_volume"])
    iops = int(storage["provisioned_iops_per_volume"])
    throughput = storage.get("provisioned_throughput_mib_s_per_volume")
    if volume == "gp3":
        cost.add(f"{prefix}gp3 storage", book.ebs(region, "EBS:VolumeUsage.gp3") * size * count)
        cost.add(f"{prefix}gp3 IOPS above baseline",
                 book.ebs(region, "EBS:VolumeP-IOPS.gp3") * max(0, iops - GP3_BASELINE_IOPS) * count)
        per_mib = book.ebs(region, "EBS:VolumeP-Throughput.gp3") / 1024
        cost.add(f"{prefix}gp3 throughput above baseline",
                 per_mib * max(0, int(throughput or 0) - GP3_BASELINE_MIB_S) * count)
    elif volume == "io2":
        cost.add(f"{prefix}io2 storage", book.ebs(region, "EBS:VolumeUsage.io2") * size * count)
        cost.add(f"{prefix}io2 IOPS", _io2_iops_cost(iops, book, region) * count)
    else:
        cost.supported = False
        cost.unsupported.append(f"volume type {volume} is outside the reference")


def reference_cost(configuration: dict, workload: dict, snapshot_path: str | Path,
                   exclude: tuple[str, ...] = ()) -> ReferenceCost:
    """Reference monthly cost of one configuration.

    ``configuration`` uses the candidate field names (region, compute{spec{instance_type},
    instance_count, purchase_option}, storage{...}, resilience{pattern}); ``workload`` is the raw
    workload input (storage_gib, network_traffic_gib_per_month).
    """
    cost = ReferenceCost()
    book = PriceBook(snapshot_path)
    try:
        region = configuration["region"]
        compute = configuration["compute"]
        instance_type = compute["spec"]["instance_type"]
        count = int(compute["instance_count"])
        option = compute.get("purchase_option", "on_demand")
        pattern = configuration.get("resilience", {}).get("pattern", "single_az")
        if pattern not in ("single_az", "multi_az", "multi_az_cross_region_backup", "cross_region_warm_standby"):
            cost.supported = False
            cost.unsupported.append(f"resilience pattern {pattern} is outside the reference")
            return cost

        second_az = pattern in ("multi_az", "multi_az_cross_region_backup")
        copies = [("", 1)] + ([("second-AZ ", 1)] if second_az else [])
        for prefix, _ in copies:
            hourly, upfront, months = book.ec2(region, instance_type, option)
            cost.add(f"{prefix}compute {count} x {instance_type} {option}", hourly * HOURS_PER_MONTH * count,
                     upfront * count, months)
            _storage_lines(cost, book, region, configuration["storage"], prefix)

        data_gib = Decimal(str(workload["storage_gib"]["value"]))
        cost.add("snapshot baseline (full copy of data)", book.snapshot_rate(region) * data_gib)
        cost.unknown.append("incremental snapshots (no daily change rate)")

        if pattern in ("multi_az_cross_region_backup", "cross_region_warm_standby"):
            dr_region = configuration["resilience"]["dr_region"]
            if not dr_region or dr_region == region:
                raise ValueError(f"{pattern} needs a DR region different from {region}")
            cost.add_one_time(f"initial full copy {region} -> {dr_region} (one-time)",
                              book.inter_region_outbound(region, dr_region) * data_gib)
            cost.unknown.append(f"ongoing change transfer {region} -> {dr_region} (no daily change rate)")
            if pattern == "multi_az_cross_region_backup":
                cost.add(f"DR snapshot copy in {dr_region}", book.snapshot_rate(dr_region) * data_gib)
            else:
                fraction = Decimal(str(configuration["resilience"].get("standby_compute_fraction", "0.5")))
                standby = max(1, ceil(Decimal(count) * fraction))
                hourly, _upfront, _months = book.ec2(dr_region, instance_type, "on_demand")
                cost.add(f"warm-standby compute {standby} x {instance_type} on_demand in {dr_region}",
                         hourly * HOURS_PER_MONTH * standby)
                _storage_lines(cost, book, dr_region, configuration["storage"], "warm-standby ")

        traffic = workload.get("network_traffic_gib_per_month")
        if traffic is None:
            cost.unknown.append("internet egress (no traffic stated)")
        else:
            cost.add("internet egress", _tiered(Decimal(str(traffic["value"])), book.egress_tiers(region)))
    except (LookupError, KeyError, TypeError, ValueError) as error:
        cost.supported = False
        cost.unsupported.append(str(error))
    if exclude:
        kept = [line for line in cost.lines if not any(name.lower() in line["item"].lower() for name in exclude)]
        cost.unknown += [f"excluded (unknown in the system under test): {line['item']}"
                         for line in cost.lines if line not in kept]
        cost.lines = kept
        kept_once = [line for line in cost.one_time if not any(name.lower() in line["item"].lower() for name in exclude)]
        cost.unknown += [f"excluded (unknown in the system under test): {line['item']}"
                         for line in cost.one_time if line not in kept_once]
        cost.one_time = kept_once
    return cost
