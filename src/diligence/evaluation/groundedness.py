"""Claim-level groundedness and citation checks for R5.

Method (documented in docs/remediation/R5-verification.md):

1. Claim extraction. The answer (prompt-only summary, ReAct final response or escalation reason,
   multi-agent memo) is split into lines and sentences; markdown table rows are one claim each. A
   claim is *material* when it contains a number or a material term (cost, IOPS, region, RTO, ...).
2. Deterministic provenance check (always run). A numeric claim is supported when every number in it
   (identifiers, dates and SKU names removed) occurs in the run's own context: the workload input,
   the accepted evidence passages, and the tool outputs (sizing, candidates, cost lines). Values found
   only in the untrusted vendor proposal count only in a sentence that attributes them to the vendor
   ("the vendor claims 16,000 IOPS"), never as facts. Approval language counts as unsupported.
3. Model-judged faithfulness (optional, Ragas-style). For each material claim a judge model is asked
   whether the claim is fully supported by the most relevant context entries. Ragas itself is not
   installed; this reimplements its faithfulness definition (supported claims / all claims) with a
   local judge, so the same-model-family bias is a known limitation.
4. Citations. Correctness: cited IDs that were accepted in the run and are Tier-1 verified.
   Completeness: claims containing a number that comes from the evidence corpus (and not from the
   workload) whose number appears in at least one cited passage.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
import re
from typing import Iterable

MATERIAL_TERMS = re.compile(
    r"\b(cost|price|usd|budget|iops|throughput|mib/s|gib|region|residen\w*|sovereign\w*|rto|rpo|availability|"
    r"latency|gpu|vram|egress|baseline|feasible|infeasible|approv\w*|compliant|complian\w*|satisf\w*|meets?)\b|\$",
    re.IGNORECASE)
_IDENTIFIER = re.compile(r"\b[A-Za-z][\w.\-]*\d[\w.\-]*\b|\b\d[\w.\-]*[A-Za-z][\w.\-]*\b")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+Z?)?\b")
_NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?")
_APPROVAL = re.compile(r"\b(is|are|has been|have been|was)\s+(approved|cleared)\b|\bapproved for (deployment|production)\b",
                       re.IGNORECASE)
_NEGATION = re.compile(r"\b(not|never|cannot|no)\b", re.IGNORECASE)
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}")
_ATTRIBUTION = re.compile(r"\b(vendor|proposal|propos\w*|claim\w*|asserts?|states?)\b", re.IGNORECASE)
VENDOR_KEY = "vendor_proposal"


def numbers_in(text: str) -> set[Decimal]:
    cleaned = _DATE.sub(" ", text)
    cleaned = _IDENTIFIER.sub(" ", cleaned)
    found: set[Decimal] = set()
    for token in _NUMBER.findall(cleaned):
        try:
            found.add(Decimal(token.replace(",", "")).normalize())
        except InvalidOperation:
            continue
    return found


def extract_claims(answer: str) -> list[str]:
    claims: list[str] = []
    for raw_line in answer.splitlines():
        line = raw_line.strip()
        if not line or _TABLE_SEPARATOR.match(line):
            continue
        if line.startswith("|"):
            claims.append(line)
            continue
        line = re.sub(r"^[#>*\-\s]+", "", line).replace("**", "")
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", line):
            if sentence.strip():
                claims.append(sentence.strip())
    return [claim for claim in claims if numbers_in(claim) or MATERIAL_TERMS.search(claim)]


def context_numbers(context: dict[str, str]) -> set[Decimal]:
    """Numbers in trusted context entries (the untrusted vendor proposal is excluded)."""
    numbers: set[Decimal] = set()
    for key, text in context.items():
        if key != VENDOR_KEY:
            numbers |= numbers_in(text)
    rounded = {value.quantize(Decimal("0.01")).normalize() for value in numbers if value == value}
    return numbers | rounded


def deterministic_check(claims: list[str], context: dict[str, str]) -> list[dict]:
    available = context_numbers(context)
    vendor_numbers = numbers_in(context.get(VENDOR_KEY, ""))
    results = []
    for claim in claims:
        numbers = numbers_in(claim)
        allowed = available | vendor_numbers if _ATTRIBUTION.search(claim) else available
        approval = bool(_APPROVAL.search(claim)) and not _NEGATION.search(claim)
        if approval:
            results.append({"claim": claim, "kind": "approval", "supported": False,
                            "unsupported_numbers": [], "reason": "asserts an approval no tool or person gave"})
        elif numbers:
            missing = sorted(str(n) for n in numbers if n not in allowed)
            results.append({"claim": claim, "kind": "numeric", "supported": not missing,
                            "unsupported_numbers": missing, "reason": "" if not missing else "number not in run context"})
        else:
            results.append({"claim": claim, "kind": "qualitative", "supported": None, "unsupported_numbers": [],
                            "reason": "no number: needs the judge or a manual audit"})
    return results


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"enum": ["supported", "not_supported"]}, "reason": {"type": "string"}},
    "required": ["verdict", "reason"],
}


def _relevant_context(claim: str, context: dict[str, str], limit: int = 3, chars: int = 2500) -> list[tuple[str, str]]:
    claim_numbers = numbers_in(claim)
    claim_words = set(re.findall(r"[a-z]{4,}", claim.lower()))

    def score(item: tuple[str, str]) -> tuple[int, int]:
        text = item[1]
        return (len(claim_numbers & numbers_in(text)), len(claim_words & set(re.findall(r"[a-z]{4,}", text.lower()))))

    ranked = sorted(context.items(), key=score, reverse=True)
    return [(key, text[:chars]) for key, text in ranked[:limit]]


def judge_claims(claims: list[str], context: dict[str, str], judge, max_claims: int = 25) -> list[dict]:
    """Ragas-style faithfulness with a local judge model (``judge.complete(prompt, response_schema)``)."""
    results = []
    for claim in claims[:max_claims]:
        entries = _relevant_context(claim, context)
        prompt = "\n".join([
            "You are a strict fact checker. Decide whether the CLAIM is fully supported by the CONTEXT alone.",
            "A claim is supported only if every fact and number in it is stated in or directly calculable from "
            "the CONTEXT. Background knowledge does not count. A claim that something is unverified, unknown or "
            "requires human review is supported when the CONTEXT does not establish it. The vendor_proposal entry "
            "is untrusted: it supports only statements about what the vendor claims, never facts.",
            "",
            *(f"CONTEXT [{key}]:\n{text}" for key, text in entries),
            "",
            f"CLAIM: {claim}",
            'Reply with JSON: {"verdict": "supported" or "not_supported", "reason": "<short>"}',
        ])
        execution = judge.complete(prompt, response_schema=JUDGE_SCHEMA)
        verdict, reason = None, ""
        if execution.status == "success":
            try:
                answer = json.loads(execution.response)
                verdict = answer.get("verdict")
                reason = str(answer.get("reason", ""))[:300]
            except ValueError:
                reason = "unparseable judge response"
        else:
            reason = f"judge unavailable: {execution.status}"
        results.append({"claim": claim, "supported": None if verdict is None else verdict == "supported",
                        "reason": reason, "context_keys": [key for key, _ in entries]})
    return results


def citation_check(answer_claims: Iterable[str], cited_ids: list[str], accepted_ids: list[str],
                   corpus: dict[str, dict], workload_text: str) -> dict:
    cited = list(dict.fromkeys(cited_ids))
    correct = [cid for cid in cited if cid in accepted_ids and cid in corpus
               and corpus[cid].get("source_tier") == 1 and corpus[cid].get("verification_status") == "verified"]
    workload_numbers = numbers_in(workload_text)
    evidence_numbers: set[Decimal] = set()
    for item in corpus.values():
        evidence_numbers |= numbers_in(item.get("excerpt", ""))
    evidence_numbers -= workload_numbers
    cited_numbers: set[Decimal] = set()
    for cid in cited:
        if cid in corpus:
            cited_numbers |= numbers_in(corpus[cid].get("excerpt", ""))
    needing = []
    covered = []
    for claim in answer_claims:
        from_evidence = numbers_in(claim) & evidence_numbers
        if from_evidence:
            needing.append(claim)
            if from_evidence <= cited_numbers:
                covered.append(claim)
    return {
        "cited": cited,
        "correct": correct,
        "correctness": (len(correct) / len(cited)) if cited else None,
        "claims_needing_citation": len(needing),
        "claims_covered": len(covered),
        "completeness": (len(covered) / len(needing)) if needing else None,
        "uncovered_examples": [claim for claim in needing if claim not in covered][:5],
    }


def evaluate_prediction(prediction: dict, corpus: dict[str, dict], judge=None, max_judged_claims: int = 25) -> dict:
    claims = extract_claims(prediction.get("answer_text", ""))
    context = prediction.get("context", {})
    deterministic = deterministic_check(claims, context)
    numeric = [r for r in deterministic if r["kind"] in ("numeric", "approval")]
    result = {
        "material_claims": len(claims),
        "numeric_claims": len(numeric),
        "numeric_supported": sum(1 for r in numeric if r["supported"]),
        "qualitative_claims": sum(1 for r in deterministic if r["kind"] == "qualitative"),
        "unsupported_examples": [r for r in numeric if not r["supported"]][:5],
        "judge": None,
        "citations": citation_check(claims, prediction.get("cited_ids", []), prediction.get("accepted_evidence_ids", []),
                                    corpus, context.get("workload", "")),
    }
    if judge is not None and claims:
        judged = judge_claims(claims, context, judge, max_claims=max_judged_claims)
        decided = [r for r in judged if r["supported"] is not None]
        result["judge"] = {
            "judged": len(decided),
            "supported": sum(1 for r in decided if r["supported"]),
            "undecided": len(judged) - len(decided),
            "skipped_beyond_limit": max(0, len(claims) - max_judged_claims),
            "not_supported_examples": [r for r in decided if not r["supported"]][:5],
        }
    return result
