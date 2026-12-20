"""Deterministic review of the design a vendor proposal describes (final verification, defect 9).

The proposal text is parsed for the elements a design states (instance type and count, regions,
volume type, size, provisioned IOPS and throughput, a stated monthly cost, whether egress is
mentioned). Each stated element is then checked against the workload with the same price snapshot
and sizing rules the system uses for its own candidates. Nothing the proposal leaves unstated is
assumed: an element that is not stated is reported as not stated, not as a pass.

Finding status:
- fail: a deterministic check shows the stated design does not meet the requirement;
- unverified: the design relies on something the evidence does not establish (for example an
  instance whose EBS bandwidth is published only as a burst "Up to" value).

The cost check is a lower bound: the cheapest purchase option for the stated instance, the stated
volume's storage and performance above the evidenced baseline, and internet egress when the workload
states it. Backups, snapshots, licensing and operations are excluded, so a lower bound above the
budget proves a breach, while a lower bound below it proves nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import json
from pathlib import Path
import re

from diligence.domain.architecture import InstanceSpec
from diligence.domain.schemas import WorkloadRequirements
from diligence.tools.architecture_sizing import MBPS_TO_MIB_S, effective_gpu_memory
from diligence.tools.constraints import budget_basis, jurisdiction, required_jurisdictions
from diligence.tools.pricing import HOURS_PER_MONTH, RateCard, tiered_cost
from diligence.tools.volume_limits import VolumeLimits

CENT = Decimal("0.01")
_PURCHASE_OPTIONS = ("on_demand", "reserved_1yr_no_upfront", "reserved_3yr_no_upfront",
                     "reserved_1yr_all_upfront", "reserved_3yr_all_upfront")
_WORD_COUNTS = {"one": 1, "a": 1, "an": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "eight": 8, "ten": 10}
_NUM = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
_REGION = re.compile(r"\b((?:us|eu|ap|ca|sa|me|af|il|mx)-[a-z]+(?:-[a-z]+)?-[0-9])\b")
_INSTANCE = re.compile(r"\b([a-z][a-z0-9-]*\.(?:[0-9]*x?large|medium|small|micro|nano|metal(?:-[0-9]+xl)?))\b")
_EGRESS = re.compile(r"egress|data transfer|outbound|internet transfer|bandwidth charges", re.IGNORECASE)
_MONTH = re.compile(r"per month|/\s*mo(?:nth)?\b|a month|monthly|per mo\b|each month|every month", re.IGNORECASE)
_NOT_A_DESIGN_COST = re.compile(r"\bbudget|\bwithin\b|\bunder\b|\bsav(?:e|es|ing|ings)\b|\bdiscount|\bcredit",
                                re.IGNORECASE)
_DOLLARS = re.compile(r"\$\s?" + _NUM + r"(?:\s*usd)?|" + _NUM + r"\s*(?:usd|dollars)\b", re.IGNORECASE)
# Backup or snapshot frequency a proposal states, in hours (R6, OI-05).
_FREQUENCY_WORDS = {"hourly": Decimal("1"), "daily": Decimal("24"), "nightly": Decimal("24"),
                    "once a day": Decimal("24"), "every day": Decimal("24"), "weekly": Decimal("168"),
                    "once a week": Decimal("168"), "monthly": Decimal("730")}
_BACKUP_WORD = re.compile(r"snapshot|backup|back up|backed up", re.IGNORECASE)
_EVERY_N = re.compile(r"every\s+" + _NUM + r"\s*(minutes?|mins?|hours?|hrs?|h|days?)\b", re.IGNORECASE)
# Stated financial terms (R6.1, OI-15): upfront or one-time payments, commitment term, total contract value.
_UPFRONT = re.compile(r"\b(?:up-?\s?front|one-?\s?time|prepa(?:y|id|yment)|paid\s+in\s+advance|in\s+advance|initial\s+payment|"
                      r"signing\s+(?:fee|payment)|lump[- ]sum)\b", re.IGNORECASE)
_NO_UPFRONT = re.compile(r"\bno[- ]up-?\s?front\b|\bwithout\s+(?:any\s+)?(?:up-?\s?front|prepayment)\b|\bzero\s+up-?\s?front\b",
                         re.IGNORECASE)
_NOT_A_PAYMENT = re.compile(r"\bbudget|\blimit\b|\bcap\b|\bwithin\b|\bunder\b|\bsav(?:e|es|ing|ings)\b|\bdiscount|\bcredit",
                            re.IGNORECASE)
_TERM = re.compile(r"\b(one|1|three|3|two|2|five|5)[- ]year\b|\b(12|24|36|48|60)[- ]months?\b", re.IGNORECASE)
_TERM_CONTEXT = re.compile(r"\b(?:reserv\w*|commit\w*|term|savings\s+plan|contract|agreement|subscription)\b", re.IGNORECASE)
_TCV = re.compile(r"\b(?:total\s+contract\s+value|contract\s+(?:value|total)|total\s+commitment|total\s+(?:cost\s+)?over\s+the\s+"
                  r"(?:\w+[- ])?(?:term|contract|years?|months?))\b", re.IGNORECASE)
_YEARS = {"one": 1, "1": 1, "two": 2, "2": 2, "three": 3, "3": 3, "five": 5, "5": 5}
HDD_SPECS_PATH = Path(__file__).resolve().parents[3] / "data" / "evidence" / "aws-hdd-volume-specs.json"


def load_hdd_specs(path: str | Path = HDD_SPECS_PATH) -> dict[str, dict[str, tuple[Decimal, str]]]:
    """{volume_type: {name: (value, evidence_id)}} from the verified AWS st1/sc1 passages."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    specs: dict[str, dict[str, tuple[Decimal, str]]] = {}
    for passage in data.get("passages", []):
        if passage.get("source_tier") != 1 or passage.get("verification_status") != "verified":
            continue
        for volume, values in passage.get("values", {}).items():
            for name, value in values.items():
                specs.setdefault(volume, {}).setdefault(name, (Decimal(value), passage["evidence_id"]))
    return specs


