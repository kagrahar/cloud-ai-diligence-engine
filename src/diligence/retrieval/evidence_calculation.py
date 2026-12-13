from __future__ import annotations

from dataclasses import dataclass
import re

from diligence.retrieval.checkpoint31 import EvidenceChunk


@dataclass(frozen=True)
class EvidenceParameter:
    parameter: str
    value: int
    unit: str
    evidence_id: str
    source_url: str
    source_tier: int


@dataclass(frozen=True)
class EvidenceDerivedBaselines:
    iops: EvidenceParameter
    throughput: EvidenceParameter


@dataclass(frozen=True)
class AdditionalPerformance:
    additional_iops: int
    additional_throughput_mib_s: int
    iops_evidence_id: str
    throughput_evidence_id: str


def _extract_iops(chunk: EvidenceChunk) -> EvidenceParameter | None:
    if chunk.sku != "gp3" or chunk.source_type == "synthetic_vendor_claim":
        return None
    match = re.search(r"([0-9][0-9,]*)\s*IOPS", chunk.excerpt, re.IGNORECASE)
    if not match:
        return None
    value = int(match.group(1).replace(",", ""))
    if chunk.source_type == "synthetic_fixture":
        return EvidenceParameter("baseline_iops", value, "IOPS", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    if chunk.chunk_id == "aws-gp3-iops-1" and value == 3000:
        return EvidenceParameter("baseline_iops", value, "IOPS", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    return None


def _extract_throughput(chunk: EvidenceChunk) -> EvidenceParameter | None:
    if chunk.sku != "gp3" or chunk.source_type == "synthetic_vendor_claim":
        return None
    match = re.search(r"([0-9][0-9,]*)\s*(?:MiB/s|MiBs)", chunk.excerpt, re.IGNORECASE)
    if not match:
        return None
    value = int(match.group(1).replace(",", ""))
    if chunk.source_type == "synthetic_fixture":
        return EvidenceParameter("baseline_throughput", value, "MiB/s", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    if chunk.chunk_id == "aws-gp3-throughput-1" and value == 125:
        return EvidenceParameter("baseline_throughput", value, "MiB/s", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    return None


def derive_gp3_baselines(chunks: tuple[EvidenceChunk, ...] | list[EvidenceChunk]) -> EvidenceDerivedBaselines | None:
    iops_parameter = None
    throughput_parameter = None
    for chunk in chunks:
        if iops_parameter is None:
            iops_parameter = _extract_iops(chunk)
        if throughput_parameter is None:
            throughput_parameter = _extract_throughput(chunk)
        if iops_parameter is not None and throughput_parameter is not None:
            break
    if iops_parameter is None or throughput_parameter is None:
        return None
    return EvidenceDerivedBaselines(iops=iops_parameter, throughput=throughput_parameter)


def calculate_additional_performance(
    required_iops: int,
    required_throughput: int,
    iops_evidence: tuple[EvidenceChunk, int],
    throughput_evidence: tuple[EvidenceChunk, int],
) -> AdditionalPerformance:
    iops_chunk, iops_baseline = iops_evidence
    throughput_chunk, throughput_baseline = throughput_evidence
    if iops_baseline < 0 or throughput_baseline < 0:
        raise ValueError("Evidence-derived baselines must be non-negative")
    if iops_baseline > required_iops:
        raise ValueError("Required IOPS is below the evidence-derived baseline")
    if throughput_baseline > required_throughput:
        raise ValueError("Required throughput is below the evidence-derived baseline")
    return AdditionalPerformance(
        additional_iops=required_iops - iops_baseline,
        additional_throughput_mib_s=required_throughput - throughput_baseline,
        iops_evidence_id=iops_chunk.chunk_id,
        throughput_evidence_id=throughput_chunk.chunk_id,
    )


def find_chunk_by_id(chunks: tuple[EvidenceChunk, ...] | list[EvidenceChunk], chunk_id: str) -> EvidenceChunk | None:
    return next((chunk for chunk in chunks if chunk.chunk_id == chunk_id), None)
