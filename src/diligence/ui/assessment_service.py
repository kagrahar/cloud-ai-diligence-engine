"""Assessment service behind the Streamlit app (R4).

Streamlit-free so it can be tested directly. Everything the UI shows comes from an AssessmentRun that
the R3 five-agent graph checkpointed to SQLite: the UI never holds requirements, evidence, candidates
or costs of its own. The functions here (1) build validated inputs, (2) start, rerun and record human
actions on the real graph, and (3) turn a stored run into plain rows for display.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import threading
import time
from typing import Any, Callable

from diligence.agents.evidence_researcher import vendor_claims_from_text
from diligence.agents.state import AssessmentBudgets, AssessmentRequest, AssessmentRun, VendorClaim
from diligence.domain.schemas import HumanApproval, MeasuredValue, Units, WorkloadRequirements
from diligence.infrastructure.fixtures import load_workload_file, workload_by_id
from diligence.infrastructure.run_store import RunStore
from diligence.orchestration import multi_agent
from diligence.orchestration.multi_agent import AssessmentConfig
from diligence.reporting.assessment_report import status_label
from diligence.reporting.release_gate import check_memo_release

WORKLOAD_DIR = Path("data/workloads")
FIXTURES = {"storage": "Storage migration (fixture, declares a missing input)",
            "gpu": "GPU inference (fixture)",
            "regional-dr": "Regional DR with residency conflict (fixture)"}


# ---------------------------------------------------------------------------------------------- inputs
def workload_choices(workload_dir: Path = WORKLOAD_DIR) -> dict[str, str]:
    """key -> label. Keys are 'fixture:<id>' or 'file:<path>'; every workload here is synthetic."""
    choices = {f"fixture:{key}": label for key, label in FIXTURES.items()}
    for path in sorted(Path(workload_dir).glob("*.json")):
        choices[f"file:{path.as_posix()}"] = f"{path.stem} (synthetic file)"
    return choices


def load_choice(key: str) -> WorkloadRequirements:
    kind, _, value = key.partition(":")
    if kind == "fixture":
        return workload_by_id(value)
    if kind == "file":
        return load_workload_file(value)
    raise KeyError(f"unknown workload choice {key}")


def requirements_from_json(text: str) -> WorkloadRequirements:
    """Structured workload input (WorkloadRequirements JSON); validated by the domain schema."""
    return WorkloadRequirements.model_validate_json(text)


@dataclass(frozen=True)
class RequirementChanges:
    """Edits made in the UI; None leaves the base value unchanged."""

    workload_id: str | None = None
    allowed_regions: tuple[str, ...] | None = None
    data_sovereignty: tuple[str, ...] | None = None
    storage_type: str | None = None
    storage_gib: Decimal | None = None
    iops: Decimal | None = None
    throughput_mib_s: Decimal | None = None
    latency_ms: Decimal | None = None
    availability_percent: Decimal | None = None
    rto_hours: Decimal | None = None
    rpo_hours: Decimal | None = None
    budget_usd: Decimal | None = None
    budget_period: str | None = None
    budget_cost_view: str | None = None
    term_months: int | None = None
    hard_constraints: tuple[str, ...] | None = None


_MEASURED = {"storage_gib": Units.GIB, "iops": Units.IOPS, "throughput_mib_s": Units.MIB_PER_SECOND,
             "latency_ms": Units.MS, "availability_percent": Units.PERCENT,
             "rto_hours": Units.HOURS, "rpo_hours": Units.HOURS}


def apply_changes(base: WorkloadRequirements, changes: RequirementChanges) -> WorkloadRequirements:
    """Apply UI edits and revalidate with the domain schema (units, non-negative values, hard constraints)."""
    data = base.model_dump(mode="json")
    for name, value in changes.__dict__.items():
        if value is None:
            continue
        if name in _MEASURED:
            data[name] = MeasuredValue(value=Decimal(value), unit=_MEASURED[name]).model_dump(mode="json")
        elif isinstance(value, tuple):
            data[name] = list(value)
        elif isinstance(value, Decimal):
            data[name] = str(value)
        else:
            data[name] = value
    return WorkloadRequirements.model_validate(data)


def split_list(text: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in text.replace("\n", ",").split(",") if item.strip())


def decimal_or_none(text: str) -> Decimal | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"not a number: {text}") from error


def vendor_claims(proposal_text: str) -> tuple[VendorClaim, ...]:
    """Each sentence of the vendor proposal becomes a claim checked against authoritative evidence."""
    return tuple(vendor_claims_from_text(proposal_text)) if proposal_text.strip() else ()


@dataclass(frozen=True)
class AssessmentOptions:
    db_path: str = ".data/r4-ui.sqlite3"
    transport: str = "stdio"
    as_of: date = field(default_factory=date.today)
    daily_change_percent: Decimal | None = None
    annual_growth_percent: Decimal = Decimal("0")
    max_tool_calls: int = 250
    max_seconds: float = 300
    model_proposals: bool = False
    ollama_model: str = "qwen3.5:9b"
    ollama_base_url: str = "http://127.0.0.1:11434"
    corpus_path: str | None = None  # approved evidence corpus; None = the default Checkpoint 3.1 corpus


def build_request(case_id: str, requirements: WorkloadRequirements, claims: tuple[VendorClaim, ...],
                  options: AssessmentOptions) -> AssessmentRequest:
    return AssessmentRequest(
        case_id=case_id, requirements=requirements, vendor_claims=claims,
        daily_change_fraction=(options.daily_change_percent / 100 if options.daily_change_percent is not None
                               else None),
        annual_storage_growth=options.annual_growth_percent / 100, as_of=options.as_of,
        budgets=AssessmentBudgets(max_tool_calls=options.max_tool_calls, max_seconds=options.max_seconds))


def config_for(options: AssessmentOptions, model: Any = None) -> AssessmentConfig:
    if options.model_proposals and model is None:
        import os

        from diligence.infrastructure.model_adapters import ConfiguredModelAdapter

        os.environ["DILIGENCE_MODEL"] = "ollama"
        os.environ["OLLAMA_MODEL"] = options.ollama_model
        os.environ["OLLAMA_BASE_URL"] = options.ollama_base_url
        model = ConfiguredModelAdapter()
    extra = {"corpus_path": options.corpus_path} if options.corpus_path else {}
    return AssessmentConfig(db_path=options.db_path, transport=options.transport, model=model, **extra)


# ------------------------------------------------------------------------------------------- execution
@dataclass
class AssessmentJob:
    """An assessment running on a background thread; the UI polls its checkpoints while it runs."""

    case_id: str
    db_path: str
    thread: threading.Thread
    started: float
    result: AssessmentRun | None = None
    error: str | None = None

    @property
    def running(self) -> bool:
        return self.thread.is_alive()

    def latest(self) -> AssessmentRun | None:
        try:
            return RunStore(self.db_path).latest(self.case_id)
        except KeyError:
            return None


def _start(case_id: str, db_path: str, work: Callable[[], AssessmentRun]) -> AssessmentJob:
    job: AssessmentJob

    def target() -> None:
        try:
            job.result = work()
        except Exception as error:  # surfaced in the UI; the run's own checkpoint records interruptions
            job.error = f"{type(error).__name__}: {error}"

    thread = threading.Thread(target=target, name=f"assessment-{case_id}", daemon=True)
    job = AssessmentJob(case_id=case_id, db_path=db_path, thread=thread, started=time.monotonic())
    thread.start()
    return job


def start_assessment(request: AssessmentRequest, options: AssessmentOptions, model: Any = None) -> AssessmentJob:
    store = RunStore(options.db_path)
    if request.case_id in store.case_ids():
        raise ValueError(f"case {request.case_id} already exists; rerun it as a new version or pick another ID")
    config = config_for(options, model)
    return _start(request.case_id, options.db_path, lambda: multi_agent.run_assessment(request, config))


def rerun_assessment(case_id: str, requirements: WorkloadRequirements, claims: tuple[VendorClaim, ...],
                     options: AssessmentOptions, model: Any = None) -> AssessmentJob:
    """Rerun after a requirements change: a new case version; the previous version is superseded."""
    from diligence.safety.guardrails import ApprovalError

    if RunStore(options.db_path).latest(case_id).status == "human_approved":
        raise ApprovalError("an approved case version cannot be changed; start a new case")
    config = config_for(options, model)
    return _start(case_id, options.db_path, lambda: multi_agent.revise_and_rerun(
        case_id, config, requirements=requirements, vendor_claims=claims, as_of=options.as_of))


def resume(case_id: str, options: AssessmentOptions) -> AssessmentJob:
    config = config_for(options)
    return _start(case_id, options.db_path, lambda: multi_agent.resume_assessment(case_id, config))


def wait(job: AssessmentJob, timeout: float = 600) -> AssessmentRun:
    job.thread.join(timeout)
    if job.error:
        raise RuntimeError(job.error)
    return job.result if job.result is not None else job.latest()


def request_review(case_id: str, requested_by: str, note: str, db_path: str) -> AssessmentRun:
    return multi_agent.request_human_review(case_id, requested_by, note, db_path)


def record_decision(case_id: str, reviewer: str, action: str, reason: str, db_path: str) -> AssessmentRun:
    run = RunStore(db_path).latest(case_id)
    approval = HumanApproval(case_id=case_id, case_version=run.request.case_version,
                             authorized_reviewer=reviewer.strip(), timestamp=datetime.now(timezone.utc),
                             action=action, reason=reason.strip())
    return multi_agent.record_human_decision(case_id, approval, actor=reviewer.strip(), db_path=db_path)


# ------------------------------------------------------------------------------------------ view rows
def money(value: Decimal | None) -> str:
    return "unknown" if value is None else f"{Decimal(value):,.2f}"


def status_view(run: AssessmentRun) -> dict[str, str]:
    label, explanation = status_label(run)
    kind = {"DRAFT": "info", "ESCALATED": "warning", "INCOMPLETE": "error", "RUNNING": "info",
            "SUPERSEDED": "info"}.get(label, "success" if "APPROVED" in label else "warning")
    return {"label": label, "explanation": explanation, "kind": kind}


def requirement_rows(requirements: WorkloadRequirements) -> list[dict[str, str]]:
    data = requirements.model_dump(mode="json")
    rows = []
    for name, value in data.items():
        if isinstance(value, dict) and "value" in value:
            shown = f"{value['value']} {value['unit']}"
        elif isinstance(value, list):
            shown = ", ".join(map(str, value)) or "-"
        else:
            shown = "-" if value is None else str(value)
        rows.append({"Requirement": name, "Value": shown})
    return rows


def requirement_diff(old: WorkloadRequirements, new: WorkloadRequirements) -> list[dict[str, str]]:
    before = {row["Requirement"]: row["Value"] for row in requirement_rows(old)}
    after = {row["Requirement"]: row["Value"] for row in requirement_rows(new)}
    return [{"Requirement": key, "Before": before.get(key, "-"), "After": after.get(key, "-")}
            for key in after if before.get(key) != after.get(key)]


def event_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    return [{"#": e.seq, "Agent": e.agent, "Stage": e.stage, "Action": e.action, "Detail": e.detail}
            for e in run.events]


def tool_call_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    return [{"#": c.seq, "Agent": c.agent, "Tool": c.tool, "Operation": c.operation,
             "Allowed": c.allowed, "Guardrail result": c.reason, "ms": c.duration_ms,
             "Arguments": json.dumps(c.arguments)[:200]} for c in run.tool_calls]


def evidence_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    if run.evidence is None:
        return []
    accepted = set(run.evidence.accepted_evidence_ids)
    quarantined = set(run.evidence.quarantined_evidence_ids)
    cited = set(run.memo.cited_evidence_ids) if run.memo else set()
    rows = []
    for p in run.evidence.passages:
        state = ("quarantined" if p.evidence_id in quarantined else "accepted" if p.evidence_id in accepted
                 else "rejected")
        rows.append({"Evidence ID": p.evidence_id, "Need": p.need, "State": state,
                     "Cited in memo": p.evidence_id in cited, "Reason": p.rejection or p.retriever_rejection or "",
                     "Tier": p.source_tier, "Type": p.source_type, "SKU": p.sku or "-",
                     "RRF": round(p.rrf_score, 5), "Source": p.source_url, "Retrieved": p.retrieval_date,
                     "Excerpt": p.excerpt[:300]})
    return rows


def conflict_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    if run.evidence is None:
        return []
    return [{"Conflict": c.conflict_id, "Parameter": c.parameter, "Claimed": f"{c.claimed_value} {c.unit}",
             "Claim source": c.claim_source, "Authoritative": (f"{c.authoritative_value} {c.unit}"
                                                              if c.authoritative_value is not None else "none"),
             "Evidence": c.authoritative_evidence_id or "-", "Severity": c.severity, "Resolution": c.resolution,
             "Claim text": c.claim_text} for c in run.evidence.conflicts]


def model_proposal_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    """Each live model proposal with the tools' verdict (empty when no model was used)."""
    record = run.architecture.model_proposals if run.architecture is not None else None
    if not record:
        return []
    rows = []
    for round_ in record.get("rounds", []):
        model = round_.get("model", {})
        for proposal in round_.get("proposals", []):
            raw = proposal.get("proposal") or {}
            candidate = proposal.get("candidate") or {}
            rows.append({
                "Round": round_.get("round"), "Model": f"{model.get('provider')}:{model.get('model')}",
                "Latency ms": model.get("latency_ms"),
                "Proposed": " ".join(str(raw.get(k, "")) for k in ("region", "instance_type", "purchase_option",
                                                                  "volume_type", "pattern")).strip(),
                "Accepted": bool(proposal.get("accepted")),
                "Tool verdict": (proposal.get("rejection") if not proposal.get("accepted")
                                 else f"{candidate.get('candidate_id')}: {candidate.get('status')}, "
                                      f"{candidate.get('monthly_run_rate_known_usd')} USD/mo"),
            })
        if not round_.get("proposals"):
            rows.append({"Round": round_.get("round"), "Model": f"{model.get('provider')}:{model.get('model')}",
                         "Latency ms": model.get("latency_ms"), "Proposed": "-", "Accepted": False,
                         "Tool verdict": round_.get("parse_error") or round_.get("note") or model.get("status")})
    return rows


