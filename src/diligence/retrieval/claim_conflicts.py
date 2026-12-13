from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TechnicalParameters:
    iops: int
    throughput_mib_s: int


@dataclass(frozen=True)
class ClaimDiscrepancy:
    parameter: str
    vendor_value: int
    authoritative_value: int
    unit: str
    vendor_evidence_id: str
    authoritative_evidence_id: str
    vendor_source_url: str
    authoritative_source_url: str
    severity: str


def extract_claim_parameters(text: str) -> TechnicalParameters:
    iops_match = re.search(r"([0-9][0-9,]*)\s*IOPS", text, re.IGNORECASE)
    throughput_match = re.search(r"([0-9][0-9,]*)\s*(?:MiB/s|MiBs)", text, re.IGNORECASE)
    if not iops_match or not throughput_match:
        raise ValueError("Vendor claim must explicitly contain IOPS and MiB/s values")
    return TechnicalParameters(
        iops=int(iops_match.group(1).replace(",", "")),
        throughput_mib_s=int(throughput_match.group(1).replace(",", "")),
    )


def compare_vendor_claim(
    vendor_text: str,
    vendor_evidence_id: str,
    vendor_source_url: str,
    authoritative_iops: int,
    authoritative_throughput_mib_s: int,
    authoritative_evidence_id: str,
    authoritative_source_url: str,
) -> tuple[ClaimDiscrepancy, ...]:
    vendor = extract_claim_parameters(vendor_text)
    discrepancies: list[ClaimDiscrepancy] = []
    if vendor.iops != authoritative_iops:
        discrepancies.append(
            ClaimDiscrepancy(
                parameter="baseline_iops",
                vendor_value=vendor.iops,
                authoritative_value=authoritative_iops,
                unit="IOPS",
                vendor_evidence_id=vendor_evidence_id,
                authoritative_evidence_id=authoritative_evidence_id,
                vendor_source_url=vendor_source_url,
                authoritative_source_url=authoritative_source_url,
                severity="high",
            )
        )
    if vendor.throughput_mib_s != authoritative_throughput_mib_s:
        discrepancies.append(
            ClaimDiscrepancy(
                parameter="baseline_throughput",
                vendor_value=vendor.throughput_mib_s,
                authoritative_value=authoritative_throughput_mib_s,
                unit="MiB/s",
                vendor_evidence_id=vendor_evidence_id,
                authoritative_evidence_id=authoritative_evidence_id,
                vendor_source_url=vendor_source_url,
                authoritative_source_url=authoritative_source_url,
                severity="high",
            )
        )
    return tuple(discrepancies)