def _decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


@dataclass
class VendorDesign:
    text: str
    instance_type: str | None = None
    instance_count: int | None = None
    regions: list[str] = field(default_factory=list)
    volume_type: str | None = None
    size_gib: Decimal | None = None
    provisioned_iops: Decimal | None = None
    provisioned_throughput_mib_s: Decimal | None = None
    stated_monthly_cost_usd: Decimal | None = None
    mentions_egress: bool = False
    backup_interval_hours: Decimal | None = None
    backup_statement: str | None = None
    # Stated financial terms, kept as separate quantities (R6.1, OI-15).
    stated_upfront_usd: Decimal | None = None
    upfront_statement: str | None = None
    commitment_term_months: int | None = None
    stated_total_contract_value_usd: Decimal | None = None

    def stated(self) -> dict[str, str]:
        values = {
            "instance_type": self.instance_type, "instance_count": self.instance_count,
            "regions": ", ".join(self.regions) or None, "volume_type": self.volume_type,
            "size_gib": self.size_gib, "provisioned_iops": self.provisioned_iops,
            "provisioned_throughput_mib_s": self.provisioned_throughput_mib_s,
            "stated_monthly_cost_usd": self.stated_monthly_cost_usd,
            "backup_interval_hours": self.backup_interval_hours,
            "stated_upfront_usd": self.stated_upfront_usd,
            "commitment_term_months": self.commitment_term_months,
            "stated_total_contract_value_usd": self.stated_total_contract_value_usd,
        }
        return {key: str(value) for key, value in values.items() if value is not None}

    @property
    def is_design(self) -> bool:
        return self.instance_type is not None or self.size_gib is not None


