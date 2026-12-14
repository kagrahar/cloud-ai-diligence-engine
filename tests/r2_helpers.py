"""Shared R2 test fixtures: a small, conspicuously labeled SYNTHETIC price snapshot.

The snapshot has the same shape as the AWS Price List snapshot written by
scripts/refresh_aws_pricing.py, but with round, made-up prices so expected costs can be computed
by hand in the tests, independently of the implementation and of live AWS prices.
"""

from __future__ import annotations

from decimal import Decimal

from diligence.domain.schemas import MeasuredValue, Units, WorkloadRequirements
from diligence.retrieval.checkpoint31 import load_evidence_chunks
from diligence.tools.pricing import RateCard

CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"
SYNTHETIC_LABEL = "SYNTHETIC TEST PRICE SNAPSHOT - NOT A LIVE QUOTE"


def _instance(region, sku, instance_type, vcpu, memory, ebs, on_demand, reserved=None, gpu=None, gpu_memory=None):
    base = {
        "SKU": sku, "Product Family": "Compute Instance", "Region Code": region, "Instance Type": instance_type,
        "vCPU": str(vcpu), "Memory": f"{memory} GiB", "GPU Memory": gpu_memory or "NA",
        "Dedicated EBS Throughput": ebs, "Currency": "USD",
    }
    if gpu:
        base["GPU"] = str(gpu)
    rows = [dict(base, TermType="OnDemand", Unit="Hrs", PricePerUnit=str(on_demand))]
    for (lease, option), (hourly, upfront) in (reserved or {}).items():
        rows.append(dict(base, TermType="Reserved", LeaseContractLength=lease, PurchaseOption=option,
                         OfferingClass="standard", Unit="Hrs", PricePerUnit=str(hourly)))
        if upfront is not None:
            rows.append(dict(base, TermType="Reserved", LeaseContractLength=lease, PurchaseOption=option,
                             OfferingClass="standard", Unit="Quantity", PricePerUnit=str(upfront)))
    return rows


def _ebs(region, prefix, gp3_storage="0.10", io2_storage="0.20"):
    def row(sku, family, volume, usage, unit, price, description=""):
        return {"SKU": f"{region}-{sku}", "TermType": "OnDemand", "Product Family": family, "Volume API Name": volume,
                "usageType": f"{prefix}{usage}", "Unit": unit, "PricePerUnit": price,
                "PriceDescription": description}
    return [
        row("GP3S", "Storage", "gp3", "EBS:VolumeUsage.gp3", "GB-Mo", gp3_storage),
        row("GP3SM", "Storage", "gp3", "EBS:VolumeUsage.MULTI_AZ_1.gp3", "GB-Mo", "9.99"),
        row("GP3I", "System Operation", "gp3", "EBS:VolumeP-IOPS.gp3", "IOPS-Mo", "0.01"),
        row("GP3T", "Provisioned Throughput", "gp3", "EBS:VolumeP-Throughput.gp3", "GiBps-mo", "51.20"),
        row("IO2S", "Storage", "io2", "EBS:VolumeUsage.io2", "GB-month", io2_storage),
        row("IO2I1", "System Operation", "io2", "EBS:VolumeP-IOPS.io2", "IOPS-Mo", "0.10",
            "$0.10 per IOPS-month provisioned (io2)"),
        row("IO2I2", "System Operation", "io2", "EBS:VolumeP-IOPS.io2.tier2", "IOPS-Mo", "0.07",
            "$0.07 per IOPS-month provisioned (io2) for 32001-64000 IOPS for a volume"),
        row("IO2I3", "System Operation", "io2", "EBS:VolumeP-IOPS.io2.tier3", "IOPS-Mo", "0.05",
            "$0.05 per IOPS-month provisioned (io2) for over 64000 IOPS for a volume"),
    ]


