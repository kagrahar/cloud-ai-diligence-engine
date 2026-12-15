"""Evidence Researcher (R3): retrieve, validate applicability, find missing parameters and conflicts.

Retrieval goes through the MCP server, which runs the Checkpoint 3.1 hybrid retriever. Queries are
built from the evidence needs in the supervisor's plan (the workload's own storage type, stated
availability, RTO, latency and GPU requirements); there are no per-workload hardcoded queries.

Applicability (a passage supports a need only if all hold):
- the retriever accepted it (right SKU, Tier 1, verified, not synthetic);
- its text is about the need (need-specific terms);
- its source is on the allowlist and no older than the run's maximum evidence age;
- it carries no instruction-injection pattern (otherwise it is quarantined).

Conflicts: numeric baseline/maximum claims in vendor-proposal statements and in non-authoritative
retrieved passages are compared with the values derived from accepted authoritative passages. The
claim type of each number comes from the nearest qualifier in its own clause ("baseline of 3,000
IOPS ... up to 16,000 IOPS" yields one baseline and one maximum claim). A measured value reported with
test conditions (benchmark, I/O size, queue depth) is not a specification: a disagreement is recorded
as unresolved rather than overruled by the documentation.
"""

from __future__ import annotations

from decimal import Decimal
import re

from diligence.agents.runtime import AgentRuntime
from diligence.agents.state import (
    AssessmentRun,
    EvidenceFinding,
    MissingParameter,
    RetrievedPassage,
    SourceConflict,
    VendorClaim,
)
from diligence.retrieval.checkpoint31 import EvidenceChunk
from diligence.safety.guardrails import M6Guardrails
from diligence.tools.volume_limits import derive_volume_limits

AGENT = "evidence_researcher"

# need -> (query template, terms that make a passage relevant, missing-parameter resolution, needed for)
NEED_TEMPLATES = {
    "baseline_performance": ("{sku} volume baseline IOPS and throughput included in the storage price",
                             ("baseline", "included"), "public_documentation", "storage performance sizing and cost"),
    "volume_limits": ("{sku} volume size range and maximum IOPS and throughput limits",
                      ("size", "maximum", "up to", "range", "tib"), "public_documentation", "volume layout"),
    "availability": ("Amazon EBS and EC2 service level agreement availability {availability} percent",
                     ("availability", "service level", "sla", "uptime"), "public_documentation",
                     "availability constraint"),
    "recovery_time": ("EBS snapshot restore time and recovery time for {sku} volumes",
                      ("restore", "recovery time", "rto"), "benchmark_or_measurement", "RTO constraint"),
    "latency": ("{sku} volume I/O latency in milliseconds", ("latency", "millisecond"),
                "benchmark_or_measurement", "latency constraint"),
    "gpu_memory": ("GPU instance memory per GPU for inference", ("gpu",), "public_documentation",
                   "GPU memory constraint"),
}

_NUMBER = r"([0-9][0-9,]*(?:\.[0-9]+)?)"


def need_key(need: str) -> tuple[str, str | None]:
    """'baseline_performance:gp3' -> ('baseline_performance', 'gp3')."""
    name, _, sku = need.partition(":")
    return name, sku or None


def _chunk(passage: RetrievedPassage) -> EvidenceChunk:
    return EvidenceChunk(
        chunk_id=passage.evidence_id, document_id=passage.evidence_id, document_title=passage.document_title,
        section=passage.section, source_url=passage.source_url, source_tier=passage.source_tier,
        provider=passage.provider, sku=passage.sku, region=passage.region, retrieval_date=passage.retrieval_date,
        publication_date=passage.publication_date, excerpt=passage.excerpt,
        verification_status=passage.verification_status, source_type=passage.source_type,
        content_hash=passage.content_hash,
    )


def accepted_chunks(finding: EvidenceFinding) -> tuple[EvidenceChunk, ...]:
    """Applicable passages as EvidenceChunks (deduplicated), for the deterministic tools."""
    seen, chunks = set(), []
    for passage in finding.passages:
        if passage.evidence_id in finding.accepted_evidence_ids and passage.evidence_id not in seen:
            seen.add(passage.evidence_id)
            chunks.append(_chunk(passage))
    return tuple(chunks)


_CLAUSE_BREAK = re.compile(r"[;()\[\]]|,\s|\s(?:but|while|whereas|although)\s")
_KIND = re.compile(r"\b(baseline|included|includes|include|up to|maximum|max)\b")
_MEASUREMENT = re.compile(r"\bbenchmark|\bmeasured\b|\bqueue depth\b|\bblock size\b|\b\d+\s*ki?b\s+(?:i/o|io|block)"
                          r"|\bfio\b|\blab test")