def parse_vendor_design(text: str) -> VendorDesign:
    lowered = text.lower()
    design = VendorDesign(text=text, mentions_egress=bool(_EGRESS.search(text)))
    if match := _INSTANCE.search(lowered):
        design.instance_type = match.group(1)
        before = lowered[:match.start()].split()
        word = before[-1] if before else ""
        if word.isdigit():
            design.instance_count = int(word)
        elif word in _WORD_COUNTS:
            design.instance_count = _WORD_COUNTS[word]
        elif re.search(r"\b(\d+)\s*x\s*$", lowered[:match.start()]):
            design.instance_count = int(re.search(r"\b(\d+)\s*x\s*$", lowered[:match.start()]).group(1))
    design.regions = list(dict.fromkeys(_REGION.findall(lowered)))
    if match := re.search(r"\b(gp2|gp3|io1|io2|st1|sc1)\b", lowered):
        design.volume_type = match.group(1)
    if match := re.search(_NUM + r"\s*gib\b", lowered):
        design.size_gib = _decimal(match.group(1))
    # Provisioned values: numbers with IOPS / MiB/s that are not stated as baselines or maxima.
    for clause in re.split(r"[;()]|,\s|\.\s", lowered):
        if re.search(r"\b(baseline|included|up to|maximum|max)\b", clause):
            continue
        if design.provisioned_iops is None and (match := re.search(_NUM + r"\s*iops", clause)):
            design.provisioned_iops = _decimal(match.group(1))
        if design.provisioned_throughput_mib_s is None and (match := re.search(_NUM + r"\s*mib/s", clause)):
            design.provisioned_throughput_mib_s = _decimal(match.group(1))
    # A stated monthly cost of the design (not a budget it claims to fit within, nor a saving):
    # a sentence with a money amount and a monthly period ("Total monthly run cost is about $1,300",
    # "$1,450/mo", "roughly 1,490 USD per month").
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        if not _MONTH.search(sentence) or _NOT_A_DESIGN_COST.search(sentence):
            continue
        # with upfront wording in the sentence, only an amount followed by its monthly period is the monthly cost
        matches = [m for m in _DOLLARS.finditer(sentence)
                   if not _UPFRONT.search(sentence) or _is_monthly_amount(sentence, m)]
        if matches:
            match = matches[0]
            design.stated_monthly_cost_usd = _decimal(next(group for group in match.groups() if group))
            break
    _parse_financial_terms(design, text)
    # Stated backup/snapshot frequency.
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", lowered):
        if not _BACKUP_WORD.search(sentence):
            continue
        interval = None
        if match := _EVERY_N.search(sentence):
            amount, unit = _decimal(match.group(1)), match.group(2)
            interval = (amount / 60 if unit.startswith("m") else amount * 24 if unit.startswith("d") else amount)
        else:
            for word, hours in _FREQUENCY_WORDS.items():
                if re.search(r"\b" + word + r"\b", sentence):
                    interval = hours
                    break
        if interval is not None:
            design.backup_interval_hours = interval
            design.backup_statement = sentence.strip()[:200]
            break
    return design


def _is_monthly_amount(sentence: str, match: re.Match) -> bool:
    return _MONTH.match(sentence[match.end():].lstrip(" ,")) is not None or bool(
        re.match(r"\s*(?:usd\s*)?(?:per|a|each|every)\s+mo", sentence[match.end():], re.IGNORECASE))


def _parse_financial_terms(design: VendorDesign, text: str) -> None:
    """Upfront payment, commitment term and total contract value, each only when the proposal states it."""
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        if design.commitment_term_months is None and _TERM_CONTEXT.search(sentence) and (match := _TERM.search(sentence)):
            design.commitment_term_months = (_YEARS[match.group(1).lower()] * 12 if match.group(1)
                                             else int(match.group(2)))
        if _NOT_A_PAYMENT.search(sentence):
            continue
        amounts = [_decimal(next(g for g in m.groups() if g)) for m in _DOLLARS.finditer(sentence)]
        if design.stated_total_contract_value_usd is None and _TCV.search(sentence) and amounts:
            design.stated_total_contract_value_usd = amounts[-1]
            continue
        if design.stated_upfront_usd is None:
            if _NO_UPFRONT.search(sentence):
                design.stated_upfront_usd = Decimal("0")
                design.upfront_statement = sentence.strip()[:200]
            elif (cue := _UPFRONT.search(sentence)) and amounts:
                # the amount nearest the upfront cue ("$1,500 per month plus a one-time fee of $900" -> 900)
                spans = [(abs(m.start() - cue.start()), _decimal(next(g for g in m.groups() if g)))
                         for m in _DOLLARS.finditer(sentence) if not _is_monthly_amount(sentence, m)]
                if spans:
                    design.stated_upfront_usd = min(spans)[1]
                    design.upfront_statement = sentence.strip()[:200]


