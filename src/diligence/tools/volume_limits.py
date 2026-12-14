"""Evidence-derived EBS volume limits.

Limits are read from authoritative (tier-1, verified, non-synthetic) evidence passages using the
language of the passage, never from chunk IDs or expected values. A limit that no authoritative
passage states is left as None, and constraint checks that need it report "unknown".
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Iterable

from diligence.retrieval.checkpoint31 import EvidenceChunk
from diligence.retrieval.evidence_calculation import derive_gp3_baselines, is_authoritative

_NUM = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
_MAX_IOPS = re.compile(r"IOPS[^.]{0,40}?(?:up to(?: a maximum of)?|maximum of)\s*" + _NUM, re.IGNORECASE)
_MAX_THROUGHPUT = re.compile(
    r"throughput[^.]{0,40}?(?:up to(?: a maximum of)?|maximum of)\s*" + _NUM + r"\s*MiB/s", re.IGNORECASE)
_IOPS_PER_GIB = re.compile(_NUM + r"\s*IOPS per GiB", re.IGNORECASE)
_THROUGHPUT_PER_IOPS = re.compile(_NUM + r"\s*MiB/s per (?:provisioned )?IOPS", re.IGNORECASE)
_SIZE_RANGE = re.compile(r"from\s*" + _NUM + r"\s*(GiB|TiB)\s*to\s*" + _NUM + r"\s*(GiB|TiB)", re.IGNORECASE)
_MAX_THROUGHPUT_AT_IOPS = re.compile(
    r"maximum throughput[^.]{0,40}?at\s*" + _NUM + r"\s*IOPS", re.IGNORECASE)


@dataclass(frozen=True)
class LimitValue:
    value: Decimal
    unit: str
    evidence_id: str


@dataclass(frozen=True)
class VolumeLimits:
    volume_type: str
    baseline_iops: LimitValue | None = None
    baseline_throughput_mib_s: LimitValue | None = None
    max_iops: LimitValue | None = None
    max_throughput_mib_s: LimitValue | None = None
    iops_per_gib: LimitValue | None = None
    throughput_mib_s_per_iops: LimitValue | None = None
    min_size_gib: LimitValue | None = None
    max_size_gib: LimitValue | None = None
    max_throughput_at_iops: LimitValue | None = None

    def evidence_ids(self) -> tuple[str, ...]:
        ids = {limit.evidence_id for limit in self.__dict__.values() if isinstance(limit, LimitValue)}
        return tuple(sorted(ids))

    def missing(self) -> tuple[str, ...]:
        return tuple(name for name, value in self.__dict__.items() if value is None)


def _value(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _gib(value: Decimal, unit: str) -> Decimal:
    return value * 1024 if unit.lower() == "tib" else value


def derive_volume_limits(chunks: Iterable[EvidenceChunk], volume_type: str) -> VolumeLimits:
    ordered = sorted(
        (chunk for chunk in chunks if chunk.sku == volume_type and is_authoritative(chunk)),
        key=lambda chunk: (chunk.source_type != "exact_public_source_passage", chunk.chunk_id),
    )
    found: dict[str, LimitValue] = {}

    def keep(name: str, value: Decimal, unit: str, chunk: EvidenceChunk) -> None:
        found.setdefault(name, LimitValue(value, unit, chunk.chunk_id))

    for chunk in ordered:
        text = chunk.excerpt
        if match := _MAX_IOPS.search(text):
            keep("max_iops", _value(match.group(1)), "IOPS", chunk)
        if match := _MAX_THROUGHPUT.search(text):
            keep("max_throughput_mib_s", _value(match.group(1)), "MiB/s", chunk)
        if match := _IOPS_PER_GIB.search(text):
            keep("iops_per_gib", _value(match.group(1)), "IOPS/GiB", chunk)
        if match := _THROUGHPUT_PER_IOPS.search(text):
            keep("throughput_mib_s_per_iops", _value(match.group(1)), "MiB/s per IOPS", chunk)
        if match := _SIZE_RANGE.search(text):
            keep("min_size_gib", _gib(_value(match.group(1)), match.group(2)), "GiB", chunk)
            keep("max_size_gib", _gib(_value(match.group(3)), match.group(4)), "GiB", chunk)
        if match := _MAX_THROUGHPUT_AT_IOPS.search(text):
            keep("max_throughput_at_iops", _value(match.group(1)), "IOPS", chunk)

    if volume_type == "gp3":
        baselines = derive_gp3_baselines([chunk for chunk in ordered])
        if baselines is not None:
            found["baseline_iops"] = LimitValue(Decimal(baselines.iops.value), "IOPS", baselines.iops.evidence_id)
            found["baseline_throughput_mib_s"] = LimitValue(
                Decimal(baselines.throughput.value), "MiB/s", baselines.throughput.evidence_id)
    return VolumeLimits(volume_type=volume_type, **found)