def _transfer(region, other):
    rows = [
        {"SKU": f"{region}-E1", "transferType": "AWS Outbound", "beginRange": "0", "endRange": "10240",
         "pricePerUnit_USD": "0.10", "description": "egress tier 1"},
        {"SKU": f"{region}-E2", "transferType": "AWS Outbound", "beginRange": "10240", "endRange": "51200",
         "pricePerUnit_USD": "0.08", "description": "egress tier 2"},
        {"SKU": f"{region}-E3", "transferType": "AWS Outbound", "beginRange": "51200", "endRange": "Inf",
         "pricePerUnit_USD": "0.06", "description": "egress tier 3"},
        {"SKU": f"{region}-X", "transferType": "InterRegion Outbound", "toRegionCode": other,
         "usageType": "X-AWS-Out-Bytes", "beginRange": "0", "endRange": "Inf", "pricePerUnit_USD": "0.02",
         "description": "inter-region"},
        {"SKU": f"{region}-XM", "transferType": "InterRegion Outbound", "toRegionCode": other,
         "usageType": "X-MultipathResilience-Out-Bytes", "beginRange": "0", "endRange": "Inf",
         "pricePerUnit_USD": "0.99", "description": "multipath (must be ignored)"},
        {"SKU": f"{region}-I", "transferType": "IntraRegion", "usageType": "DataTransfer-Regional-Bytes",
         "beginRange": "0", "endRange": "Inf", "pricePerUnit_USD": "0.01", "description": "cross-AZ"},
    ]
    return {"source_url": f"synthetic://transfer/{region}", "version": "synthetic-1", "rows": rows}


def synthetic_snapshot() -> dict:
    us = (
        _instance("us-east-1", "M6I4", "m6i.4xlarge", 16, 64, "Up to 10000 Mbps", "1.00", {
            ("3yr", "No Upfront"): ("0.50", None),
            ("1yr", "No Upfront"): ("0.70", None),
            ("3yr", "All Upfront"): ("0", "9000"),
        })
        + _instance("us-east-1", "C6I8", "c6i.8xlarge", 32, 64, "10000 Mbps", "2.00", {("3yr", "No Upfront"): ("1.00", None)})
        + _instance("us-east-1", "R6I4", "r6i.4xlarge", 16, 128, "Up to 10000 Mbps", "1.50")
        + _instance("us-east-1", "G6E12", "g6e.12xlarge", 48, 384, "20000 Mbps", "10.00", gpu=4, gpu_memory="192 GB")
        + _instance("us-east-1", "G5X12", "g5.12xlarge", 48, 192, "16000 Mbps", "5.00", gpu=4, gpu_memory="96 GB")
    )
    eu = (
        _instance("eu-west-1", "EM6I4", "m6i.4xlarge", 16, 64, "Up to 10000 Mbps", "1.10")
        + _instance("eu-west-1", "EC6I8", "c6i.8xlarge", 32, 64, "10000 Mbps", "2.20")
    )

    def region(code, prefix, instances, other, gp3_storage):
        return {
            "retrieval_date": "2026-12-14",
            "ec2": {"source_url": f"synthetic://ec2/{code}", "offer_metadata": {"Version": "synthetic-1"},
                    "rows": {"ec2": instances, "ebs": _ebs(code, prefix, gp3_storage),
                             "ebs_snapshot": [{"SKU": f"{code}-SNAP", "TermType": "OnDemand", "Unit": "GB-Mo",
                                               "PricePerUnit": "0.05", "usageType": f"{prefix}EBS:SnapshotUsage"}]}},
            "data_transfer": _transfer(code, other),
        }

    return {
        "basis": "synthetic",
        "label": SYNTHETIC_LABEL,
        "regions": {
            "us-east-1": region("us-east-1", "", us, "eu-west-1", "0.10"),
            "eu-west-1": region("eu-west-1", "EU-", eu, "us-east-1", "0.11"),
        },
    }


def synthetic_rate_card() -> RateCard:
    return RateCard(synthetic_snapshot())


def evidence():
    return tuple(load_evidence_chunks(CORPUS))


def _mv(value, unit):
    return MeasuredValue(value=Decimal(str(value)), unit=unit)


def workload(**overrides) -> WorkloadRequirements:
    """SYNTHETIC storage workload mirroring the storage fixture; overrides replace fields."""
    fields = dict(
        workload_id="r2-synthetic-storage",
        allowed_regions=("us-east-1",),
        cpu_vcpu=_mv(16, Units.VCPU),
        ram_gib=_mv(64, Units.GIB),
        storage_type="gp3",
        storage_gib=_mv(8192, Units.GIB),
        iops=_mv(6000, Units.IOPS),
        throughput_mib_s=_mv(250, Units.MIB_PER_SECOND),
        network_traffic_gib_per_month=_mv(2000, Units.GIB),
        availability_percent=_mv("99.9", Units.PERCENT),
        rto_hours=_mv(4, Units.HOURS),
        rpo_hours=_mv(1, Units.HOURS),
        data_sovereignty=("US",),
        budget_usd=Decimal("1500"),
        term_months=36,
        hard_constraints=("US data residency", "RPO <= 1 hour"),
    )
    fields.update(overrides)
    return WorkloadRequirements(**fields)