def vendor_design_rows(run: AssessmentRun) -> list[dict[str, str]]:
    """The vendor proposal's stated design as checked by vendor_design_check (empty when none stated)."""
    review = run.architecture.vendor_design if run.architecture is not None else None
    if review is None:
        return []
    rows = [{"Status": f.status, "Category": f.category, "Finding": f.detail} for f in review.findings]
    if "stated_terms" in review.cost_basis:
        rows.append({"Status": "info", "Category": "stated financial terms",
                     "Finding": review.cost_basis["stated_terms"] + " (vendor-stated, not verified)"})
    if "monthly_lower_bound_usd" in review.cost_basis:
        rows.append({"Status": "info", "Category": "cost lower bound",
                     "Finding": f"{review.cost_basis['monthly_lower_bound_usd']} USD/month "
                                f"({review.cost_basis['components']}; excludes {review.cost_basis['excluded']})"})
    if review.not_stated:
        rows.append({"Status": "info", "Category": "not stated", "Finding": ", ".join(review.not_stated)})
    return rows


def open_issue_rows(run: AssessmentRun) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for reason in run.escalation_reasons:
        rows.append({"Kind": "escalation", "Issue": reason})
    if run.plan is not None:
        rows += [{"Kind": "declared missing input", "Issue": item} for item in run.plan.critical_missing_inputs]
        rows += [{"Kind": "requirement", "Issue": item} for item in run.plan.requirement_open_issues]
        rows += [{"Kind": "unsupported requirement", "Issue": item} for item in run.plan.unsupported_requirements]
        rows += [{"Kind": "constraint needs interpretation", "Issue": item}
                 for item in run.plan.uninterpretable_constraints]
        rows += [{"Kind": "quarantined vendor text", "Issue": f"{cid}: {reason}"}
                 for cid, reason in sorted(run.plan.quarantined_vendor_claims.items())]
    if run.evidence is not None:
        rows += [{"Kind": "missing evidence",
                  "Issue": f"{m.parameter} (needed for {m.needed_for}; resolve by {m.resolution})"}
                 for m in run.evidence.missing_parameters]
    if run.architecture is not None:
        rows += [{"Kind": "architecture", "Issue": item} for item in run.architecture.open_issues]
    for review in run.reviews:
        rows += [{"Kind": f"review round {review.review_round}", "Issue": f"{f.check}: {f.detail}"}
                 for f in review.findings]
    return rows


