from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from docx import Document


@dataclass(frozen=True)
class DiligenceMemo:
    case_id: str
    case_version: str
    status: str
    executive_summary: str
    requirements: tuple[str, ...]
    findings: tuple[str, ...]
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    alternatives: tuple[str, ...]
    open_issues: tuple[str, ...]
    reviewer_disposition: str


def render_markdown(memo: DiligenceMemo) -> str:
    label = "APPROVED" if memo.status == "approved" else "DRAFT"
    lines = [
        f"# Diligence Memo - {memo.case_id}",
        "",
        f"**STATUS: {label}**",
        "",
        f"Case version: `{memo.case_version}`",
        "",
        "## Executive Summary",
        memo.executive_summary,
        "",
        "## Requirements",
        *[f"- {item}" for item in memo.requirements],
        "",
        "## Evidence-Backed Findings",
        *[f"- {item}" for item in memo.findings],
        "",
        "## Assumptions",
        *[f"- {item}" for item in memo.assumptions],
        "",
        "## Limitations",
        *[f"- {item}" for item in memo.limitations],
        "",
        "## Alternatives",
        *[f"- {item}" for item in memo.alternatives],
        "",
        "## Open Issues",
        *[f"- {item}" for item in memo.open_issues],
        "",
        "## Reviewer Disposition",
        memo.reviewer_disposition,
        "",
        "> This memo is not a vendor, budget, or provisioning decision.",
    ]
    return "\n".join(lines) + "\n"


def export_markdown(memo: DiligenceMemo, output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(memo), encoding="utf-8")
    return path


def export_docx(memo: DiligenceMemo, output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    document.add_heading(f"Diligence Memo - {memo.case_id}", level=1)

    label = "APPROVED" if memo.status == "approved" else "DRAFT"
    document.add_paragraph(f"STATUS: {label}")
    document.add_paragraph(f"Case version: {memo.case_version}")

    sections = (
        ("Executive Summary", (memo.executive_summary,)),
        ("Requirements", memo.requirements),
        ("Evidence-Backed Findings", memo.findings),
        ("Assumptions", memo.assumptions),
        ("Limitations", memo.limitations),
        ("Alternatives", memo.alternatives),
        ("Open Issues", memo.open_issues),
        ("Reviewer Disposition", (memo.reviewer_disposition,)),
    )
    for heading, items in sections:
        document.add_heading(heading, level=2)
        if len(items) == 1:
            document.add_paragraph(items[0])
        else:
            for item in items:
                document.add_paragraph(item, style="List Bullet")

    document.add_paragraph("This memo is not a vendor, budget, or provisioning decision.")
    document.save(path)
    return path
