"""Release gates for diligence memos.

``check_memo_release`` (R4) decides whether the memo of an actual assessment run may be released as a
human-reviewed result, may only be shared as a labelled draft, or is blocked. It re-checks the stored
run itself; it does not trust the status alone.

``validate_release`` and ``validate_human_approval`` are the earlier M7 helpers for the generic
``DiligenceMemo`` and are kept for their tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from diligence.reporting.memo import DiligenceMemo

if TYPE_CHECKING:
    from diligence.agents.state import AssessmentRun


@dataclass(frozen=True)
class ReleaseDecision:
    status: str
    reason: str


@dataclass(frozen=True)
class MemoReleaseDecision:
    """released: human-approved and every integrity check passed.
    draft: integrity checks passed but no human approval for this case version (share only as DRAFT).
    blocked: the memo is missing, escalated, incomplete, rejected or fails an integrity check."""

    status: Literal["released", "draft", "blocked"]
    reasons: tuple[str, ...]
    checks: tuple[tuple[str, bool, str], ...]


def _money(value: Decimal) -> str:
    return str(Decimal(value).quantize(Decimal("0.01")))


def check_memo_release(run: "AssessmentRun") -> MemoReleaseDecision:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append((name, passed, detail))

    memo = run.memo
    check("memo_present", memo is not None,
          "memo assembled from the run state" if memo is not None else "no memo was assembled for this run")
    check("run_finished", run.status not in ("running", "incomplete"),
          f"run status {run.status}")
    check("not_escalated", run.status != "escalated" and not (run.status == "superseded" and run.escalation_reasons),
          "; ".join(run.escalation_reasons) or "no escalation")

    if memo is not None and run.evidence is not None:
        accepted = set(run.evidence.accepted_evidence_ids)
        quarantined = set(run.evidence.quarantined_evidence_ids)
        bad = sorted(set(memo.cited_evidence_ids) - accepted)
        check("citations_accepted", not bad,
              "all memo citations were accepted by the Evidence Researcher" if not bad
              else f"memo cites evidence that was not accepted: {', '.join(bad)}")
        bad_q = sorted(set(memo.cited_evidence_ids) & quarantined)
        check("no_quarantined_citations", not bad_q,
              "no quarantined passage cited" if not bad_q else f"quarantined evidence cited: {', '.join(bad_q)}")
        unresolved = [c.conflict_id for c in run.evidence.conflicts
                      if c.resolution == "unresolved_no_authoritative_value"]
        check("conflicts_resolved", not unresolved,
              "every source conflict resolved by an authoritative source" if not unresolved
              else f"unresolved conflicts: {', '.join(unresolved)}")
    if memo is not None:
        mismatches = []
        for record in run.financial:
            figure = memo.figures.get(f"{record.candidate_id}.monthly_run_rate_known_usd")
            if figure is not None and figure != _money(record.monthly_run_rate_known_usd):
                mismatches.append(f"{record.candidate_id} run-rate {figure} vs {_money(record.monthly_run_rate_known_usd)}")
            for months, value in record.term_known_usd.items():
                term_figure = memo.figures.get(f"{record.candidate_id}.tco_{months}_known_usd")
                if term_figure is not None and term_figure != _money(value):
                    mismatches.append(f"{record.candidate_id} {months}-month {term_figure} vs {_money(value)}")
        missing = [cid for cid in memo.candidate_ids if run.financial_for(cid) is None]
        check("figures_match_financial_records", not mismatches and not missing,
              "memo figures equal the Financial Analyst's records" if not mismatches and not missing
              else "; ".join(mismatches + [f"{cid}: no financial record" for cid in missing]))
        leading = memo.figures.get("leading_candidate", "")
        viable = bool(leading) and run.architecture is not None and any(
            c.candidate_id == leading and c.status != "infeasible" for c in run.architecture.selected)
        check("leading_candidate_viable", viable,
              f"leading candidate {leading} is viable" if viable else "no viable leading candidate")
        last = run.reviews[-1] if run.reviews else None
        reviewed = last is not None and last.decision == "approve_draft" and memo.revision == run.revision_count
        check("independent_review_passed", reviewed,
              "the independent reviewer approved this memo revision as a draft" if reviewed
              else f"last review: {last.decision if last else 'none'}")

    integrity_ok = all(passed for _, passed, _ in checks)
    decision = run.human_decision
    approved = (decision is not None and decision.action == "approved"
                and decision.case_version == run.request.case_version and run.status == "human_approved")
    separated = not (approved and run.review_request is not None
                     and run.review_request.requested_by.casefold() == decision.authorized_reviewer.casefold())
    check("human_approval_for_this_version", approved,
          f"approved by {decision.authorized_reviewer} for {decision.case_version}" if approved
          else (f"human decision: {decision.action}" if decision else "no human decision recorded"))
    if approved:
        check("separation_of_duties", separated, "approver differs from the review requester" if separated
              else "the review requester approved their own request")

    reasons = tuple(detail for name, passed, detail in checks if not passed)
    if decision is not None and decision.action in ("rejected", "revision_requested"):
        status: Literal["released", "draft", "blocked"] = "blocked"
    elif not integrity_ok:
        status = "blocked"
    elif approved and separated:
        status = "released"
    else:
        status = "draft"
    return MemoReleaseDecision(status=status, reasons=reasons, checks=tuple(checks))


def validate_release(
    memo: DiligenceMemo,
    *,
    verified_material_claim_ids: tuple[str, ...],
) -> ReleaseDecision:
    material_claim_ids = tuple(
        claim_id
        for finding in memo.findings
        if (claim_id := finding.split("[")[-1].rstrip("]"))
    )
    missing = tuple(
        claim_id for claim_id in material_claim_ids
        if claim_id not in verified_material_claim_ids
    )
    if missing:
        return ReleaseDecision(
            status="blocked",
            reason=f"Unverified material evidence IDs: {', '.join(missing)}",
        )
    return ReleaseDecision(status="allowed", reason="Material findings have evidence coverage")


def validate_human_approval(
    *,
    case_id: str,
    case_version: str,
    approved_case_id: str,
    approved_case_version: str,
) -> bool:
    if case_id != approved_case_id:
        raise PermissionError("Approval case ID mismatch")
    if case_version != approved_case_version:
        raise PermissionError("Approval invalidated by a material case-version change")
    return True