def candidate_rows(run: AssessmentRun) -> list[dict[str, Any]]:
    if run.architecture is None:
        return []
    leading = run.memo.figures.get("leading_candidate") if run.memo else None
    rows = []
    for c in run.architecture.selected:
        record = run.financial_for(c.candidate_id)
        terms = {t.term_months: t for t in (record.tco.terms if record else c.tco.terms)}
        failed = [r.constraint for r in c.constraints if r.status == "fail"]
        unknown = [r.constraint for r in c.constraints if r.status == "unknown"]
        rows.append({
            "Candidate": c.candidate_id, "Profile": c.objective_profile, "Status": c.status,
            "Origin": "model proposal (tool-checked)" if c.origin == "model_proposal" else "search",
            "Leading": c.candidate_id == leading, "Pareto": c.candidate_id in run.architecture.pareto_front,
            "Region": c.region,
            "Compute": f"{c.compute.instance_count} x {c.compute.spec.instance_type} ({c.compute.purchase_option})",
            "Storage": (f"{c.storage.volume_count} x {c.storage.volume_type} {c.storage.size_gib_per_volume} GiB, "
                        f"{c.storage.provisioned_iops_per_volume} IOPS"
                        + (f", {c.storage.provisioned_throughput_mib_s_per_volume} MiB/s"
                           if c.storage.provisioned_throughput_mib_s_per_volume is not None else "")),
            "Topology": c.resilience.pattern + (f" (DR {c.resilience.dr_region})" if c.resilience.dr_region else ""),
            "Run-rate USD/mo (known)": money(record.monthly_run_rate_known_usd) if record else "not calculated",
            "36-mo TCO (known)": money(terms[36].known_total_usd) if 36 in terms else "-",
            "60-mo TCO (known)": money(terms[60].known_total_usd) if 60 in terms else "-",
            "Unknown cost items": len(record.unknown_cost_items) if record else "-",
            "Weighted score": str(c.weighted_score),
            "Failed constraints": ", ".join(failed) or "-",
            "Unverified constraints": ", ".join(unknown) or "-",
            "Commitment dependency": c.commitment_dependency or "-",
        })
    return rows