def stated_financial_terms(design: VendorDesign) -> dict[str, str]:
    """The proposal's financial terms as separate quantities, plus what follows from them deterministically.

    36- and 60-month totals on the stated terms are computed only when the recurring monthly cost is stated; an
    upfront payment recurs once per commitment term (assumption: renewal on the same stated terms). Nothing is
    filled in that the proposal does not state."""
    terms: dict[str, str] = {}
    if design.stated_upfront_usd is not None:
        terms["upfront_cash_usd"] = str(design.stated_upfront_usd)
    if design.stated_monthly_cost_usd is not None:
        terms["recurring_monthly_usd"] = str(design.stated_monthly_cost_usd)
    if design.commitment_term_months is not None:
        terms["commitment_term_months"] = str(design.commitment_term_months)
    if design.stated_total_contract_value_usd is not None:
        terms["total_contract_value_usd"] = str(design.stated_total_contract_value_usd)
    if design.stated_monthly_cost_usd is not None:
        upfront = design.stated_upfront_usd or Decimal("0")
        term = design.commitment_term_months
        for months in (36, 60):
            renewals = 1 if not upfront or term is None else -(-months // term)
            if upfront and term is None:
                break  # an upfront payment without a stated term cannot be placed in time
            terms[f"stated_terms_tco_{months}_usd"] = str((design.stated_monthly_cost_usd * months
                                                          + upfront * renewals).quantize(CENT))
        if f"stated_terms_tco_36_usd" in terms and upfront and term is not None:
            terms["tco_assumption"] = "upfront payment recurs once per stated commitment term (renewal on the same terms)"
    return terms


@dataclass(frozen=True)
class VendorFinding:
    category: str
    status: str  # fail | unverified
    detail: str

    def __post_init__(self) -> None:
        if self.category not in FINDING_CATEGORIES:
            raise ValueError(f"unknown vendor finding category {self.category!r}")


# Every category the vendor-design review can produce (R6.1, OI-16): the evaluation maps each one explicitly.
FINDING_CATEGORIES = ("storage_capacity", "storage_performance", "budget", "availability_dr", "region",
                      "data_residency", "compute_capacity", "gpu_memory", "instance_bandwidth",
                      "network_egress_cost", "cost_claim")


def _spec(rate_card: RateCard, regions: list[str], instance_type: str) -> tuple[InstanceSpec | None, str | None]:
    for region in [*regions, *rate_card.regions()]:
        if region not in rate_card.regions():
            continue
        spec = next((s for s in rate_card.instance_specs(region) if s.instance_type == instance_type), None)
        if spec is not None:
            return spec, region
    return None, None


def _cheapest_compute_monthly(rate_card: RateCard, region: str, instance_type: str) -> Decimal | None:
    monthly = []
    for option in _PURCHASE_OPTIONS:
        rate = rate_card.compute_rate(region, instance_type, option)
        if rate is None:
            continue
        value = rate.hourly.price_usd * HOURS_PER_MONTH
        if rate.upfront is not None and rate.commitment_months:
            value += rate.upfront.price_usd / rate.commitment_months
        monthly.append(value)
    return min(monthly) if monthly else None


def _hdd_findings(design: VendorDesign, requirements: WorkloadRequirements,
                  specs: dict[str, tuple[Decimal, str]]) -> list[VendorFinding]:
    """st1/sc1 checks from verified AWS passages; a value the passages do not state is not assumed."""
    findings: list[VendorFinding] = []
    volume = design.volume_type
    size = design.size_gib
    required_iops, required_tp = requirements.iops.value, requirements.throughput_mib_s.value
    if "min_size_gib" in specs and size is not None and size < specs["min_size_gib"][0]:
        value, ref = specs["min_size_gib"]
        findings.append(VendorFinding("storage_capacity", "fail",
                                      f"{volume} volumes start at {value} GiB [{ref}]; proposal states {size} GiB"))
    if "max_iops_1mib_io" in specs and required_iops > specs["max_iops_1mib_io"][0]:
        value, ref = specs["max_iops_1mib_io"]
        findings.append(VendorFinding("storage_performance", "fail",
                                      f"{volume} delivers at most {value} IOPS per volume (1 MiB I/O) [{ref}]; "
                                      f"the workload requires {required_iops} IOPS"))
    if "max_throughput_mib_s" in specs and required_tp > specs["max_throughput_mib_s"][0]:
        value, ref = specs["max_throughput_mib_s"]
        findings.append(VendorFinding("storage_performance", "fail",
                                      f"{volume} throughput is capped at {value} MiB/s per volume [{ref}]; the "
                                      f"workload requires {required_tp} MiB/s"))
    elif "baseline_throughput_mib_s_per_tib" in specs and size is not None:
        rate, ref = specs["baseline_throughput_mib_s_per_tib"]
        baseline = (rate * size / Decimal("1024")).quantize(CENT)
        if "max_throughput_mib_s" in specs:
            baseline = min(baseline, specs["max_throughput_mib_s"][0])
        if baseline < required_tp:
            findings.append(VendorFinding("storage_performance", "fail",
                                          f"{volume} baseline throughput is {rate} MiB/s per TiB [{ref}], "
                                          f"{baseline} MiB/s for {size} GiB, below the required {required_tp} MiB/s "
                                          "once burst credits are depleted"))
    return findings


def review_vendor_design(design: VendorDesign, requirements: WorkloadRequirements, rate_card: RateCard,
                         limits: VolumeLimits | None,
                         hdd_specs: dict[str, dict[str, tuple[Decimal, str]]] | None = None,
                         ) -> tuple[list[VendorFinding], dict[str, str]]:
    """(findings, cost basis) for the stated design. Only stated elements are checked."""
    findings: list[VendorFinding] = []
    basis: dict[str, str] = {}
    if not design.is_design:
        return findings, basis
    hdd_specs = load_hdd_specs() if hdd_specs is None else hdd_specs

    # Stated upfront payment against the workload's upfront-cash limit (R6.1, OI-15). A long-term commitment that is
    # cheaper over the term still fails when its upfront payment exceeds a mandatory cash limit.
    limit = requirements.upfront_cash_limit_usd
    if limit is not None and design.stated_upfront_usd is not None and design.stated_upfront_usd > limit:
        findings.append(VendorFinding("budget", "fail",
                                      f"proposal states an upfront payment of {design.stated_upfront_usd} USD "
                                      f"> the workload's upfront-cash limit {limit} USD"))
    terms = stated_financial_terms(design)
    if terms:
        basis["stated_terms"] = "; ".join(f"{key} {value}" for key, value in terms.items())

    # Backup frequency against the RPO (R6, OI-05).
    rpo = requirements.rpo_hours.value
    if design.backup_interval_hours is not None and rpo > 0 and design.backup_interval_hours > rpo:
        findings.append(VendorFinding("availability_dr", "fail",
                                      f"proposal backs up every {design.backup_interval_hours.normalize()} h "
                                      f"('{design.backup_statement}'), which cannot meet RPO {rpo} h"))

    # Regions and residency.
    allowed = set(requirements.allowed_regions)
    for region in design.regions:
        if allowed and region not in allowed:
            findings.append(VendorFinding("region", "fail", f"proposal uses {region}; allowed regions are "
                                                            f"{sorted(allowed)}"))
    required = required_jurisdictions(requirements)
    if required is not None:
        outside = [r for r in design.regions if jurisdiction(r) not in required]
        if outside:
            findings.append(VendorFinding("data_residency", "fail",
                                          f"proposal stores data in {outside}, outside required jurisdiction "
                                          f"{sorted(required)}"))

    # Compute.
    count = design.instance_count or 1
    spec, priced_region = (None, None)
    if design.instance_type:
        spec, priced_region = _spec(rate_card, design.regions, design.instance_type)
        if spec is None:
            findings.append(VendorFinding("compute_capacity", "unverified",
                                          f"instance type {design.instance_type} is not in the price snapshot "
                                          "catalogue; its capacity cannot be checked"))
    if spec is not None:
        if spec.vcpu * count < requirements.cpu_vcpu.value:
            findings.append(VendorFinding("compute_capacity", "fail",
                                          f"{count} x {spec.instance_type} = {spec.vcpu * count} vCPU < required "
                                          f"{requirements.cpu_vcpu.value}"))
        if spec.memory_gib * count < requirements.ram_gib.value:
            findings.append(VendorFinding("compute_capacity", "fail",
                                          f"{count} x {spec.instance_type} = {spec.memory_gib * count} GiB RAM < "
                                          f"required {requirements.ram_gib.value}"))
        if requirements.gpu_count:
            scope, per_gpu = effective_gpu_memory(requirements)
            if spec.gpu_count * count < requirements.gpu_count:
                findings.append(VendorFinding("gpu_memory", "fail",
                                              f"{spec.gpu_count * count} GPUs < required {requirements.gpu_count}"))
            if spec.gpu_memory_gib_per_gpu is None:
                findings.append(VendorFinding("gpu_memory", "unverified",
                                              f"per-GPU memory of {spec.instance_type} is not published in the snapshot"))
            elif spec.gpu_memory_gib_per_gpu < per_gpu:
                findings.append(VendorFinding("gpu_memory", "fail",
                                              f"{spec.instance_type} has {spec.gpu_memory_gib_per_gpu} GiB per GPU < "
                                              f"{per_gpu} GiB required per GPU ({scope})"))
        required_tp = requirements.throughput_mib_s.value
        if spec.ebs_bandwidth_mbps is None:
            findings.append(VendorFinding("instance_bandwidth", "unverified",
                                          f"EBS bandwidth of {spec.instance_type} is not published in the snapshot"))
        else:
            ceiling = (spec.ebs_bandwidth_mbps * MBPS_TO_MIB_S).quantize(CENT)
            if ceiling < required_tp:
                findings.append(VendorFinding("instance_bandwidth", "fail",
                                              f"{spec.instance_type} EBS bandwidth {ceiling} MiB/s < required "
                                              f"{required_tp} MiB/s"))
            elif spec.ebs_bandwidth_burst_only:
                findings.append(VendorFinding("instance_bandwidth", "unverified",
                                              f"{spec.instance_type} EBS bandwidth is published only as 'up to' "
                                              f"{ceiling} MiB/s (burst); sustained bandwidth for the required "
                                              f"{required_tp} MiB/s is not evidenced"))

    # Storage.
    if design.volume_type in ("st1", "sc1"):
        if hdd_specs.get(design.volume_type):
            findings.extend(_hdd_findings(design, requirements, hdd_specs[design.volume_type]))
        else:
            findings.append(VendorFinding("storage_performance", "unverified",
                                          f"no authoritative {design.volume_type} performance evidence is loaded; "
                                          "the stated volume cannot be checked"))
    elif design.volume_type in ("gp2", "io1"):
        findings.append(VendorFinding("storage_performance", "unverified",
                                      f"{design.volume_type} performance is not covered by the evidence corpus; "
                                      "the stated volume cannot be checked"))
    if design.size_gib is not None and design.size_gib < requirements.storage_gib.value:
        findings.append(VendorFinding("storage_capacity", "fail",
                                      f"proposal volume {design.size_gib} GiB < required "
                                      f"{requirements.storage_gib.value} GiB"))
    if design.provisioned_iops is not None and design.provisioned_iops < requirements.iops.value:
        findings.append(VendorFinding("storage_performance", "fail",
                                      f"proposal provisions {design.provisioned_iops} IOPS < required "
                                      f"{requirements.iops.value}"))
    if (design.provisioned_throughput_mib_s is not None
            and design.provisioned_throughput_mib_s < requirements.throughput_mib_s.value):
        findings.append(VendorFinding("storage_performance", "fail",
                                      f"proposal provisions {design.provisioned_throughput_mib_s} MiB/s < required "
                                      f"{requirements.throughput_mib_s.value}"))

    # Cost lower bound.
    region = priced_region or next((r for r in design.regions if r in rate_card.regions()), None)
    egress_gib = requirements.network_traffic_gib_per_month.value if requirements.network_traffic_gib_per_month else None
    egress_cost = None
    if region and egress_gib:
        tiers = rate_card.internet_egress_tiers(region)
        if tiers:
            egress_cost = tiered_cost(egress_gib, tiers)
    # Egress can only be omitted from a cost the proposal states; a proposal without a cost figure
    # states no costs at all (reported as not stated, not as an omission).
    if egress_gib and design.stated_monthly_cost_usd is not None and not design.mentions_egress:
        priced = f", {egress_cost.quantize(CENT)} USD/month at snapshot rates" if egress_cost is not None else ""
        findings.append(VendorFinding("network_egress_cost", "fail",
                                      f"proposal's stated cost omits the workload's {egress_gib} GiB/month "
                                      f"internet egress{priced}"))
    lower = Decimal("0")
    parts = []
    if region and design.instance_type:
        compute = _cheapest_compute_monthly(rate_card, region, design.instance_type)
        if compute is not None:
            lower += compute * count
            parts.append(f"compute {count} x {design.instance_type} cheapest purchase option "
                         f"{(compute * count).quantize(CENT)}")
    if region and design.volume_type in ("gp3", "io2") and design.size_gib is not None:
        storage_rate = rate_card.ebs_storage_rate(region, design.volume_type)
        if storage_rate is not None:
            lower += storage_rate.price_usd * design.size_gib
            parts.append(f"{design.volume_type} storage {(storage_rate.price_usd * design.size_gib).quantize(CENT)}")
        if design.volume_type == "gp3" and limits is not None:
            iops_rate, tp_rate = rate_card.gp3_iops_rate(region), rate_card.gp3_throughput_rate(region)
            if design.provisioned_iops is not None and limits.baseline_iops and iops_rate:
                extra = max(Decimal("0"), design.provisioned_iops - limits.baseline_iops.value) * iops_rate.price_usd
                lower += extra
                parts.append(f"gp3 IOPS above baseline {extra.quantize(CENT)}")
            if design.provisioned_throughput_mib_s is not None and limits.baseline_throughput_mib_s and tp_rate:
                extra = (max(Decimal("0"), design.provisioned_throughput_mib_s - limits.baseline_throughput_mib_s.value)
                         * tp_rate.price_usd)
                lower += extra
                parts.append(f"gp3 throughput above baseline {extra.quantize(CENT)}")
    if egress_cost is not None:
        lower += egress_cost
        parts.append(f"internet egress {egress_cost.quantize(CENT)}")
    if parts:
        basis.update({"monthly_lower_bound_usd": str(lower.quantize(CENT)), "components": "; ".join(parts),
                      "excluded": "backups, snapshots, licensing, operations, migration"})
        if design.stated_monthly_cost_usd is not None and lower > design.stated_monthly_cost_usd:
            findings.append(VendorFinding("cost_claim", "fail",
                                          f"proposal states {design.stated_monthly_cost_usd} USD/month; the stated "
                                          f"design costs at least {lower.quantize(CENT)} USD/month at snapshot rates"))
        if requirements.budget_usd is not None:
            period, _view = budget_basis(requirements)
            months = 1 if period == "monthly" else requirements.term_months
            if lower * months > requirements.budget_usd:
                findings.append(VendorFinding("budget", "fail",
                                              f"the stated design costs at least {(lower * months).quantize(CENT)} USD "
                                              f"({period}) > budget {requirements.budget_usd} USD"))
    return findings, basis
