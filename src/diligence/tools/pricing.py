"""Rate card over an AWS Price List snapshot (verified public) or a labeled synthetic snapshot.

The rate card only looks rates up; it never invents one. A rate that is not in the snapshot is
returned as None and the caller must record the cost as unknown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from diligence.domain.architecture import InstanceSpec, PricingBasis, PurchaseOption, RateReference

HOURS_PER_MONTH = Decimal("730")
MIB_PER_GIB = Decimal("1024")

# Purchase option -> (TermType, LeaseContractLength, PurchaseOption) in the AWS Price List.
_PURCHASE_TERMS: dict[str, tuple[str, str | None, str | None]] = {
    "on_demand": ("OnDemand", None, None),
    "reserved_1yr_no_upfront": ("Reserved", "1yr", "No Upfront"),
    "reserved_3yr_no_upfront": ("Reserved", "3yr", "No Upfront"),
    "reserved_1yr_all_upfront": ("Reserved", "1yr", "All Upfront"),
    "reserved_3yr_all_upfront": ("Reserved", "3yr", "All Upfront"),
}
COMMITMENT_MONTHS = {"1yr": 12, "3yr": 36}


@dataclass(frozen=True)
class ComputeRate:
    hourly: RateReference
    upfront: RateReference | None
    commitment_months: int | None


def _decimal(value: object) -> Decimal | None:
    if value in (None, "", "NA"):
        return None
    try:
        return Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return None


def _leading_number(text: str | None) -> Decimal | None:
    if not text:
        return None
    match = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)", text)
    return _decimal(match.group(1)) if match else None


class RateCard:
    """Lookups over a snapshot shaped like data/pricing/aws-public-price-snapshot.json."""

    def __init__(self, snapshot: dict) -> None:
        basis = snapshot.get("basis")
        if basis not in ("verified_public", "synthetic"):
            raise ValueError("price snapshot must declare basis 'verified_public' or 'synthetic'")
        label = str(snapshot.get("label", ""))
        if basis == "synthetic" and "SYNTHETIC" not in label.upper():
            raise ValueError("synthetic price snapshots must be conspicuously labeled SYNTHETIC")
        self.basis: PricingBasis = basis
        self.label = label
        self._regions: dict = snapshot.get("regions", {})

    # ------------------------------------------------------------------ helpers
    def regions(self) -> tuple[str, ...]:
        return tuple(sorted(self._regions))

    def _region(self, region: str) -> dict | None:
        return self._regions.get(region)

    def _ec2(self, region: str) -> dict:
        data = self._region(region)
        return data["ec2"] if data else {"rows": {"ec2": [], "ebs": [], "ebs_snapshot": []}}

    def _version(self, section: dict) -> str | None:
        metadata = section.get("offer_metadata") or {}
        return metadata.get("Version") or section.get("version")

    def _retrieval_date(self, region: str) -> date | None:
        data = self._region(region)
        if not data or not data.get("retrieval_date"):
            return None
        return date.fromisoformat(data["retrieval_date"])

    def _reference(self, region: str, section: dict, row: dict, suffix: str, description: str,
                   unit: str, price: Decimal, begin: Decimal | None = None,
                   end: Decimal | None = None) -> RateReference:
        sku = row.get("SKU")
        return RateReference(
            rate_id=f"{self.basis}:{region}:{sku}:{suffix}",
            description=description,
            unit=unit,
            price_usd=price,
            basis=self.basis,
            source_url=section.get("source_url", "unknown"),
            source_version=self._version(section),
            retrieval_date=self._retrieval_date(region),
            sku=sku,
            begin_range=begin,
            end_range=end,
        )

    # ------------------------------------------------------------------ compute
    def instance_specs(self, region: str) -> tuple[InstanceSpec, ...]:
        section = self._ec2(region)
        specs: dict[str, InstanceSpec] = {}
        for row in section["rows"]["ec2"]:
            if row.get("TermType") != "OnDemand" or row.get("Instance Type") in specs:
                continue
            vcpu = _decimal(row.get("vCPU"))
            memory = _leading_number(row.get("Memory"))
            if vcpu is None or memory is None:
                continue
            gpus = int(_decimal(row.get("GPU")) or 0)
            gpu_memory_total = _leading_number(row.get("GPU Memory"))
            per_gpu = (gpu_memory_total / gpus) if gpus and gpu_memory_total is not None else None
            ebs_text = row.get("Dedicated EBS Throughput")
            specs[row["Instance Type"]] = InstanceSpec(
                instance_type=row["Instance Type"],
                vcpu=int(vcpu),
                memory_gib=memory,
                gpu_count=gpus,
                gpu_memory_gib_per_gpu=per_gpu,
                ebs_bandwidth_mbps=_leading_number(ebs_text),
                ebs_bandwidth_burst_only=bool(ebs_text and ebs_text.strip().lower().startswith("up to")),
                spec_source=f"{section.get('source_url', 'unknown')} (SKU {row.get('SKU')})",
            )
        return tuple(sorted(specs.values(), key=lambda spec: spec.instance_type))

    def compute_rate(self, region: str, instance_type: str, purchase_option: PurchaseOption) -> ComputeRate | None:
        term_type, lease, option = _PURCHASE_TERMS[purchase_option]
        section = self._ec2(region)
        hourly = upfront = None
        for row in section["rows"]["ec2"]:
            if row.get("Instance Type") != instance_type or row.get("TermType") != term_type:
                continue
            if term_type == "Reserved" and (row.get("LeaseContractLength") != lease or row.get("PurchaseOption") != option):
                continue
            price = _decimal(row.get("PricePerUnit"))
            if price is None:
                continue
            if row.get("Unit") == "Hrs" and hourly is None:
                hourly = self._reference(region, section, row, f"{purchase_option}:hourly",
                                         f"{instance_type} {purchase_option} hourly", "USD per instance-hour", price)
            elif row.get("Unit") == "Quantity" and upfront is None:
                upfront = self._reference(region, section, row, f"{purchase_option}:upfront",
                                          f"{instance_type} {purchase_option} upfront fee", "USD per instance per term", price)
        if hourly is None:
            return None
        if option == "All Upfront" and upfront is None:
            return None
        return ComputeRate(hourly=hourly, upfront=upfront, commitment_months=COMMITMENT_MONTHS.get(lease or ""))

    # ------------------------------------------------------------------ storage
    def _ebs_row(self, region: str, volume: str, family: str, usage_prefix: str) -> dict | None:
        for row in self._ec2(region)["rows"]["ebs"]:
            usage = _usage(row)
            # Single-volume rates only: MULTI_AZ_1 rows describe a different EBS configuration.
            if "MULTI_AZ" in usage or row.get("TermType") != "OnDemand":
                continue
            if row.get("Volume API Name") == volume and row.get("Product Family") == family and usage.startswith(usage_prefix):
                if volume == "io2" and ".tier" in usage:
                    continue
                return row
        return None

    def ebs_storage_rate(self, region: str, volume: str) -> RateReference | None:
        row = self._ebs_row(region, volume, "Storage", "EBS:VolumeUsage")
        price = _decimal(row.get("PricePerUnit")) if row else None
        if row is None or price is None:
            return None
        return self._reference(region, self._ec2(region), row, "storage", f"{volume} storage", "USD per GiB-month", price)

    def gp3_iops_rate(self, region: str) -> RateReference | None:
        row = self._ebs_row(region, "gp3", "System Operation", "EBS:VolumeP-IOPS")
        price = _decimal(row.get("PricePerUnit")) if row else None
        if row is None or price is None:
            return None
        return self._reference(region, self._ec2(region), row, "iops", "gp3 provisioned IOPS above baseline",
                               "USD per IOPS-month", price)

    def gp3_throughput_rate(self, region: str) -> RateReference | None:
        row = self._ebs_row(region, "gp3", "Provisioned Throughput", "EBS:VolumeP-Throughput")
        price = _decimal(row.get("PricePerUnit")) if row else None
        if row is None or price is None:
            return None
        unit = row.get("Unit", "")
        if unit.lower().startswith("gibps"):
            price = price / MIB_PER_GIB  # the Price List quotes gp3 throughput per GiBps-month
        elif not unit.lower().startswith("mibps"):
            return None
        return self._reference(region, self._ec2(region), row, "throughput", "gp3 provisioned throughput above baseline",
                               "USD per MiB/s-month", price)

    def io2_iops_tiers(self, region: str) -> tuple[RateReference, ...] | None:
        """io2 IOPS tiers; boundaries are parsed from the Price List descriptions, never assumed."""
        section = self._ec2(region)
        tiers: list[RateReference] = []
        for row in section["rows"]["ebs"]:
            usage = _usage(row)
            if (row.get("Volume API Name") != "io2" or "MULTI_AZ" in usage
                    or not usage.startswith("EBS:VolumeP-IOPS")):
                continue
            price = _decimal(row.get("PricePerUnit"))
            text = row.get("PriceDescription", "")
            if price is None:
                continue
            between = re.search(r"for\s+([0-9,]+)\s*-\s*([0-9,]+)\s*IOPS", text)
            over = re.search(r"over\s+([0-9,]+)\s*IOPS", text)
            if ".tier" not in usage:
                begin, end = Decimal("0"), None  # end is the next tier's start
            elif between:
                begin, end = _decimal(between.group(1)) - 1, _decimal(between.group(2))
            elif over:
                begin, end = _decimal(over.group(1)), None
            else:
                return None
            tiers.append(self._reference(region, section, row, f"iops:{usage.rsplit('.', 1)[-1]}",
                                         f"io2 provisioned IOPS {text}", "USD per IOPS-month", price, begin, end))
        if not tiers:
            return None
        tiers.sort(key=lambda tier: tier.begin_range or Decimal("0"))
        resolved = []
        for index, tier in enumerate(tiers):
            end = tier.end_range
            if end is None and index + 1 < len(tiers):
                end = tiers[index + 1].begin_range
            resolved.append(tier.model_copy(update={"end_range": end}))
        return tuple(resolved)

    def snapshot_rate(self, region: str) -> RateReference | None:
        section = self._ec2(region)
        for row in section["rows"]["ebs_snapshot"]:
            price = _decimal(row.get("PricePerUnit"))
            if price is not None and row.get("TermType", "OnDemand") == "OnDemand":
                return self._reference(region, section, row, "snapshot", "EBS snapshot storage (standard tier)",
                                       "USD per GiB-month", price)
        return None

    # ------------------------------------------------------------------ data transfer
    def _transfer(self, region: str) -> tuple[dict, list[dict]]:
        data = self._region(region)
        if not data or "data_transfer" not in data:
            return {}, []
        section = data["data_transfer"]
        return section, section.get("rows", [])

    def _transfer_reference(self, region: str, section: dict, row: dict, suffix: str) -> RateReference | None:
        price = _decimal(row.get("pricePerUnit_USD"))
        if price is None:
            return None
        end = _decimal(row.get("endRange")) if row.get("endRange") not in (None, "Inf") else None
        return RateReference(
            rate_id=f"{self.basis}:{region}:{row.get('SKU')}:{suffix}",
            description=row.get("description") or suffix,
            unit="USD per GiB",
            price_usd=price,
            basis=self.basis,
            source_url=section.get("source_url", "unknown"),
            source_version=section.get("version"),
            retrieval_date=self._retrieval_date(region),
            sku=row.get("SKU"),
            begin_range=_decimal(row.get("beginRange")),
            end_range=end,
        )

    def internet_egress_tiers(self, region: str) -> tuple[RateReference, ...] | None:
        section, rows = self._transfer(region)
        tiers = [self._transfer_reference(region, section, row, f"egress:{row.get('beginRange')}")
                 for row in rows if row.get("transferType") == "AWS Outbound"]
        tiers = [tier for tier in tiers if tier is not None]
        return tuple(sorted(tiers, key=lambda tier: tier.begin_range or Decimal("0"))) or None

    def inter_region_rate(self, region: str, to_region: str) -> RateReference | None:
        section, rows = self._transfer(region)
        for row in rows:
            if (row.get("transferType") == "InterRegion Outbound" and row.get("toRegionCode") == to_region
                    and "MultipathResilience" not in (row.get("usageType") or "")):
                return self._transfer_reference(region, section, row, f"interregion:{to_region}")
        return None

    def intra_region_rate(self, region: str) -> RateReference | None:
        section, rows = self._transfer(region)
        for row in rows:
            if row.get("transferType") == "IntraRegion" and "Regional-Bytes" in (row.get("usageType") or ""):
                return self._transfer_reference(region, section, row, "intraregion")
        return None


def _usage(row: dict) -> str:
    """usageType without the regional prefix (e.g. 'EU-EBS:VolumeUsage.gp3' -> 'EBS:VolumeUsage.gp3')."""
    usage = row.get("usageType", "")
    index = usage.find("EBS:")
    return usage[index:] if index >= 0 else usage


def tiered_cost(quantity: Decimal, tiers: tuple[RateReference, ...]) -> Decimal:
    """Price a monthly quantity against contiguous [begin, end) tiers."""
    total = Decimal("0")
    for tier in tiers:
        begin = tier.begin_range or Decimal("0")
        end = tier.end_range
        if quantity <= begin:
            break
        upper = quantity if end is None else min(quantity, end)
        total += (upper - begin) * tier.price_usd
    return total