def _candidate(run: AssessmentRun, candidate_id: str):
    return next(c for c in run.architecture.selected if c.candidate_id == candidate_id)


def cost_line_rows(run: AssessmentRun, candidate_id: str) -> list[dict[str, Any]]:
    record = run.financial_for(candidate_id)
    tco = record.tco if record else _candidate(run, candidate_id).tco
    return [{"Category": line.category, "Description": line.description, "Status": line.status,
             "Monthly USD": money(line.monthly_usd) if line.status == "calculated" else "unknown",
             "One-time USD": money(line.one_time_usd) if line.one_time_usd is not None else "-",
             "Formula": line.formula, "Rates": ", ".join(line.rate_ids),
             "Why unknown": line.reason_unknown or ""} for line in tco.lines]


def term_rows(run: AssessmentRun, candidate_id: str) -> list[dict[str, Any]]:
    record = run.financial_for(candidate_id)
    tco = record.tco if record else _candidate(run, candidate_id).tco
    return [{"Term (months)": t.term_months, "Known total USD (cash)": money(t.known_total_usd),
             "Known total USD (amortized)": money(t.amortized_known_total_usd),
             "Committed beyond term USD": money(t.committed_beyond_term_usd),
             "Unknown items": ", ".join(t.unknown_items) or "-"} for t in tco.terms]


