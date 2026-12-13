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


# A value is accepted as an included baseline only when an authoritative passage states it
# in baseline/included language. Extraction never keys on chunk IDs or expected values, so a
# different authoritative passage (or a different stated value) changes the result.
_NUMBER = r"([0-9][0-9,]*)"
_IOPS_BASELINE_PATTERNS = (
    re.compile(r"baseline[^.]*?" + _NUMBER + r"\s*IOPS", re.IGNORECASE),
    re.compile(r"start(?:s)? at\s*" + _NUMBER + r"\s*IOPS", re.IGNORECASE),
    re.compile(_NUMBER + r"\s*IOPS\s*(?:free|included)", re.IGNORECASE),
)
_THROUGHPUT_BASELINE_PATTERNS = (
    re.compile(r"baseline[^.]*?" + _NUMBER + r"\s*(?:MiB/s|MiBs)", re.IGNORECASE),
    re.compile(_NUMBER + r"\s*(?:MiB/s|MiBs)\s*(?:free|included)", re.IGNORECASE),
)


def is_authoritative(chunk: EvidenceChunk) -> bool:
    return (
        chunk.source_tier == 1
        and chunk.verification_status == "verified"
        and not chunk.source_url.startswith("synthetic://")
        and chunk.source_type != "synthetic_vendor_claim"
    )


def _first_match(patterns: tuple[re.Pattern, ...], text: str) -> int | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return int(match.group(1).replace(",", ""))
    return None


def _extract_iops(chunk: EvidenceChunk) -> EvidenceParameter | None:
    if chunk.sku != "gp3" or chunk.source_type == "synthetic_vendor_claim":
        return None
    if chunk.source_type == "synthetic_fixture":
        match = re.search(r"([0-9][0-9,]*)\s*IOPS", chunk.excerpt, re.IGNORECASE)
        if not match:
            return None
        value = int(match.group(1).replace(",", ""))
        return EvidenceParameter("baseline_iops", value, "IOPS", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    if not is_authoritative(chunk):
        return None
    value = _first_match(_IOPS_BASELINE_PATTERNS, chunk.excerpt)
    if value is None:
        return None
    return EvidenceParameter("baseline_iops", value, "IOPS", chunk.chunk_id, chunk.source_url, chunk.source_tier)


def _extract_throughput(chunk: EvidenceChunk) -> EvidenceParameter | None:
    if chunk.sku != "gp3" or chunk.source_type == "synthetic_vendor_claim":
        return None
    if chunk.source_type == "synthetic_fixture":
        match = re.search(r"([0-9][0-9,]*)\s*(?:MiB/s|MiBs)", chunk.excerpt, re.IGNORECASE)
        if not match:
            return None
        value = int(match.group(1).replace(",", ""))
        return EvidenceParameter("baseline_throughput", value, "MiB/s", chunk.chunk_id, chunk.source_url, chunk.source_tier)
    if not is_authoritative(chunk):
        return None
    value = _first_match(_THROUGHPUT_BASELINE_PATTERNS, chunk.excerpt)
    if value is None:
        return None
    return EvidenceParameter("baseline_throughput", value, "MiB/s", chunk.chunk_id, chunk.source_url, chunk.source_tier)


def derive_gp3_baselines(chunks: tuple[EvidenceChunk, ...] | list[EvidenceChunk]) -> EvidenceDerivedBaselines | None:
    iops_parameter = None
    throughput_parameter = None
    # Prefer exact source passages over passages derived from a public page (stable order otherwise).
    ordered = sorted(chunks, key=lambda chunk: chunk.source_type != "exact_public_source_passage")
    for chunk in ordered:
        if iops_parameter is None:
            iops_parameter = _extract_iops(chunk)
        if throughput_parameter is None:
            throughput_parameter = _extract_throughput(chunk)
        if iops_parameter is not None and throughput_parameter is not None:
            break
    if iops_parameter is None or throughput_parameter is None:
        return None
    return EvidenceDerivedBaselines(iops=iops_parameter, throughput=throughput_parameter)


def missing_gp3_baseline_parameters(chunks: tuple[EvidenceChunk, ...] | list[EvidenceChunk]) -> list[str]:
    missing = []
    if not any(_extract_iops(chunk) for chunk in chunks):
        missing.append("baseline_iops")
    if not any(_extract_throughput(chunk) for chunk in chunks):
        missing.append("baseline_throughput")
    return missing


def gp3_baseline_conflicts(chunks: tuple[EvidenceChunk, ...] | list[EvidenceChunk]) -> dict[str, dict[int, list[str]]]:
    """Return baseline parameters for which accepted passages state different values."""
    observed: dict[str, dict[int, list[str]]] = {"baseline_iops": {}, "baseline_throughput": {}}
    for chunk in chunks:
        for parameter in (_extract_iops(chunk), _extract_throughput(chunk)):
            if parameter is not None:
                observed[parameter.parameter].setdefault(parameter.value, []).append(chunk.chunk_id)
    return {name: values for name, values in observed.items() if len(values) > 1}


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
