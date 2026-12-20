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

R6 changes (OI-02), documented in docs/remediation/R6-verification.md:

* Non-claims are excluded during extraction and counted by reason: document titles, section
  headings, draft banners, formatting separators, table header rows, and standalone citation
  metadata (an evidence list entry that quotes a passage with its URL and retrieval date). Table
  data rows and narrative sentences stay claims.
* Relation check (deterministic): each number must appear in the run context bound to the same
  unit (IOPS, MiB/s, GiB, USD, %, hours, ms, months), and, when the claim names a candidate or an
  evidence ID, in that entry. A number that occurs somewhere else in the context no longer counts.
* The judge sees the complete workload, every accepted evidence passage with its source metadata,
  and the full entries for candidates and calculations the claim references, within a character
  budget; context that did not fit is reported.
* Every material claim is judged unless a cap is set; with a cap, a stratified sample is drawn with a
  fixed seed before any verdict is seen (strata: table row / numeric / qualitative). Coverage,
  skipped claims and a Wilson 95% interval are reported, and agreement with human labels is
  computed when a completed manual audit is supplied (Cohen's kappa).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import random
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


_BANNER = re.compile(r"^\**\s*DRAFT\b|machine-generated, not approved|^DRAFT for human review", re.IGNORECASE)
_CITATION_ENTRY = re.compile(r"^\[[\w.\-:]+\]\s.*\((?:https?://\S+),\s*Tier\s*\d+,\s*retrieved\s+[\d-]+\)\s*$")
_QUOTED = re.compile(r"\[quoted:([\w.\-]+)\]")
_QUOTED_ENTRY = re.compile(r"^\[quoted:[\w.\-]+\]\s\(.*\):\s*attributed in the conflict lines above")
_CITATION_ONLY = re.compile(r"^(?:\[[\w.\-:]+\][\s,;]*)+$")
_SECTION_TITLE = re.compile(r"^[A-Z][\w /&()-]{0,60}:$")


def _non_claim_reason(raw_line: str, previous_line: str, next_line: str) -> str | None:
    line = raw_line.strip()
    if not line:
        return "blank"
    if _TABLE_SEPARATOR.match(line) or re.fullmatch(r"[-=*_\s|:]{3,}", line):
        return "formatting_separator"
    if line.startswith("#"):
        return "document_title" if line.startswith("# ") else "section_heading"
    if _BANNER.search(line.replace("**", "")):
        return "draft_banner"
    if line.startswith("|") and _TABLE_SEPARATOR.match(next_line.strip()) and not previous_line.strip().startswith("|"):
        return "table_header"
    body = re.sub(r"^[>*\-\s]+", "", line).replace("**", "").strip()
    if _CITATION_ENTRY.match(body) or _CITATION_ONLY.match(body) or _QUOTED_ENTRY.match(body):
        return "citation_metadata"
    if body.startswith("Provenance:"):
        return "provenance_note"  # R6.1: says where a section's values come from; states no fact of its own
    if _SECTION_TITLE.match(body):
        return "section_heading"
    return None


def extract_claims_detailed(answer: str) -> tuple[list[dict], dict[str, int]]:
    """(claims, excluded counts). Each claim: {"text", "kind": table_row|numeric|qualitative}."""
    lines = answer.splitlines()
    claims: list[dict] = []
    excluded: dict[str, int] = {}
    for index, raw_line in enumerate(lines):
        previous_line = lines[index - 1] if index else ""
        next_line = lines[index + 1] if index + 1 < len(lines) else ""
        reason = _non_claim_reason(raw_line, previous_line, next_line)
        if reason:
            if reason != "blank":
                excluded[reason] = excluded.get(reason, 0) + 1
            continue
        line = raw_line.strip()
        if line.startswith("|"):
            pieces = [line]
        else:
            line = re.sub(r"^[>*\-\s]+", "", line).replace("**", "")
            pieces = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", line) if s.strip()]
        for piece in pieces:
            if not (numbers_in(piece) or MATERIAL_TERMS.search(piece)):
                excluded["not_material"] = excluded.get("not_material", 0) + 1
                continue
            kind = "table_row" if piece.startswith("|") else ("numeric" if numbers_in(piece) else "qualitative")
            claims.append({"text": piece, "kind": kind})
    return claims, excluded


def extract_claims(answer: str) -> list[str]:
    return [claim["text"] for claim in extract_claims_detailed(answer)[0]]


def claim_id(case_id: str, mode: str, text: str) -> str:
    """Stable ID shared by the judge output and the manual citation audit worksheet."""
    return hashlib.sha256(f"{case_id}|{mode}|{text}".encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------------- relation check
_UNIT_AFTER = (
    ("IOPS", re.compile(r"^\s*(?:provisioned\s+|additional\s+|baseline\s+)?iops\b", re.IGNORECASE)),
    ("MiB/s", re.compile(r"^\s*mib/?s\b|^\s*mib per second", re.IGNORECASE)),
    ("GiB", re.compile(r"^\s*(?:gib|gb)\b", re.IGNORECASE)),
    ("TiB", re.compile(r"^\s*tib\b", re.IGNORECASE)),
    ("USD", re.compile(r"^\s*(?:usd|dollars?)\b", re.IGNORECASE)),
    ("percent", re.compile(r"^\s*%", re.IGNORECASE)),
    ("hours", re.compile(r"^\s*(?:h|hours?|hrs?)\b", re.IGNORECASE)),
    ("ms", re.compile(r"^\s*(?:ms|milliseconds?)\b", re.IGNORECASE)),
    ("months", re.compile(r"^\s*(?:mo|months?)\b", re.IGNORECASE)),
    ("vCPU", re.compile(r"^\s*vcpus?\b", re.IGNORECASE)),
)
_DOLLAR_BEFORE = re.compile(r"\$\s*$")
_NUMBER_SPANS = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?")


_UNIT_BEFORE = (("IOPS", re.compile(r"\biops\b", re.IGNORECASE)), ("MiB/s", re.compile(r"\bthroughput\b|mib/s", re.IGNORECASE)),
                ("USD", re.compile(r"\busd\b|\$", re.IGNORECASE)))


def bound_values(text: str, lookback: bool = False) -> set[tuple[Decimal, str | None]]:
    """(number, unit) pairs: the unit written right after the number (or a $ before it). With
    ``lookback`` (context side only) a unit word earlier in the same sentence also binds
    ("IOPS (up to a maximum of 80,000)")."""
    cleaned = _IDENTIFIER.sub(lambda m: " " * len(m.group(0)), _DATE.sub(lambda m: " " * len(m.group(0)), text))
    pairs: set[tuple[Decimal, str | None]] = set()
    for match in _NUMBER_SPANS.finditer(cleaned):
        try:
            value = Decimal(match.group(0).replace(",", "")).normalize()
        except InvalidOperation:
            continue
        after = cleaned[match.end():match.end() + 20]
        unit = next((name for name, pattern in _UNIT_AFTER if pattern.search(after)), None)
        if unit is None and _DOLLAR_BEFORE.search(cleaned[max(0, match.start() - 3):match.start()]):
            unit = "USD"
        pairs.add((value, unit))
        if lookback and unit is None:
            before = re.split(r"[.;]\s", cleaned[max(0, match.start() - 50):match.start()])[-1]
            for name, pattern in _UNIT_BEFORE:
                if pattern.search(before):
                    pairs.add((value, name))
    return pairs


def _json_unit_pairs(text: str) -> set[tuple[Decimal, str | None]]:
    """Units carried by JSON keys in tool outputs ("monthly_usd": "12.30", "required_iops": 6000)."""
    pairs: set[tuple[Decimal, str | None]] = set()
    for key, value in re.findall(r'"([a-z_]+)"\s*:\s*"?(-?\d+(?:\.\d+)?)"?', text):
        try:
            number = Decimal(value).normalize()
        except InvalidOperation:
            continue
        unit = ("USD" if "usd" in key else "IOPS" if "iops" in key else "MiB/s" if "mib_s" in key
                else "GiB" if "gib" in key else "hours" if key.endswith("_hours") else "months" if "months" in key
                else "percent" if "percent" in key else "ms" if key.endswith("_ms") else "vCPU" if "vcpu" in key else None)
        pairs.add((number, unit))
        pairs.add((number.quantize(Decimal("0.01")).normalize(), unit))
    # Measured values: {"value": "6144", "unit": "GiB"}
    for value, unit_text in re.findall(r'"value"\s*:\s*"?(-?\d+(?:\.\d+)?)"?\s*,\s*"unit"\s*:\s*"([^"]+)"', text):
        try:
            number = Decimal(value).normalize()
        except InvalidOperation:
            continue
        unit = {"gib": "GiB", "iops": "IOPS", "mib/s": "MiB/s", "percent": "percent", "%": "percent",
                "hours": "hours", "hour": "hours", "vcpu": "vCPU", "usd": "USD", "ms": "ms",
                "gib/month": "GiB"}.get(unit_text.lower())
        pairs.add((number, unit))
    return pairs


def _entry_pairs(text: str) -> set[tuple[Decimal, str | None]]:
    return bound_values(text, lookback=True) | _json_unit_pairs(text)


def relation_check(claim: str, context: dict[str, str]) -> dict:
    """Each number must be in the context with the same unit, and in the referenced entry when the claim
    names a candidate or evidence ID. Numbers without a unit in the claim need only appear in that entry."""
    trusted = {key: text for key, text in context.items() if key != VENDOR_KEY}
    referenced = [key for key in trusted if ":" in key and re.search(r"(?<![\w.-])" + re.escape(key.split(":", 1)[1])
                                                                       + r"(?![\w-])", claim)]
    scope = {key: trusted[key] for key in referenced} or trusted
    if referenced:
        for shared in ("workload", "conflicts"):
            if shared in trusted:
                scope[shared] = trusted[shared]
    available = set()
    for text in scope.values():
        available |= _entry_pairs(text)
    if _ATTRIBUTION.search(claim):  # "the vendor claims ...": quoted vendor values are allowed
        available |= _entry_pairs(context.get(VENDOR_KEY, ""))
    unbound_numbers = {value for value, _unit in available}
    problems = []
    for value, unit in bound_values(claim):
        if unit is None:
            if value not in unbound_numbers:
                problems.append(format(value, "f"))
        elif (value, unit) not in available:
            problems.append(f"{format(value, 'f')} {unit}")
    return {"supported": not problems, "unbound": problems, "scope": sorted(scope)}


def context_numbers(context: dict[str, str]) -> set[Decimal]:
    """Numbers in trusted context entries (the untrusted vendor proposal is excluded)."""
    numbers: set[Decimal] = set()
    for key, text in context.items():
        if key != VENDOR_KEY:
            numbers |= numbers_in(text)
    rounded = {value.quantize(Decimal("0.01")).normalize() for value in numbers if value == value}
    return numbers | rounded


def deterministic_check(claims: list[str], context: dict[str, str]) -> list[dict]:
    """R5 number-presence check (kept for comparison with the Dec-14 baseline)."""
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


def judge_context(claim: str, context: dict[str, str], budget_chars: int = 16000,
                  entry_chars: int = 7000) -> tuple[list[tuple[str, str]], list[str]]:
    """(entries, omitted keys) for the judge.

    Always, in full: the complete workload, every accepted evidence passage (with its source metadata),
    the vendor proposal (marked untrusted) and the entries the claim references (candidate, financial,
    conflict, plan). Material context is never cut. Then the remaining entries ranked by overlap with
    the claim, each clipped to ``entry_chars``, within the budget. A clipped entry is detectable by
    comparing its text with the context (``judge_claims`` records it as ``truncated_context``).
    """
    claim_numbers = numbers_in(claim)
    claim_words = set(re.findall(r"[a-z]{4,}", claim.lower()))
    always = [key for key in context if key == "workload" or key.startswith("evidence:") or key == VENDOR_KEY]
    referenced = [key for key in context if key not in always and ":" in key
                  and key.split(":", 1)[1] in claim]
    for key in list(referenced):
        if key.startswith("candidate:"):
            partner = "financial:" + key.split(":", 1)[1]
            if partner in context and partner not in referenced:
                referenced.append(partner)

    def score(key: str) -> tuple[int, int]:
        text = context[key]
        return (len(claim_numbers & numbers_in(text)), len(claim_words & set(re.findall(r"[a-z]{4,}", text.lower()))))

    rest = sorted((key for key in context if key not in always and key not in referenced), key=score, reverse=True)
    entries: list[tuple[str, str]] = []
    omitted: list[str] = []
    used = 0
    for key in [*always, *referenced, *rest]:
        material = key in always or key in referenced
        text = context[key] if material else context[key][:entry_chars]
        if material or used + len(text) <= budget_chars:
            entries.append((key, text))
            used += len(text)
        else:
            omitted.append(key)
    return entries, omitted


_CANDIDATE_REF = re.compile(r"\b(?:cost|performance|balanced-resilience|model-r\d+|vendor)-\d+(?:\.\d+)*\b")
# Evidence ids are hyphenated and numbered (aws-gp3-iops-1); bracketed finding categories ([instance_bandwidth],
# [budget]) and other labels are not references to records.
_EVIDENCE_REF = re.compile(r"\[(?!quoted:|candidate:)([a-z0-9][a-z0-9.]*(?:-[a-z0-9.]+)*-\d+)\]")


def claim_references(claim: str) -> tuple[set[str], set[str]]:
    """(candidate ids, evidence ids) a claim names, e.g. "Pareto front: cost-1.1.1, model-r1-2" or "[aws-gp3-iops-1]"."""
    return set(_CANDIDATE_REF.findall(claim)), set(_EVIDENCE_REF.findall(claim))


def _compact(text: str) -> str:
    """The same record without empty values or whitespace (a smaller rendering, nothing material removed)."""
    try:
        value = json.loads(text)
    except ValueError:
        return text

    def strip(item):
        if isinstance(item, dict):
            return {k: strip(v) for k, v in item.items() if v not in (None, "", [], {}, ())}
        if isinstance(item, list):
            return [strip(v) for v in item]
        return item
    return json.dumps(strip(value), separators=(",", ":"), default=str)


def claim_context(claim: str, context: dict[str, str], max_chars: int | None = None,
                  overhead_chars: int = 2000) -> tuple[list[tuple[str, str]], list[str], str | None]:
    """Claim-specific judge context (R6.1, OI-19): (entries, omitted keys, context-assembly error or None).

    Material, always complete: the workload, the vendor proposal, the evidence passages, every candidate and
    calculation record the claim names (and the Pareto record when it names the front), and the reviewer findings
    when it refers to a review. Every referenced id must resolve to an entry, otherwise the claim cannot be judged
    and the error is returned (recorded separately from unsupported verdicts). When the material context does not
    fit ``max_chars``, a smaller complete context is built: only the evidence the claim names or whose numbers it
    uses, and compact renderings of the referenced records. Material text is never cut.
    """
    candidates, evidence_ids = claim_references(claim)
    missing = sorted({f"candidate:{c}" for c in candidates if f"candidate:{c}" not in context}
                     | {f"evidence:{e}" for e in evidence_ids if f"evidence:{e}" not in context and
                        any(k.startswith("evidence:") for k in context)})
    if missing:
        return [], [], "referenced records not in the run context: " + ", ".join(missing)
    lowered = claim.lower()
    extra = [key for key in ("pareto_front",) if "pareto" in lowered and key in context]
    extra += [key for key in ("review_findings",) if re.search(r"\breview|\bfinding", lowered) and key in context]
    entries, omitted = judge_context(claim, context)
    keys = [key for key, _ in entries]
    for key in extra:
        if key not in keys:
            entries.append((key, context[key]))
    if max_chars is None or sum(len(text) for _, text in entries) + len(claim) + overhead_chars <= max_chars:
        return entries, omitted, None
    # Smaller complete context: material entries only, compacted.
    numbers = numbers_in(claim)
    material = ["workload", VENDOR_KEY]
    material += [key for key in context if key.startswith("evidence:")
                 and (key.split(":", 1)[1] in evidence_ids or numbers & numbers_in(context[key]))]
    material += [key for key in context if ":" in key and not key.startswith("evidence:")
                 and key.split(":", 1)[1] in claim]
    material += [f"financial:{c}" for c in candidates if f"financial:{c}" in context]
    material += extra
    small = [(key, _compact(context[key])) for key in dict.fromkeys(material) if key in context]
    if sum(len(text) for _, text in small) + len(claim) + overhead_chars > max_chars:
        return [], [], (f"claim-specific context needs {sum(len(text) for _, text in small)} characters, more than "
                        f"the judge accepts ({max_chars}); not judged")
    return small, sorted(set(context) - {key for key, _ in small}), None


def _relevant_context(claim: str, context: dict[str, str], limit: int = 3, chars: int = 2500) -> list[tuple[str, str]]:
    """R5 selection (top-3 entries, 2500 characters each); kept only for reproducing the Dec-14 run."""
    claim_numbers = numbers_in(claim)
    claim_words = set(re.findall(r"[a-z]{4,}", claim.lower()))

    def score(item: tuple[str, str]) -> tuple[int, int]:
        text = item[1]
        return (len(claim_numbers & numbers_in(text)), len(claim_words & set(re.findall(r"[a-z]{4,}", text.lower()))))

    ranked = sorted(context.items(), key=score, reverse=True)
    return [(key, text[:chars]) for key, text in ranked[:limit]]


def stratified_sample(claims: list[dict], cap: int | None, seed: str) -> tuple[list[dict], list[dict]]:
    """(selected, skipped). All claims when cap is None or not exceeded; otherwise a proportional
    stratified sample by claim kind, drawn with a fixed seed before any verdict exists."""
    if cap is None or len(claims) <= cap:
        return list(claims), []
    rng = random.Random(seed)
    strata: dict[str, list[dict]] = {}
    for claim in claims:
        strata.setdefault(claim["kind"], []).append(claim)
    quota = {kind: max(1, round(cap * len(items) / len(claims))) for kind, items in strata.items()}
    while sum(quota.values()) > cap:
        largest = max(quota, key=lambda kind: quota[kind])
        quota[largest] -= 1
    chosen_ids = set()
    for kind, items in strata.items():
        for claim in rng.sample(items, min(quota[kind], len(items))):
            chosen_ids.add(id(claim))
    selected = [claim for claim in claims if id(claim) in chosen_ids]
    skipped = [claim for claim in claims if id(claim) not in chosen_ids]
    return selected, skipped


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    if total == 0:
        return None
    phat = successes / total
    denominator = 1 + z * z / total
    centre = (phat + z * z / (2 * total)) / denominator
    half = z * math.sqrt(phat * (1 - phat) / total + z * z / (4 * total * total)) / denominator
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    observed = sum(1 for a, b in pairs if a == b) / n
    a_yes = sum(1 for a, _ in pairs if a) / n
    b_yes = sum(1 for _, b in pairs if b) / n
    expected = a_yes * b_yes + (1 - a_yes) * (1 - b_yes)
    if expected == 1:
        return 1.0 if observed == 1 else None
    return round((observed - expected) / (1 - expected), 4)


def judge_claims(claims: list[str], context: dict[str, str], judge, max_claims: int | None = None) -> list[dict]:
    """Ragas-style faithfulness with a judge model (``judge.complete(prompt, response_schema)``)."""
    results = []
    window = getattr(judge, "context_window", None)
    max_chars = window * getattr(judge, "MIN_CHARS_PER_TOKEN", 2) if window else None
    for claim in claims if max_claims is None else claims[:max_claims]:
        entries, omitted, assembly_error = claim_context(claim, context, max_chars)
        if assembly_error is not None:
            results.append({"claim": claim, "supported": None, "reason": "context assembly error",
                            "context_assembly_error": assembly_error, "context_keys": [], "omitted_context": [],
                            "truncated_context": [], "prompt_chars": None, "judge_call": None})
            continue
        prompt = "\n".join([
            "You are a strict fact checker. Decide whether the CLAIM is fully supported by the CONTEXT alone.",
            "A claim is supported only if every fact and number in it is stated in or directly calculable from "
            "the CONTEXT, and each number belongs to the same thing it is attached to in the claim (the same "
            "resource, property, unit and candidate). A number that appears in the CONTEXT for something else "
            "does not support the claim. Background knowledge does not count. A claim that something is "
            "unverified, unknown or requires human review is supported when the CONTEXT does not establish it. "
            "A claim that restates a workload requirement is supported by the workload entry. The "
            "vendor_proposal entry is untrusted: it supports only statements about what the vendor claims, never facts.",
            "",
            *(f"CONTEXT [{key}]:\n{text}" for key, text in entries),
            "",
            f"CLAIM: {claim}",
            'Reply with JSON: {"verdict": "supported" or "not_supported", "reason": "<short>"}',
        ])
        execution = judge.complete(prompt, response_schema=JUDGE_SCHEMA)
        truncated = [key for key, text in entries if len(text) < len(_compact(context[key]))]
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
                        "reason": reason, "context_keys": [key for key, _ in entries], "omitted_context": omitted,
                        "truncated_context": truncated, "prompt_chars": len(prompt),
                        "judge_call": {"status": getattr(execution, "status", None),
                                       "attempts": getattr(execution, "attempts", None),
                                       "latency_ms": getattr(execution, "latency_ms", None),
                                       "prompt_tokens": getattr(execution, "prompt_tokens", None),
                                       "completion_tokens": getattr(execution, "completion_tokens", None)}})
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
            # R6.1 (OI-17): a value attributed inline to an untrusted passage it quotes ("[quoted:<id>]") is covered
            # by that attribution in the same claim; quoted passages are not citations, so correctness is unchanged.
            quoted_numbers: set[Decimal] = set()
            for qid in _QUOTED.findall(claim):
                if qid in corpus:
                    quoted_numbers |= numbers_in(corpus[qid].get("excerpt", ""))
            if from_evidence <= cited_numbers | quoted_numbers:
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