def capacity_rows(run: AssessmentRun, candidate_id: str) -> list[dict[str, Any]]:
    record = run.financial_for(candidate_id)
    lines = record.capacity if record and record.capacity else _candidate(run, candidate_id).capacity
    return [{"Dimension": line.dimension, "Unit": line.unit, "Required": str(line.required),
             "Provisioned": "unknown" if line.provisioned is None else str(line.provisioned)} for line in lines]


def constraint_rows(run: AssessmentRun, candidate_id: str) -> list[dict[str, Any]]:
    return [{"Constraint": r.constraint, "Category": r.category, "Hard": r.hard, "Result": r.status,
             "Detail": r.detail, "Evidence": ", ".join(r.evidence_ids)}
            for r in _candidate(run, candidate_id).constraints]


def review_check_rows(run: AssessmentRun, candidate_id: str | None = None) -> list[dict[str, Any]]:
    rows = []
    for review in run.reviews:
        for finding in review.findings:
            if candidate_id is None or candidate_id in finding.candidate_ids or not finding.candidate_ids:
                rows.append({"Round": review.review_round, "Decision": review.decision, "Check": finding.check,
                             "Target": finding.target, "Severity": finding.severity, "Detail": finding.detail})
    return rows


def release_rows(run: AssessmentRun) -> tuple[str, list[dict[str, Any]]]:
    decision = check_memo_release(run)
    return decision.status, [{"Check": name, "Passed": passed, "Detail": detail}
                             for name, passed, detail in decision.checks]


def version_rows(db_path: str, case_id: str) -> list[dict[str, Any]]:
    rows = []
    for run in RunStore(db_path).versions(case_id):
        label = status_label(run)[0]
        leading = run.memo.figures.get("leading_candidate") if run.memo else None
        record = run.financial_for(leading) if leading else None
        rows.append({"Version": run.request.case_version, "Status": label,
                     "IOPS": str(run.request.requirements.iops.value),
                     "MiB/s": str(run.request.requirements.throughput_mib_s.value),
                     "Budget USD": str(run.request.requirements.budget_usd),
                     "Leading candidate": leading or "-",
                     "Leading run-rate USD/mo": money(record.monthly_run_rate_known_usd) if record else "-",
                     "Escalations": len(run.escalation_reasons)})
    return rows
