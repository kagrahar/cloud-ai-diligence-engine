"""Structured technical claims in vendor text (R6.1, OI-12).

R6 checked a number only when a qualifier word ("baseline", "included", "up to", "maximum") stood in its clause, so
"A single gp3 volume can be pushed to 4,000 MiB/s" or "Our benchmark measured 20,000 IOPS ... at its default
settings" were never compared with the evidence. This module replaces that with a structured extraction: every IOPS
or throughput figure becomes a ``TechnicalClaim`` with its resource (volume type), property, value, unit, the kind of
statement it is, its operating condition and the source sentence. The kind decides whether and how the figure may
be compared with authoritative evidence:

- ``vendor_specification`` (baseline/included/default/free, or maximum/ceiling/"as much as"): a statement about what
  the volume type does. Compared with the documented baseline or maximum of the same volume type.
- ``benchmark_observation`` (measured, benchmark, lab, fio ...): a measurement. Compared with the documented baseline
  only when the sentence says the volume ran unprovisioned or at its defaults, and with the documented maximum when
  it exceeds it. A disagreement is unresolved (a person must reconcile the test conditions), never overruled.
  A measurement whose provisioning is not stated cannot be compared: it is reported as an ambiguous claim.
- ``configuration`` (provisioned for, set to, volume at ...) and ``resource_requirement`` (the workload peaks,
  needs, requires ...): not specifications, never compared.
- ``unqualified_assertion``: a figure stated about the volume type in general ("gp3 volumes deliver 16,000 IOPS")
  without saying whether it is a baseline or a maximum. It is not interpreted as either: above the documented
  maximum it contradicts every reading; equal to the baseline or the maximum it is consistent; otherwise it is
  ambiguous and needs a person.

The extraction is deterministic and conservative: cue words decide the kind, and a cue followed by a property noun
without a number ("at its default IOPS", "runs at baseline performance") binds no number.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

PROPERTIES = ("iops", "throughput_mib_s")
_DECIMAL_MIB = Decimal(1_000_000) / Decimal(1_048_576)  # 1 MB/s in MiB/s

_NUMBER = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
_MEASURES = (
    (re.compile(_NUMBER + r"\s*iops\b"), "iops", "IOPS", Decimal(1)),
    (re.compile(_NUMBER + r"\s*mib/s\b"), "throughput_mib_s", "MiB/s", Decimal(1)),
    (re.compile(_NUMBER + r"\s*gib/s\b"), "throughput_mib_s", "GiB/s", Decimal(1024)),
    (re.compile(_NUMBER + r"\s*mb/s\b"), "throughput_mib_s", "MB/s", _DECIMAL_MIB),
    (re.compile(_NUMBER + r"\s*gb/s\b"), "throughput_mib_s", "GB/s", _DECIMAL_MIB * 1000),
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_CLAUSE = re.compile(r"[;()\[\]]|,\s|\s(?:but|while|whereas|although|so|because)\s")

_CUES = (
    ("measured", re.compile(
        r"\b(?:measured|measuring|benchmark(?:ed|s|ing)?|fio|lab|observed|clocked|recorded|reported|tested|"
        r"in testing|test run|load test)\b")),
    ("baseline", re.compile(
        r"\b(?:baseline|included|includes|include|bundled|comes? with|come with|ships? with|at no (?:extra |additional )?(?:charge|cost)|"
        r"free of charge|for free|free|without (?:any |an |a )?(?:[\w-]+ ){0,2}(?:charge|surcharge|cost|fee|paying)|"
        r"out of the box|by default|default|base price|in (?:its|the) price)\b")),
    ("maximum", re.compile(
        r"\b(?:up to|maximum|max|tops? out|capped|cap of|caps? at|ceiling|limit(?:ed)? (?:of|to|at)|"
        r"as (?:much|high|far) as|scales? (?:up )?to|can (?:be )?(?:pushed|raised|increased|scaled|configured) (?:up )?to|"
        r"can (?:deliver|reach|sustain|hit|do)|no more than|at most)\b")),
)
_CONFIG = re.compile(r"\b(?:provisioned|provision|set to|configured|sized|volume at|volume with|at|with)\b")
_REQUIREMENT = re.compile(
    r"\b(?:peak(?:s|ing|ed)?|needs?|requires?|required|requirement|demand|monitoring|usage|utili[sz]ation|"
    r"averag(?:e|es|ing)|workload (?:sees|reaches|generates|runs))\b")
_PROPERTY_NOUN = re.compile(r"\s*(?:its |the |gp[23] |io[12] )?(iops|throughput|performance|settings?|price|speed)\b")
_BINDING_VERB = re.compile(r"\s*(?:[\w-]+\s+){0,2}?(?:is|are|of|=|:|at|equals?|reaches|stands at)\s*" + _NUMBER)
_GENERIC_SUBJECT = re.compile(
    r"\b(?:every|each|any|all|a single|a|one)\s+(?:gp[23]|io[12]|st1|sc1)\b|\b(?:gp[23]|io[12]|st1|sc1) volumes\b|"
    r"\b(?:gp[23]|io[12]|st1|sc1)\s+(?:gives|delivers|provides|offers|supports|does|runs|handles|is)\b")
_UNPROVISIONED = re.compile(
    r"\b(?:no (?:extra |additional )?(?:iops |throughput )?(?:provisioned|provisioning)|"
    r"(?:no|without) (?:extra |additional )?(?:iops|throughput|performance) provisioned|without provisioning|"
    r"unprovisioned|not provisioned|default settings?|at (?:its|their) defaults?|out of the box|by default)\b")
_CONDITION = re.compile(
    r"\b\d+\s*ki?b\s+(?:random|sequential)[^,;)]*|\bqueue depth\s*\d+|\b\d+\s+outstanding i/os?|"
    r"\b(?:random|sequential) (?:reads|writes)\b")
_SKU = re.compile(r"\b(gp2|gp3|io1|io2|st1|sc1)\b")

ROLE = {"baseline": "vendor_specification", "maximum": "vendor_specification", "measured": "benchmark_observation",
        "provisioned": "configuration", "requirement": "resource_requirement", "unqualified": "unqualified_assertion"}


@dataclass(frozen=True)
class TechnicalClaim:
    resource: str | None        # volume type the claim is about
    property: str               # iops | throughput_mib_s
    value: Decimal              # as stated
    unit: str                   # as stated (IOPS, MiB/s, GiB/s, MB/s, GB/s)
    value_in_reference_unit: Decimal  # IOPS or MiB/s
    kind: str                   # baseline | maximum | measured | provisioned | requirement | unqualified
    role: str                   # see ROLE
    condition: str | None       # operating condition stated for a measurement, or "unprovisioned"
    sentence: str               # the source sentence, verbatim
    exact_unit: bool            # False for decimal MB/s and GB/s (converted)

    @property
    def is_specification_like(self) -> bool:
        return self.role in ("vendor_specification", "benchmark_observation", "unqualified_assertion")


def _cue_spans(clause: str) -> list[tuple[int, int, str, str | None]]:
    """(start, end, kind, scope) for every cue; scope 'none' = property-level statement that binds no number."""
    spans = []
    for kind, pattern in _CUES:
        for match in pattern.finditer(clause):
            scope = None
            noun = _PROPERTY_NOUN.match(clause, match.end())
            if noun is not None:
                bound = _BINDING_VERB.match(clause, noun.end())
                word = noun.group(1)
                prop = "iops" if word == "iops" else ("throughput_mib_s" if word == "throughput" else None)
                if bound is None:
                    scope = "none"  # "at its default IOPS and 250 MiB/s": the cue describes a numberless property
                else:
                    scope = prop
            spans.append((match.start(), match.end(), kind, scope))
    return spans


def _tokens_between(clause: str, a: int, b: int) -> int:
    lo, hi = sorted((a, b))
    return len(clause[lo:hi].split())


def _kind_for(clause: str, sentence: str, start: int, end: int, prop: str) -> tuple[str, str | None]:
    """(kind, nearest specification cue). A measurement keeps the cue so "measured a baseline of N" is known
    to describe the volume at its baseline settings."""
    cues = [c for c in _cue_spans(clause) if c[3] != "none" and c[3] in (None, prop) and c[2] != "measured"]
    best = None
    for c_start, c_end, kind, _ in cues:
        distance = _tokens_between(clause, c_end, start) if c_end <= start else _tokens_between(clause, end, c_start)
        if distance <= 8 and (best is None or distance < best[0] or (distance == best[0] and c_end <= start)):
            best = (distance, kind)
    spec = best[1] if best is not None else None
    if re.search(_CUES[0][1], sentence) and not _CONFIG_ONLY.search(clause[max(0, start - 40):start]):
        return "measured", spec
    if spec is not None:
        return spec, spec
    before = clause[:start]
    if _REQUIREMENT.search(clause):
        return "requirement", None
    if _CONFIG.search(before[-60:]):
        return "provisioned", None
    return "unqualified", None


_CONFIG_ONLY = re.compile(r"\b(?:provisioned for|set to|configured for|volume at)\s*$")


def extract_claims(text: str, default_resource: str | None = None) -> list[TechnicalClaim]:
    """Every IOPS or throughput figure in ``text``, classified. Order follows the text."""
    claims: list[TechnicalClaim] = []
    for sentence in (s.strip() for s in _SENTENCE.split(text) if s.strip()):
        lowered = sentence.lower()
        sku_match = _SKU.search(lowered)
        resource = sku_match.group(1) if sku_match else default_resource
        generic = _GENERIC_SUBJECT.search(lowered) is not None
        condition_bits = [m.group(0) for m in _CONDITION.finditer(lowered)]
        unprovisioned = _UNPROVISIONED.search(lowered) is not None
        for clause in _CLAUSE.split(lowered):
            for pattern, prop, unit, factor in _MEASURES:
                for match in pattern.finditer(clause):
                    value = Decimal(match.group(1).replace(",", ""))
                    kind, spec = _kind_for(clause, lowered, match.start(), match.end(), prop)
                    if kind in ("provisioned", "unqualified") and not generic:
                        kind = "provisioned" if kind == "provisioned" or _CONFIG.search(clause) else kind
                    if kind == "unqualified" and not generic:
                        kind = "provisioned"  # a figure about the proposed volume, not about the volume type
                    condition = None
                    if kind == "measured":
                        at_baseline = unprovisioned or spec == "baseline"
                        condition = "; ".join(filter(None, ["unprovisioned" if at_baseline else None,
                                                             *(b.strip(" .") for b in condition_bits)])) or None
                    claims.append(TechnicalClaim(
                        resource=resource, property=prop, value=value, unit=unit,
                        value_in_reference_unit=value * factor, kind=kind, role=ROLE[kind], condition=condition,
                        sentence=sentence, exact_unit=unit in ("IOPS", "MiB/s", "GiB/s")))
    return claims


@dataclass(frozen=True)
class ClaimAssessment:
    claim: TechnicalClaim
    outcome: str                 # consistent | conflict | unresolved_measurement | ambiguous | no_authority | not_compared
    reference_kind: str | None   # baseline | maximum
    authoritative_value: Decimal | None
    authoritative_evidence_id: str | None
    note: str = ""


def _matches(claim: TechnicalClaim, authority: Decimal) -> bool:
    if claim.exact_unit:
        return claim.value_in_reference_unit == authority
    return abs(claim.value_in_reference_unit - authority) <= authority * Decimal("0.05")


def assess_claim(claim: TechnicalClaim, limits) -> ClaimAssessment:
    """Compare one claim with documented limits of the same volume type (``tools.volume_limits.VolumeLimits``)."""
    def ref(kind):
        value = getattr(limits, f"{'baseline' if kind == 'baseline' else 'max'}_{'iops' if claim.property == 'iops' else 'throughput_mib_s'}", None)
        return value

    if not claim.is_specification_like:
        return ClaimAssessment(claim, "not_compared", None, None, None, f"{claim.role}: not a specification")
    baseline, maximum = ref("baseline"), ref("maximum")
    if claim.role == "vendor_specification":
        authority = baseline if claim.kind == "baseline" else maximum
        if authority is None:
            return ClaimAssessment(claim, "no_authority", claim.kind, None, None,
                                   f"no applicable documented {claim.kind} for {claim.resource} {claim.property}")
        outcome = "consistent" if _matches(claim, authority.value) else "conflict"
        return ClaimAssessment(claim, outcome, claim.kind, authority.value, authority.evidence_id)
    if claim.role == "benchmark_observation":
        if maximum is not None and claim.value_in_reference_unit > maximum.value:
            return ClaimAssessment(claim, "conflict", "maximum", maximum.value, maximum.evidence_id,
                                   "measurement above the documented maximum")
        if claim.condition and "unprovisioned" in claim.condition:
            if baseline is None:
                return ClaimAssessment(claim, "no_authority", "baseline", None, None,
                                       f"no applicable documented baseline for {claim.resource} {claim.property}")
            if _matches(claim, baseline.value):
                return ClaimAssessment(claim, "consistent", "baseline", baseline.value, baseline.evidence_id)
            return ClaimAssessment(claim, "unresolved_measurement", "baseline", baseline.value, baseline.evidence_id,
                                   "measured without provisioning, under stated test conditions")
        return ClaimAssessment(claim, "ambiguous", None, None, None,
                               "measurement whose provisioned settings are not stated cannot be compared with the "
                               "documentation")
    # unqualified assertion about the volume type
    if maximum is not None and claim.value_in_reference_unit > maximum.value:
        return ClaimAssessment(claim, "conflict", "maximum", maximum.value, maximum.evidence_id,
                               "above the documented maximum under any reading")
    for kind, authority in (("baseline", baseline), ("maximum", maximum)):
        if authority is not None and _matches(claim, authority.value):
            return ClaimAssessment(claim, "consistent", kind, authority.value, authority.evidence_id)
    if baseline is None and maximum is None:
        return ClaimAssessment(claim, "no_authority", None, None, None,
                               f"no applicable documented limits for {claim.resource} {claim.property}")
    return ClaimAssessment(claim, "ambiguous", None, None, None,
                           "stated without saying whether it is a baseline or a maximum")