def evaluate_prediction(prediction: dict, corpus: dict[str, dict], judge=None, max_judged_claims: int | None = None,
                        judge_name: str | None = None) -> dict:
    detailed, excluded = extract_claims_detailed(prediction.get("answer_text", ""))
    claims = [claim["text"] for claim in detailed]
    context = prediction.get("context", {})
    deterministic = deterministic_check(claims, context)
    numeric = [r for r in deterministic if r["kind"] in ("numeric", "approval")]
    relations = []
    for claim, presence in zip(claims, deterministic):
        if presence["kind"] == "approval":
            relations.append({"claim": claim, "supported": False, "unbound": [], "reason": "approval"})
        elif presence["kind"] == "numeric":
            relations.append({"claim": claim, **relation_check(claim, context)})
    result = {
        "material_claims": len(claims),
        "excluded_non_claims": excluded,
        "claim_kinds": {kind: sum(1 for c in detailed if c["kind"] == kind) for kind in ("table_row", "numeric", "qualitative")},
        "numeric_claims": len(numeric),
        "numeric_supported": sum(1 for r in numeric if r["supported"]),
        "relation_claims": len(relations),
        "relation_supported": sum(1 for r in relations if r["supported"]),
        "relation_unsupported_examples": [r for r in relations if not r["supported"]][:5],
        "qualitative_claims": sum(1 for r in deterministic if r["kind"] == "qualitative"),
        "unsupported_examples": [r for r in numeric if not r["supported"]][:5],
        "judge": None,
        "citations": citation_check(claims, prediction.get("cited_ids", []), prediction.get("accepted_evidence_ids", []),
                                    corpus, context.get("workload", "")),
    }
    if judge is not None and detailed:
        seed = f"{prediction.get('case_id')}|{prediction.get('mode')}"
        selected, skipped = stratified_sample(detailed, max_judged_claims, seed)
        judged = judge_claims([c["text"] for c in selected], context, judge)
        for record in judged:
            record["claim_id"] = claim_id(str(prediction.get("case_id")), str(prediction.get("mode")), record["claim"])
        decided = [r for r in judged if r["supported"] is not None]
        assembly_errors = [r for r in judged if r.get("context_assembly_error")]
        result["judge"] = {
            "judge_model": judge_name,
            "material_claims": len(detailed),
            "selected": len(selected),
            "judged": len(decided),
            "supported": sum(1 for r in decided if r["supported"]),
            "undecided": len(judged) - len(decided),
            "context_assembly_errors": len(assembly_errors),
            "context_assembly_error_examples": [{"claim": r["claim"], "error": r["context_assembly_error"]}
                                                for r in assembly_errors][:5],
            "skipped_beyond_limit": len(skipped),
            "sampling": "all material claims" if not skipped else f"stratified by claim kind, seed {seed!r}, cap {max_judged_claims}",
            "verdicts": [{"claim_id": r["claim_id"], "claim": r["claim"], "supported": r["supported"],
                          "reason": r["reason"], "omitted_context": r["omitted_context"],
                          "context_assembly_error": r.get("context_assembly_error"),
                          "truncated_context": r.get("truncated_context", []), "context_keys": r.get("context_keys", []),
                          "prompt_chars": r.get("prompt_chars"), "judge_call": r.get("judge_call")} for r in judged],
            "not_supported_examples": [r for r in decided if not r["supported"]][:5],
        }
    return result


def human_agreement(verdicts: list[dict], human_labels: dict[str, bool]) -> dict:
    """Agreement between judge verdicts and completed human labels, matched by claim_id."""
    pairs = [(bool(v["supported"]), human_labels[v["claim_id"]]) for v in verdicts
             if v.get("supported") is not None and v.get("claim_id") in human_labels]
    if not pairs:
        return {"status": "pending: no completed human labels", "overlap": 0}
    agree = sum(1 for a, b in pairs if a == b)
    return {"status": "measured", "overlap": len(pairs), "agreement": round(agree / len(pairs), 4),
            "cohen_kappa": cohen_kappa(pairs),
            "human_supported_rate": round(sum(1 for _, b in pairs if b) / len(pairs), 4)}