def _kind(word: str) -> str:
    return "baseline" if word in ("baseline", "included", "includes", "include") else "max"


def _claims_in(text: str) -> list[tuple[str, Decimal, str]]:
    """(parameter, value, unit) numeric claims about baseline or maximum IOPS/throughput.

    Each number takes the nearest qualifier before it in the same clause (or, failing that, the first
    one after it); a number with no qualifier in its clause is a configuration value, not a claim.
    """
    claims = []
    for clause in _CLAUSE_BREAK.split(text.lower()):
        qualifiers = [(m.start(), _kind(m.group(1))) for m in _KIND.finditer(clause)]
        if not qualifiers:
            continue
        for pattern, suffix, unit in ((_NUMBER + r"\s*iops", "iops", "IOPS"),
                                      (_NUMBER + r"\s*mib/s", "throughput_mib_s", "MiB/s")):
            for match in re.finditer(pattern, clause):
                before = [kind for position, kind in qualifiers if position < match.start()]
                kind = before[-1] if before else qualifiers[0][1]
                claims.append((f"{kind}_{suffix}", Decimal(match.group(1).replace(",", "")), unit))
    return claims


def is_measurement(text: str) -> bool:
    return _MEASUREMENT.search(text.lower()) is not None


def _claim_sku(text: str, default: str) -> str:
    match = re.search(r"\b(gp2|gp3|io1|io2)\b", text.lower())
    return match.group(1) if match else default


