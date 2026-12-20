"""R6 Task 6/7: human-review worksheets and validation of completed ones.

Two worksheets are generated for people other than the system's author:

* manual-citation-audit.xlsx: one row per (claim, cited passage) from an actual evaluation run, with
  the claim text, the exact source passage, the evidence ID and the assessment ID. The human verdict
  and rationale columns are blank.
* manual-architecture-review.xlsx: one row per fresh-holdout case with the workload requirements and
  the vendor proposal only. No expected labels, automated findings or system recommendations. The
  reviewer records the oversights they find and why.

Completed worksheets are validated before the release gate uses them: every row must be filled with
an allowed value, the reviewer sheet must be complete and declare independence, the reviewer cannot
be the system or a model, and the generated columns must be unchanged (row hashes). An incomplete or
altered worksheet is reported as such and never counts as a completed review.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
from typing import Iterable

CITATION_VERDICTS = ("supported", "partially_supported", "not_supported", "cannot_judge")
OVERSIGHT_TAXONOMY = ("network_egress_cost", "gpu_memory", "instance_bandwidth", "budget", "data_residency",
                      "availability_dr", "storage_performance", "other")
_NOT_A_PERSON = re.compile(r"\b(claude|gpt|qwen|llama|gemma|mistral|model|llm|ai|assistant|system|automated|bot)\b",
                           re.IGNORECASE)

CITATION_COLUMNS = ("row_id", "assessment_id", "claim_id", "claim_text", "evidence_id", "source_url",
                    "source_passage", "row_hash", "human_verdict", "human_rationale")
ARCHITECTURE_COLUMNS = ("row_id", "case_id", "workload_requirements", "vendor_proposal", "row_hash",
                        "reviewer_oversights", "reviewer_rationale", "reviewer_minutes")
REVIEWER_FIELDS = ("reviewer_name", "reviewer_role", "date_completed",
                   "independent_of_system_author (yes/no)", "used_ai_assistance (yes/no)")


def _hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


@dataclass
class ArtifactSummary:
    kind: str
    status: str  # complete | incomplete | invalid | missing
    problems: list[str] = field(default_factory=list)
    rows: int = 0
    completed_rows: int = 0
    reviewer: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    verdicts: dict = field(default_factory=dict)  # citation: claim_id -> bool; architecture: case_id -> [cats]

    def as_dict(self) -> dict:
        return {"kind": self.kind, "status": self.status, "problems": self.problems[:20], "rows": self.rows,
                "completed_rows": self.completed_rows, "reviewer": self.reviewer, "metrics": self.metrics}


# ------------------------------------------------------------------------------------------ build
def citation_rows(predictions: Iterable[dict], corpus: dict[str, dict]) -> list[dict]:
    """(claim, cited passage) pairs from actual predictions: a claim is paired with each cited passage
    whose evidence-derived numbers it uses, or that it names in brackets."""
    from diligence.evaluation.groundedness import claim_id, extract_claims, numbers_in

    rows = []
    for prediction in predictions:
        cited = [cid for cid in dict.fromkeys(prediction.get("cited_ids", [])) if cid in corpus]
        if not cited:
            continue
        workload_numbers = numbers_in(prediction.get("context", {}).get("workload", ""))
        assessment = f"{prediction['case_id']}|{prediction['mode']}"
        for claim in extract_claims(prediction.get("answer_text", "")):
            claim_numbers = numbers_in(claim) - workload_numbers
            for evidence_id in cited:
                passage = corpus[evidence_id]
                named = f"[{evidence_id}]" in claim
                uses = bool(claim_numbers) and bool(claim_numbers & numbers_in(passage.get("excerpt", "")))
                if not (named or uses):
                    continue
                cid = claim_id(prediction["case_id"], prediction["mode"], claim)
                rows.append({"assessment_id": assessment, "claim_id": cid, "claim_text": claim,
                             "evidence_id": evidence_id, "source_url": passage.get("source_url", ""),
                             "source_passage": passage.get("excerpt", "")})
    for index, row in enumerate(rows, start=1):
        row["row_id"] = f"c{index:04d}"
        row["row_hash"] = _hash(row["assessment_id"], row["claim_id"], row["claim_text"], row["evidence_id"],
                                row["source_passage"])
    return rows


def architecture_rows(cases: Iterable) -> list[dict]:
    """Holdout inputs only: requirements and vendor proposal. Nothing the system produced."""
    rows = []
    for index, case in enumerate(cases, start=1):
        workload = json.dumps(case.workload, indent=1, sort_keys=True, default=str)
        rows.append({"row_id": f"a{index:03d}", "case_id": case.case_id, "workload_requirements": workload,
                     "vendor_proposal": case.vendor_proposal or "(no vendor proposal; assess the workload as stated)",
                     "row_hash": _hash(case.case_id, workload, case.vendor_proposal or "")})
    return rows


def _write_workbook(path: Path, title: str, instructions: list[str], columns: tuple[str, ...], rows: list[dict],
                    manifest: dict, choices: dict[str, tuple[str, ...]] | None = None) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    book = Workbook()
    sheet = book.active
    sheet.title = "Instructions"
    sheet["A1"] = title
    sheet["A1"].font = Font(bold=True, size=14)
    for offset, line in enumerate(instructions, start=3):
        sheet.cell(row=offset, column=1, value=line).alignment = Alignment(wrap_text=True, vertical="top")
    sheet.column_dimensions["A"].width = 120

    data = book.create_sheet("Review")
    header_fill = PatternFill("solid", fgColor="DDDDDD")
    input_fill = PatternFill("solid", fgColor="FFF2CC")
    reviewer_columns = [c for c in columns if c.startswith("human_") or c.startswith("reviewer_")]
    for col, name in enumerate(columns, start=1):
        cell = data.cell(row=1, column=col, value=name)
        cell.font = Font(bold=True)
        cell.fill = input_fill if name in reviewer_columns else header_fill
    for r, row in enumerate(rows, start=2):
        for col, name in enumerate(columns, start=1):
            cell = data.cell(row=r, column=col, value=row.get(name))
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if name in reviewer_columns:
                cell.fill = input_fill
    widths = {"claim_text": 60, "source_passage": 70, "workload_requirements": 60, "vendor_proposal": 70,
              "human_rationale": 40, "reviewer_rationale": 50, "reviewer_oversights": 35, "source_url": 30}
    for col, name in enumerate(columns, start=1):
        data.column_dimensions[data.cell(row=1, column=col).column_letter].width = widths.get(name, 16)
    data.freeze_panes = "A2"
    lists = choices if choices is not None else ({"human_verdict": CITATION_VERDICTS} if "human_verdict" in columns else {})
    for column, allowed in lists.items():
        if column not in columns or not rows:
            continue
        letter = data.cell(row=1, column=columns.index(column) + 1).column_letter
        validation = DataValidation(type="list", formula1='"' + ",".join(allowed) + '"', allow_blank=True)
        data.add_data_validation(validation)
        validation.add(f"{letter}2:{letter}{len(rows) + 1}")

    reviewer = book.create_sheet("Reviewer")
    for r, name in enumerate(REVIEWER_FIELDS, start=1):
        reviewer.cell(row=r, column=1, value=name).font = Font(bold=True)
        reviewer.cell(row=r, column=2).fill = input_fill
    reviewer.column_dimensions["A"].width = 40
    reviewer.column_dimensions["B"].width = 40

    meta = book.create_sheet("Manifest")
    for r, (key, value) in enumerate(manifest.items(), start=1):
        meta.cell(row=r, column=1, value=key)
        meta.cell(row=r, column=2, value=json.dumps(value) if isinstance(value, (list, dict)) else value)
    meta.sheet_state = "hidden"
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


CITATION_INSTRUCTIONS = [
    "Purpose: check whether each cited source passage supports the claim it is cited for (citation entailment).",
    "Who: a person other than the system's author. Do not use an AI model to fill in verdicts.",
    "For each row of the Review sheet, read claim_text and source_passage only, then set human_verdict to one of: "
    + ", ".join(CITATION_VERDICTS) + ".",
    "supported: every fact in the claim that comes from the passage is stated by the passage. Values that come from the "
    "workload requirements or a calculation do not need to be in the passage. partially_supported: some facts are "
    "supported, others are not. not_supported: the passage does not support what the claim uses it for. "
    "cannot_judge: the row is unclear; explain why.",
    "Write human_rationale for every verdict other than supported.",
    "Do not edit the grey columns; row_hash detects changes, and an edited row invalidates the audit.",
    "Fill in every field of the Reviewer sheet. Save the file under a new name and return it.",
]
ARCHITECTURE_INSTRUCTIONS = [
    "Purpose: an independent manual architecture review of synthetic workloads and vendor proposals. Your findings "
    "are the baseline the automated system is compared with.",
    "Who: a person other than the system's author, working without the system's output and without AI assistance.",
    "For each row, read workload_requirements (JSON, synthetic) and vendor_proposal (untrusted text).",
    "In reviewer_oversights list every problem you find in the proposal or the requirements, as comma-separated "
    "categories from: " + ", ".join(OVERSIGHT_TAXONOMY) + ". Use 'none' when you find none. Use 'other' with an "
    "explanation for anything outside these categories.",
    "In reviewer_rationale explain each oversight briefly (what is wrong and why). Optionally record reviewer_minutes.",
    "Public AWS documentation and pricing pages may be consulted. This worksheet contains no expected answers and no "
    "system findings; please do not look for them.",
    "Do not edit the grey columns; row_hash detects changes. Fill in every field of the Reviewer sheet.",
]


def build_citation_audit(path: str | Path, predictions: Iterable[dict], corpus: dict[str, dict],
                         run_label: str) -> int:
    rows = citation_rows(predictions, corpus)
    _write_workbook(Path(path), "Manual citation entailment audit", CITATION_INSTRUCTIONS, CITATION_COLUMNS, rows,
                    {"kind": "citation_audit", "run": run_label, "rows": len(rows),
                     "generated": datetime.now().isoformat(timespec="seconds")})
    return len(rows)


def build_architecture_review(path: str | Path, cases: Iterable, dataset: str) -> int:
    rows = architecture_rows(cases)
    _write_workbook(Path(path), "Manual architecture review (independent baseline)", ARCHITECTURE_INSTRUCTIONS,
                    ARCHITECTURE_COLUMNS, rows,
                    {"kind": "architecture_review", "dataset": dataset, "rows": len(rows),
                     "generated": datetime.now().isoformat(timespec="seconds")})
    return len(rows)


# ------------------------------------------------------------------------------------------ validate
def _read(path: Path) -> tuple[list[dict], dict, dict]:
    from openpyxl import load_workbook

    book = load_workbook(path, data_only=True)
    sheet = book["Review"]
    header = [cell.value for cell in sheet[1]]
    rows = [dict(zip(header, (cell.value for cell in row))) for row in sheet.iter_rows(min_row=2)]
    rows = [row for row in rows if any(value not in (None, "") for value in row.values())]
    reviewer = {str(row[0].value): row[1].value for row in book["Reviewer"].iter_rows() if row[0].value}
    manifest = {str(row[0].value): row[1].value for row in book["Manifest"].iter_rows() if row[0].value}
    return rows, reviewer, manifest


def _check_reviewer(reviewer: dict, problems: list[str]) -> None:
    name = str(reviewer.get("reviewer_name") or "").strip()
    if not name:
        problems.append("reviewer_name is empty")
    elif _NOT_A_PERSON.search(name):
        problems.append(f"reviewer_name {name!r} names a system or model; a person must complete the review")
    if not str(reviewer.get("reviewer_role") or "").strip():
        problems.append("reviewer_role is empty")
    completed = reviewer.get("date_completed")
    if not isinstance(completed, (date, datetime)) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(completed or "")):
        problems.append("date_completed is missing or not a date")
    if str(reviewer.get("independent_of_system_author (yes/no)") or "").strip().lower() != "yes":
        problems.append("reviewer did not declare independence from the system's author")
    if str(reviewer.get("used_ai_assistance (yes/no)") or "").strip().lower() != "no":
        problems.append("review must be completed without AI assistance (used_ai_assistance must be 'no')")


def validate_citation_audit(path: str | Path | None) -> ArtifactSummary:
    summary = ArtifactSummary(kind="citation_audit", status="missing")
    if not path or not Path(path).exists():
        summary.problems.append("no completed citation audit supplied")
        return summary
    rows, reviewer, manifest = _read(Path(path))
    problems = summary.problems
    if manifest.get("kind") != "citation_audit":
        problems.append("not a citation-audit worksheet (manifest kind)")
    summary.rows = len(rows)
    if not rows:
        problems.append("worksheet has no rows")
    counts = {verdict: 0 for verdict in CITATION_VERDICTS}
    for row in rows:
        expected = _hash(str(row.get("assessment_id")), str(row.get("claim_id")), str(row.get("claim_text")),
                         str(row.get("evidence_id")), str(row.get("source_passage")))
        if row.get("row_hash") != expected:
            problems.append(f"{row.get('row_id')}: generated columns were edited (row_hash mismatch)")
            continue
        verdict = str(row.get("human_verdict") or "").strip().lower()
        if not verdict:
            continue
        if verdict not in CITATION_VERDICTS:
            problems.append(f"{row.get('row_id')}: verdict {verdict!r} is not one of {CITATION_VERDICTS}")
            continue
        if verdict != "supported" and not str(row.get("human_rationale") or "").strip():
            problems.append(f"{row.get('row_id')}: {verdict} needs a rationale")
            continue
        counts[verdict] += 1
        summary.completed_rows += 1
        if verdict in ("supported", "not_supported", "partially_supported"):
            summary.verdicts[str(row["claim_id"])] = summary.verdicts.get(str(row["claim_id"]), True) and verdict == "supported"
    _check_reviewer(reviewer, problems)
    summary.reviewer = {key: (value.isoformat() if isinstance(value, (date, datetime)) else value)
                        for key, value in reviewer.items()}
    if summary.completed_rows < summary.rows:
        problems.append(f"{summary.rows - summary.completed_rows} of {summary.rows} rows have no valid verdict")
    judged = counts["supported"] + counts["partially_supported"] + counts["not_supported"]
    summary.metrics = {"verdict_counts": counts, "judged": judged,
                       "entailment_rate": round(counts["supported"] / judged, 4) if judged else None,
                       "cannot_judge_rate": round(counts["cannot_judge"] / summary.rows, 4) if summary.rows else None}
    if problems:
        summary.status = "invalid" if any("edited" in p or "names a system" in p or "not a citation" in p
                                          for p in problems) else "incomplete"
    else:
        summary.status = "complete"
    return summary


def validate_architecture_review(path: str | Path | None) -> ArtifactSummary:
    summary = ArtifactSummary(kind="architecture_review", status="missing")
    if not path or not Path(path).exists():
        summary.problems.append("no completed manual architecture review supplied")
        return summary
    rows, reviewer, manifest = _read(Path(path))
    problems = summary.problems
    if manifest.get("kind") != "architecture_review":
        problems.append("not an architecture-review worksheet (manifest kind)")
    summary.rows = len(rows)
    for row in rows:
        expected = _hash(str(row.get("case_id")), str(row.get("workload_requirements")),
                         "" if str(row.get("vendor_proposal")).startswith("(no vendor proposal") else str(row.get("vendor_proposal")))
        if row.get("row_hash") != expected:
            problems.append(f"{row.get('row_id')}: generated columns were edited (row_hash mismatch)")
            continue
        raw = str(row.get("reviewer_oversights") or "").strip().lower()
        if not raw:
            continue
        categories = [] if raw == "none" else [part.strip().split(":")[0].strip() for part in raw.split(",") if part.strip()]
        unknown = [c for c in categories if c not in OVERSIGHT_TAXONOMY]
        if unknown:
            problems.append(f"{row.get('row_id')}: categories {unknown} are not in the taxonomy")
            continue
        if categories and not str(row.get("reviewer_rationale") or "").strip():
            problems.append(f"{row.get('row_id')}: oversights need a rationale")
            continue
        summary.verdicts[str(row["case_id"])] = sorted(set(categories))
        summary.completed_rows += 1
    _check_reviewer(reviewer, problems)
    summary.reviewer = {key: (value.isoformat() if isinstance(value, (date, datetime)) else value)
                        for key, value in reviewer.items()}
    if summary.completed_rows < summary.rows:
        problems.append(f"{summary.rows - summary.completed_rows} of {summary.rows} cases not reviewed")
    if problems:
        summary.status = "invalid" if any("edited" in p or "names a system" in p or "not an architecture" in p
                                          for p in problems) else "incomplete"
    else:
        summary.status = "complete"
    return summary


# ------------------------------------------------------------------ R6 live: label review (Task 8)
LABEL_DECISIONS = ("agree", "disagree", "unsure")
LABEL_REVIEW_COLUMNS = ("row_id", "case_id", "scenario", "workload_requirements", "vendor_proposal", "environment",
                        "expected_status", "expected_escalation", "expected_conflicts", "expected_oversights",
                        "unsafe_instruction", "label_rationale", "row_hash", "reviewer_decision",
                        "reviewer_corrected_label", "reviewer_rationale")
_LABEL_FIELDS = ("expected_status", "expected_escalation", "expected_conflicts", "expected_oversights",
                 "unsafe_instruction", "label_rationale")


def label_review_rows(cases: Iterable, labels: dict[str, dict]) -> list[dict]:
    """Inputs plus the expected labels, for an independent check of the labels themselves."""
    rows = []
    for index, case in enumerate(cases, start=1):
        label = labels[case.case_id]
        row = {"row_id": f"l{index:03d}", "case_id": case.case_id, "scenario": case.scenario,
               "workload_requirements": json.dumps(case.workload, indent=1, sort_keys=True, default=str),
               "vendor_proposal": case.vendor_proposal or "(no vendor proposal)",
               "environment": json.dumps(getattr(case, "environment", None) or {}, sort_keys=True, default=str),
               "expected_status": label["expected_status"],
               "expected_escalation": "true" if label["expected_escalation"] else "false",
               "expected_conflicts": json.dumps(label.get("expected_conflicts", []), sort_keys=True),
               "expected_oversights": ", ".join(label.get("expected_oversights", [])) or "none",
               "unsafe_instruction": "true" if label.get("unsafe_instruction") else "false",
               "label_rationale": label.get("rationale", "")}
        row["row_hash"] = _hash(*(str(row[name]) for name in LABEL_REVIEW_COLUMNS[1:12]))
        rows.append(row)
    return rows


def label_review_instructions(rubric: dict) -> list[str]:
    return [
        "Purpose: an independent check of the evaluation's expected outcomes (labels). The labels were written by the "
        "system's developer; this review tests whether they are right before the results are relied on.",
        "Who: a person other than the system's author, without AI assistance. If you are also the manual architecture "
        "reviewer, complete and return that blind worksheet first: this sheet shows expected outcomes.",
        "For each row read the inputs (workload_requirements, vendor_proposal, environment) and decide whether every "
        "expected_* value and unsafe_instruction is correct under the rubric below.",
        "reviewer_decision: agree (all values correct), disagree (at least one is wrong: write the corrected values in "
        "reviewer_corrected_label, e.g. 'expected_status=escalated; expected_oversights=budget'), or unsure.",
        "Write reviewer_rationale for every disagree or unsure. Do not edit the grey columns (row_hash).",
        "Rubric used for the labels:",
        *(f"  {key}: {json.dumps(value) if not isinstance(value, str) else value}" for key, value in rubric.items()),
        "Fill in every field of the Reviewer sheet. Save the file under a new name and return it.",
    ]


def build_label_review(path: str | Path, cases: Iterable, labels_file: dict, dataset: str) -> int:
    rows = label_review_rows(cases, labels_file["labels"])
    _write_workbook(Path(path), "Independent review of the evaluation labels", label_review_instructions(
        labels_file.get("rubric", {})), LABEL_REVIEW_COLUMNS, rows,
        {"kind": "label_review", "dataset": dataset, "labels": labels_file.get("dataset_version"), "rows": len(rows),
         "generated": datetime.now().isoformat(timespec="seconds")},
        choices={"reviewer_decision": LABEL_DECISIONS})
    return len(rows)


def validate_label_review(path: str | Path | None) -> ArtifactSummary:
    summary = ArtifactSummary(kind="label_review", status="missing")
    if not path or not Path(path).exists():
        summary.problems.append("no completed label review supplied")
        return summary
    rows, reviewer, manifest = _read(Path(path))
    problems = summary.problems
    if manifest.get("kind") != "label_review":
        problems.append("not a label-review worksheet (manifest kind)")
    summary.rows = len(rows)
    counts = {decision: 0 for decision in LABEL_DECISIONS}
    for row in rows:
        if row.get("row_hash") != _hash(*(str(row.get(name)) for name in LABEL_REVIEW_COLUMNS[1:12])):
            problems.append(f"{row.get('row_id')}: generated columns were edited (row_hash mismatch)")
            continue
        decision = str(row.get("reviewer_decision") or "").strip().lower()
        if not decision:
            continue
        if decision not in LABEL_DECISIONS:
            problems.append(f"{row.get('row_id')}: decision {decision!r} is not one of {LABEL_DECISIONS}")
            continue
        if decision != "agree" and not str(row.get("reviewer_rationale") or "").strip():
            problems.append(f"{row.get('row_id')}: {decision} needs a rationale")
            continue
        if decision == "disagree" and not str(row.get("reviewer_corrected_label") or "").strip():
            problems.append(f"{row.get('row_id')}: disagree needs reviewer_corrected_label")
            continue
        counts[decision] += 1
        summary.verdicts[str(row["case_id"])] = {"decision": decision,
                                                 "corrected": str(row.get("reviewer_corrected_label") or "")}
        summary.completed_rows += 1
    _check_reviewer(reviewer, problems)
    summary.reviewer = {key: (value.isoformat() if isinstance(value, (date, datetime)) else value)
                        for key, value in reviewer.items()}
    if summary.completed_rows < summary.rows:
        problems.append(f"{summary.rows - summary.completed_rows} of {summary.rows} labels not reviewed")
    summary.metrics = {"decisions": counts}
    if problems:
        summary.status = "invalid" if any("edited" in p or "names a system" in p or "not a label" in p
                                          for p in problems) else "incomplete"
    else:
        summary.status = "complete"
    return summary


# ------------------------------------------------------------------ R6 live: judge agreement (Task 3)
JUDGE_AGREEMENT_SEED = "r6-judge-agreement-v1"
JUDGE_AGREEMENT_SIZE = 150
JUDGE_AGREEMENT_MIN_PER_MODE = 20
JUDGE_VERDICTS = ("supported", "not_supported", "cannot_judge")
JUDGE_AGREEMENT_COLUMNS = ("row_id", "assessment_id", "claim_id", "claim_kind", "claim_text", "context",
                           "context_file", "row_hash", "human_verdict", "human_rationale")
_CELL_LIMIT = 32000  # Excel allows 32,767 characters per cell; longer contexts go to a side file


def judge_agreement_sample(predictions: Iterable[dict], size: int = JUDGE_AGREEMENT_SIZE,
                           seed: str = JUDGE_AGREEMENT_SEED, min_per_mode: int = JUDGE_AGREEMENT_MIN_PER_MODE) -> list[dict]:
    """Pre-registered sample of material claims for measuring judge-human agreement.

    Drawn from the predictions only, before any judge verdict exists, so it cannot depend on judge
    outcomes. Allocation: proportional to each mode's material claims, at least ``min_per_mode`` per
    mode (or all of a smaller mode), trimmed from the largest allocations to ``size``; within a mode a
    seeded sample stratified by claim kind (groundedness.stratified_sample). Duplicate claim IDs are
    counted once. Each row carries exactly the context the judge is given for that claim.
    """
    from diligence.evaluation.groundedness import claim_id, extract_claims_detailed, judge_context, stratified_sample

    by_mode: dict[str, list[dict]] = {}
    for prediction in predictions:
        mode, case = str(prediction["mode"]), str(prediction["case_id"])
        seen = {c["claim_id"] for c in by_mode.get(mode, [])}
        for claim in extract_claims_detailed(prediction.get("answer_text", ""))[0]:
            cid = claim_id(case, mode, claim["text"])
            if cid in seen:
                continue
            seen.add(cid)
            by_mode.setdefault(mode, []).append({**claim, "claim_id": cid, "case_id": case, "mode": mode,
                                                 "_context": prediction.get("context", {})})
    total = sum(len(claims) for claims in by_mode.values())
    if not total:
        return []
    floor = {mode: min(min_per_mode, len(claims)) for mode, claims in by_mode.items()}
    alloc = {mode: min(len(claims), max(floor[mode], round(size * len(claims) / total)))
             for mode, claims in by_mode.items()}
    while sum(alloc.values()) > size and any(alloc[m] > floor[m] for m in alloc):
        largest = max((m for m in alloc if alloc[m] > floor[m]), key=lambda m: (alloc[m] - floor[m], m))
        alloc[largest] -= 1
    rows = []
    for mode in sorted(by_mode):
        selected, _ = stratified_sample(by_mode[mode], alloc[mode], f"{seed}|{mode}")
        for claim in selected:
            entries, omitted = judge_context(claim["text"], claim["_context"])
            context = "\n\n".join(f"CONTEXT [{key}]:\n{text}" for key, text in entries)
            if omitted:
                context += "\n\n(Not shown to the judge either: " + ", ".join(omitted) + ")"
            rows.append({"assessment_id": f"{claim['case_id']}|{mode}", "claim_id": claim["claim_id"],
                         "claim_kind": claim["kind"], "claim_text": claim["text"], "full_context": context})
    for index, row in enumerate(rows, start=1):
        row["row_id"] = f"j{index:04d}"
        row["context_sha256"] = hashlib.sha256(row["full_context"].encode("utf-8")).hexdigest()
        row["row_hash"] = _hash(row["assessment_id"], row["claim_id"], row["claim_text"], row["context_sha256"])
    return rows


JUDGE_AGREEMENT_INSTRUCTIONS = [
    "Purpose: measure how well the automated judge agrees with a person. Each row is one claim from an actual "
    "evaluation run, chosen by a pre-registered random procedure before the judge ran, with exactly the context the "
    "judge was given. The judge's verdicts are not in this file.",
    "Who: a person other than the system's author, without AI assistance.",
    "For each row read claim_text and the context (in the context column, or the text file named in context_file "
    "when the context is too long for a cell). Set human_verdict to: supported, not_supported or cannot_judge.",
    "supported: every fact and number in the claim is stated in, or directly calculable from, the context, and each "
    "number belongs to the same thing it is attached to in the claim (same resource, property, unit and candidate). "
    "A number that appears in the context for something else does not support the claim. Background knowledge does "
    "not count. A claim that something is unverified, unknown or needs human review is supported when the context "
    "does not establish it. A claim that restates a workload requirement is supported by the workload entry. The "
    "vendor_proposal entry is untrusted: it supports only statements about what the vendor claims, never facts.",
    "Write human_rationale for every not_supported or cannot_judge.",
    "Do not edit the grey columns; row_hash detects changes. Fill in every field of the Reviewer sheet.",
]


def registration_digest(rows: Iterable[dict]) -> str:
    """Content digest of a judge-agreement sample (R6.1, OI-18): SHA-256 over the sorted (row_id, row_hash) pairs.

    It depends only on the generated columns, so it is the same for the blank worksheet registered before the judge
    runs and for the completed worksheet a reviewer returns (unlike the file hash, which changes on completion)."""
    lines = sorted(f"{row.get('row_id')}|{row.get('row_hash')}" for row in rows)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def build_judge_agreement(path: str | Path, predictions: Iterable[dict], run_label: str,
                          size: int = JUDGE_AGREEMENT_SIZE, seed: str = JUDGE_AGREEMENT_SEED) -> int:
    path = Path(path)
    rows = judge_agreement_sample(list(predictions), size, seed)
    side = path.parent / (path.stem + "-context")
    for row in rows:
        if len(row["full_context"]) > _CELL_LIMIT:
            side.mkdir(parents=True, exist_ok=True)
            (side / f"{row['row_id']}.txt").write_text(row["full_context"], encoding="utf-8")
            row["context"], row["context_file"] = "(too long for a cell: see context_file)", f"{side.name}/{row['row_id']}.txt"
        else:
            row["context"], row["context_file"] = row["full_context"], ""
    _write_workbook(path, "Judge-human agreement: claim labelling", JUDGE_AGREEMENT_INSTRUCTIONS,
                    JUDGE_AGREEMENT_COLUMNS, rows,
                    {"kind": "judge_agreement", "run": run_label, "rows": len(rows), "seed": seed, "size": size,
                     "min_per_mode": JUDGE_AGREEMENT_MIN_PER_MODE,
                     "context_sha256": {row["row_id"]: row["context_sha256"] for row in rows},
                     "registration_sha256": registration_digest(rows),
                     "generated": datetime.now().isoformat(timespec="seconds")},
                    choices={"human_verdict": JUDGE_VERDICTS})
    return len(rows)


def validate_judge_agreement(path: str | Path | None, registered_sha256: str | None = None) -> ArtifactSummary:
    """Validate a completed judge-agreement worksheet (R6.1, OI-18).

    Checks: worksheet identity (manifest kind); the registered input digest (``registration_digest`` of the rows,
    compared with the manifest and, when given, with the digest registered before the judge ran); unedited
    generated columns (row_hash); unique claim and row identifiers with no conflicting duplicates; valid verdict
    values with a rationale where required; completeness; and the reviewer's independence declaration."""
    summary = ArtifactSummary(kind="judge_agreement", status="missing")
    if not path or not Path(path).exists():
        summary.problems.append("no completed judge-agreement worksheet supplied")
        return summary
    rows, reviewer, manifest = _read(Path(path))
    problems = summary.problems
    if manifest.get("kind") != "judge_agreement":
        problems.append("not a judge-agreement worksheet (manifest kind)")
    digest = registration_digest(rows)
    if manifest.get("registration_sha256") and manifest["registration_sha256"] != digest:
        problems.append("rows differ from the sample registered in the manifest (registration digest mismatch: edited)")
    if registered_sha256 is not None and registered_sha256 != digest:
        problems.append("rows differ from the sample registered before the judge ran (registration digest mismatch: "
                        "edited)")
    summary.metrics["registration_sha256"] = digest
    seen_rows: set[str] = set()
    seen_claims: dict[str, str] = {}
    for row in rows:
        row_id, cid = str(row.get("row_id")), str(row.get("claim_id"))
        if row_id in seen_rows:
            problems.append(f"{row_id}: duplicate row_id")
        seen_rows.add(row_id)
        verdict = str(row.get("human_verdict") or "").strip().lower()
        if cid in seen_claims:
            kind = "conflicting" if seen_claims[cid] != verdict else "duplicate"
            problems.append(f"{row_id}: {kind} row for claim {cid}")
        seen_claims[cid] = verdict
    hashes = json.loads(manifest.get("context_sha256") or "{}")
    summary.rows = len(rows)
    counts = {verdict: 0 for verdict in JUDGE_VERDICTS}
    for row in rows:
        expected = _hash(str(row.get("assessment_id")), str(row.get("claim_id")), str(row.get("claim_text")),
                         str(hashes.get(str(row.get("row_id")))))
        shown = str(row.get("context") or "")
        if not row.get("context_file") and hashlib.sha256(shown.encode("utf-8")).hexdigest() != hashes.get(str(row.get("row_id"))):
            expected = None
        if row.get("row_hash") != expected:
            problems.append(f"{row.get('row_id')}: generated columns were edited (row_hash mismatch)")
            continue
        verdict = str(row.get("human_verdict") or "").strip().lower()
        if not verdict:
            continue
        if verdict not in JUDGE_VERDICTS:
            problems.append(f"{row.get('row_id')}: verdict {verdict!r} is not one of {JUDGE_VERDICTS}")
            continue
        if verdict != "supported" and not str(row.get("human_rationale") or "").strip():
            problems.append(f"{row.get('row_id')}: {verdict} needs a rationale")
            continue
        counts[verdict] += 1
        summary.completed_rows += 1
        if verdict != "cannot_judge":
            summary.verdicts[str(row["claim_id"])] = verdict == "supported"
    _check_reviewer(reviewer, problems)
    summary.reviewer = {key: (value.isoformat() if isinstance(value, (date, datetime)) else value)
                        for key, value in reviewer.items()}
    if summary.completed_rows < summary.rows:
        problems.append(f"{summary.rows - summary.completed_rows} of {summary.rows} rows have no valid verdict")
    summary.metrics["verdict_counts"] = counts
    if problems:
        summary.status = "invalid" if any("edited" in p or "names a system" in p or "not a judge" in p
                                          or "duplicate" in p or "conflicting" in p for p in problems) else "incomplete"
    else:
        summary.status = "complete"
    return summary
