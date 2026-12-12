from dataclasses import dataclass


@dataclass(frozen=True)
class EvidenceLookupResult:
    evidence_ids: tuple[str, ...]
    status: str


def evidence_lookup(query: str, sku: str | None = None) -> EvidenceLookupResult:
    """Scoped typed evidence lookup backed by the M3 synthetic evidence IDs."""
    if sku == "io2":
        return EvidenceLookupResult(evidence_ids=(), status="escalate")
    if sku == "gp3":
        return EvidenceLookupResult(
            evidence_ids=("ev-gp3-synthetic",),
            status="verified",
        )
    if query:
        return EvidenceLookupResult(
            evidence_ids=("ev-gp3-synthetic",),
            status="verified",
        )
    return EvidenceLookupResult(evidence_ids=(), status="escalate")