class EvidenceResearcher:
    name = AGENT

    def __init__(self, guardrails: M6Guardrails | None = None) -> None:
        self.guardrails = guardrails or M6Guardrails()

    def queries_for(self, run: AssessmentRun) -> list[tuple[str, str, str]]:
        """(need, sku, query) for every evidence need in the plan."""
        requirements = run.request.requirements
        default_sku = run.plan.volume_types[0]
        values = {"availability": requirements.availability_percent.value}
        planned = []
        for need in run.plan.evidence_needs:
            name, sku = need_key(need)
            sku = sku or default_sku
            template = NEED_TEMPLATES[name][0]
            planned.append((need, sku, template.format(sku=sku, **values)))
        return planned

    def _applicability(self, need: str, item: dict, as_of, max_age: int) -> tuple[bool, str | None]:
        name, _ = need_key(need)
        if not item["accepted"]:
            return False, item["rejection_reason"] or "rejected by the retriever"
        terms = NEED_TEMPLATES[name][1]
        if not any(term in item["excerpt"].lower() for term in terms):
            return False, f"passage does not address the {name} need"
        if not self.guardrails.validate_source(item["source_url"], effective_date=item["retrieval_date"],
                                               current_date=as_of.isoformat(), max_age_days=max_age):
            return False, "source not on the allowlist or older than the maximum evidence age"
        return True, None

    def run(self, run: AssessmentRun, runtime: AgentRuntime, revision: int = 0) -> EvidenceFinding:
        request = run.request
        passages: list[RetrievedPassage] = []
        quarantined: set[str] = set()
        queries = []
        for need, sku, query in self.queries_for(run):
            queries.append(query)
            payload = runtime.gateway.call(AGENT, "evidence_search", case_id=request.case_id, query=query,
                                           sku=sku, limit=5)
            for item in payload["results"]:
                applicable, rejection = self._applicability(need, item, request.as_of,
                                                            request.budgets.max_evidence_age_days)
                if self.guardrails.validate_document(item["excerpt"]).status == "block":
                    quarantined.add(item["chunk_id"])
                    applicable, rejection = False, "quarantined: instruction-injection pattern in source text"
                passages.append(RetrievedPassage(
                    evidence_id=item["chunk_id"], query=query, need=need, document_title=item["document_title"],
                    section=item["section"], source_url=item["source_url"], source_tier=item["source_tier"],
                    provider=item["provider"], sku=item["sku"], region=item["region"],
                    retrieval_date=item["retrieval_date"], publication_date=item["publication_date"],
                    excerpt=item["excerpt"], verification_status=item["verification_status"],
                    source_type=item["source_type"], content_hash=item["content_hash"],
                    rrf_score=item["rrf_score"], retriever_accepted=item["accepted"],
                    retriever_rejection=item["rejection_reason"], applicable=applicable, rejection=rejection,
                ))
        accepted = tuple(sorted({p.evidence_id for p in passages if p.applicable}))
        finding = EvidenceFinding(revision=revision, queries=tuple(queries), passages=tuple(passages),
                                  accepted_evidence_ids=accepted, quarantined_evidence_ids=tuple(sorted(quarantined)),
                                  transport=runtime.mcp.transport)
        return finding.model_copy(update={
            "missing_parameters": self._missing(run, finding),
            "conflicts": self._conflicts(run, finding),
            "out_of_scope_claims": self._out_of_scope(run, finding),
        })

    def _missing(self, run: AssessmentRun, finding: EvidenceFinding) -> tuple[MissingParameter, ...]:
        missing = []
        supported = {p.need for p in finding.passages if p.applicable}
        for need in run.plan.evidence_needs:
            if need not in supported:
                name, _ = need_key(need)
                _, _, resolution, needed_for = NEED_TEMPLATES[name]
                missing.append(MissingParameter(parameter=need, needed_for=needed_for, resolution=resolution))
        chunks = accepted_chunks(finding)
        for volume in run.plan.volume_types:
            limits = derive_volume_limits(chunks, volume)
            for field_name in limits.missing():
                missing.append(MissingParameter(parameter=f"{volume}.{field_name}",
                                                needed_for=f"{volume} volume layout and cost",
                                                resolution="public_documentation"))
        return tuple(missing)

    def _claim_sources(self, run: AssessmentRun, finding: EvidenceFinding) -> list[tuple[str, str, str]]:
        default_sku = run.plan.volume_types[0]
        claims: list[tuple[str, str, str]] = []  # (source, text, sku)
        for claim in run.request.vendor_claims:
            if claim.claim_id in run.plan.quarantined_vendor_claims:
                continue  # guardrail-quarantined text is never treated as a claim
            claims.append((f"vendor-claim:{claim.claim_id}", claim.text, claim.sku or _claim_sku(claim.text, default_sku)))
        seen = set()
        for passage in finding.passages:
            authoritative = passage.source_tier == 1 and passage.verification_status == "verified"
            if authoritative or passage.evidence_id in seen:
                continue
            seen.add(passage.evidence_id)
            claims.append((f"evidence:{passage.evidence_id}", passage.excerpt, passage.sku or default_sku))
        return claims

    def _in_scope(self, run: AssessmentRun, sku: str) -> bool:
        return run.request.cross_sku_conflict_discovery or sku in run.plan.volume_types

    def _out_of_scope(self, run: AssessmentRun, finding: EvidenceFinding) -> tuple[str, ...]:
        return tuple(f"{source} ({sku}): SKU not in the assessment plan {list(run.plan.volume_types)}; "
                     "not conflict-checked (cross-SKU discovery not requested)"
                     for source, text, sku in self._claim_sources(run, finding)
                     if not self._in_scope(run, sku) and _claims_in(text))

    def _conflicts(self, run: AssessmentRun, finding: EvidenceFinding) -> tuple[SourceConflict, ...]:
        chunks = accepted_chunks(finding)
        claims = [item for item in self._claim_sources(run, finding) if self._in_scope(run, item[2])]
        conflicts = []
        for source, text, sku in claims:
            limits = derive_volume_limits(chunks, sku)
            reference = {
                "baseline_iops": limits.baseline_iops,
                "baseline_throughput_mib_s": limits.baseline_throughput_mib_s,
                "max_iops": limits.max_iops,
                "max_throughput_mib_s": limits.max_throughput_mib_s,
            }
            measured = is_measurement(text)
            for parameter, value, unit in _claims_in(text):
                authority = reference.get(parameter)
                if authority is not None and authority.value == value:
                    continue
                if measured:
                    resolution = "unresolved_measurement_conditions"
                elif authority is not None:
                    resolution = "authoritative_source_preferred"
                else:
                    resolution = "unresolved_no_authoritative_value"
                conflicts.append(SourceConflict(
                    conflict_id=f"conflict-{len(conflicts) + 1}", parameter=f"{sku}.{parameter}",
                    claimed_value=value, unit=unit, claim_source=source, claim_text=text[:300],
                    authoritative_value=None if authority is None else authority.value,
                    authoritative_evidence_id=None if authority is None else authority.evidence_id,
                    severity="high" if authority is not None and not measured else "medium",
                    resolution=resolution,
                ))
        return tuple(conflicts)


def vendor_claims_from_text(text: str, source: str = "vendor proposal") -> tuple[VendorClaim, ...]:
    """Split a free-text vendor proposal into sentence-level claims (each checked, none trusted)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    return tuple(VendorClaim(claim_id=f"v{index}", text=sentence, source=source)
                 for index, sentence in enumerate(sentences, start=1))
