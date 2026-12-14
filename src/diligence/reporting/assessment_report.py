"""Export the diligence memo of an actual assessment run (R4).

The body is the memo the Supervisor assembled from the run's typed state. Export only replaces two
things with what the stored run records: the status line (draft / incomplete / escalated /
human-reviewed / superseded) and the review-and-approval section (independent review rounds, human
review request, human decision and the release-gate result). Nothing is recomputed or invented here.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import TYPE_CHECKING

from docx import Document

from diligence.reporting.release_gate import check_memo_release

if TYPE_CHECKING:
    from diligence.agents.state import AssessmentRun

DISCLAIMER = "This report is decision support only. It is not a vendor, budget, design or provisioning decision."


def status_label(run: "AssessmentRun") -> tuple[str, str]:
    """(short label, explanation) for the run's status; used by the export and the UI."""
    decision = run.human_decision
    if run.status == "human_approved":
        return ("HUMAN-REVIEWED: APPROVED",
                f"Approved by {decision.authorized_reviewer} for case version {decision.case_version} "
                f"on {decision.timestamp:%Y-%m-%d %H:%M} UTC. Approval applies to this version only.")
    if run.status == "human_rejected":
        return ("HUMAN-REVIEWED: REJECTED", f"Rejected by {decision.authorized_reviewer}: {decision.reason}")
    if run.status == "superseded" and decision is not None and decision.action == "revision_requested":
        return ("HUMAN-REVIEWED: REVISION REQUESTED", f"{decision.authorized_reviewer}: {decision.reason}")
    labels = {
        "running": ("RUNNING", "The assessment is still running; everything shown is partial."),
        "incomplete": ("INCOMPLETE", "The assessment stopped before it finished; results are partial and must "
                                     "not be relied on. It can be resumed from its checkpoint."),
        "escalated": ("ESCALATED", "The assessment needs a human to resolve the issues below. It is not a "
                                   "recommendation."),
        "awaiting_human": ("DRAFT", "Machine-generated and checked by the independent reviewer agent; not yet "
                                    "reviewed by a person."),
        "superseded": ("SUPERSEDED", "Replaced by a later case version after a requirements change."),
    }
    return labels[run.status]


def _review_section(run: "AssessmentRun") -> list[str]:
    release = check_memo_release(run)
    lines = ["## Review and approval", ""]
    if not run.reviews:
        lines.append("- Independent review: not run.")
    for review in run.reviews:
        lines.append(f"- Independent review round {review.review_round}: {review.decision}; "
                     f"{len(review.findings)} finding(s); checks: {', '.join(review.checks_run)}")
        for finding in review.findings:
            lines.append(f"  - {finding.check} -> {finding.target} ({finding.severity}): {finding.detail}")
    request = run.review_request
    if request is not None:
        lines.append(f"- Human review requested by {request.requested_by} for {request.case_version} on "
                     f"{request.requested_at:%Y-%m-%d %H:%M} UTC" + (f": {request.note}" if request.note else ""))
    decision = run.human_decision
    if decision is None:
        lines.append("- Human decision: none recorded.")
    else:
        lines.append(f"- Human decision: {decision.action} by {decision.authorized_reviewer} for "
                     f"{decision.case_version} on {decision.timestamp:%Y-%m-%d %H:%M} UTC: {decision.reason}")
    lines.append(f"- Release gate: {release.status.upper()}")
    for reason in release.reasons:
        lines.append(f"  - {reason}")
    return lines


def _provenance(run: "AssessmentRun", generated_at: datetime) -> list[str]:
    agents = sorted({event.agent for event in run.events})
    allowed = sum(call.allowed for call in run.tool_calls)
    denied = len(run.tool_calls) - allowed
    lines = ["## Provenance", "",
             f"- Case {run.case_id}, version {run.request.case_version}; run status {run.status}; "
             f"revisions {run.revision_count}",
             f"- Agents that acted: {', '.join(agents) or 'none'}",
             f"- Tool calls through the guardrail gateway: {allowed} allowed, {denied} denied"]
    if run.evidence is not None:
        lines.append(f"- Evidence retrieved over MCP ({run.evidence.transport}); accepted: "
                     f"{', '.join(run.evidence.accepted_evidence_ids) or 'none'}")
    if run.memo is not None:
        lines.append(f"- Memo revision {run.memo.revision}, assembled by the supervisor from the run state")
    lines.append(f"- Exported {generated_at:%Y-%m-%d %H:%M} UTC from the stored checkpoint")
    return lines


def render_assessment_markdown(run: "AssessmentRun", *, generated_at: datetime | None = None) -> str:
    generated_at = generated_at or datetime.now(timezone.utc)
    label, explanation = status_label(run)
    banner = [f"**STATUS: {label}** - {explanation}", "", f"> {DISCLAIMER}"]
    if run.memo is not None:
        body = run.memo.markdown.replace("\r\n", "\n")
        body = body.replace(f"**{run.memo.status_label}**", "\n".join(banner), 1)
        body = body.split("\n## Review and approval", 1)[0].rstrip()
        lines = [body, ""]
    else:
        lines = [f"# Due diligence report - {run.request.requirements.workload_id}", "", *banner, "",
                 "No memo was assembled: the assessment stopped before the memo stage.", ""]
    if run.escalation_reasons:
        lines += ["## Escalations", "", *[f"- {reason}" for reason in run.escalation_reasons], ""]
    lines += _review_section(run) + [""] + _provenance(run, generated_at) + ["", DISCLAIMER]
    return "\n".join(lines) + "\n"


def export_assessment_markdown(run: "AssessmentRun", output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_assessment_markdown(run), encoding="utf-8")
    return path


_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _add_text(paragraph, text: str) -> None:
    position = 0
    for match in _BOLD.finditer(text):
        paragraph.add_run(text[position:match.start()])
        paragraph.add_run(match.group(1)).bold = True
        position = match.end()
    paragraph.add_run(text[position:])


def markdown_to_docx(markdown: str, output: str | Path) -> Path:
    """Write the rendered Markdown as DOCX: headings, bullets, tables and bold text are preserved."""
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    lines = markdown.replace("\r\n", "\n").split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(set(cell) <= {"-", ":"} for cell in cells):
                    rows.append(cells)
                index += 1
            table = document.add_table(rows=len(rows), cols=max(len(r) for r in rows))
            table.style = "Table Grid"
            for r, cells in enumerate(rows):
                for c, cell in enumerate(cells):
                    table.cell(r, c).text = cell
            continue
        if line.startswith("# "):
            document.add_heading(line[2:], level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=2)
        elif line.lstrip().startswith("- "):
            style = "List Bullet 2" if line.startswith("  ") else "List Bullet"
            _add_text(document.add_paragraph(style=style), line.lstrip()[2:])
        elif line.startswith("> "):
            _add_text(document.add_paragraph(style="Intense Quote"), line[2:])
        elif line.strip():
            _add_text(document.add_paragraph(), line)
        index += 1
    document.save(path)
    return path


def export_assessment_docx(run: "AssessmentRun", output: str | Path) -> Path:
    return markdown_to_docx(render_assessment_markdown(run), output)
