"""R4 evidence: drive the real Streamlit app through the 12-step workflow and save what it showed.

Uses streamlit.testing AppTest (headless) against src/diligence/ui/app.py, the real five-agent graph,
the MCP evidence server over stdio, the Checkpoint 3.1 retriever and the verified price snapshot.
Writes, per step, the page's status banner, metrics and tables (as Markdown), plus the exported
memos, to the output directory. Nothing is recorded that the app did not display or export.

    python scripts/r4_ui_walkthrough.py --output-dir docs/remediation/r4-runs
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import shutil
import tempfile
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from streamlit.testing.v1 import AppTest  # noqa: E402

from diligence.infrastructure.run_store import RunStore  # noqa: E402
from diligence.reporting.assessment_report import export_assessment_docx, export_assessment_markdown  # noqa: E402

APP = str(ROOT / "src" / "diligence" / "ui" / "app.py")
STORAGE = "file:data/workloads/synthetic-storage-migration.json"
GPU = "fixture:gpu"


def _table(frame) -> str:
    def cell(value) -> str:
        return str(value).replace("|", "/").replace("\n", " ")

    header = "| " + " | ".join(map(cell, frame.columns)) + " |"
    rule = "|" + "---|" * len(frame.columns)
    rows = ["| " + " | ".join(cell(v) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([header, rule, *rows])


class Walkthrough:
    def __init__(self, output: Path, db: Path, transport: str, as_of: date) -> None:
        self.output = output
        self.db = db
        os.environ["DILIGENCE_UI_DB"] = str(db)
        os.environ["DILIGENCE_UI_TRANSPORT"] = transport
        self.at = AppTest.from_file(APP, default_timeout=600)
        self.at.run()
        self.at.date_input(key="as_of").set_value(as_of)
        self.at.run()
        self.steps: list[dict] = []

    def click(self, label: str) -> float:
        started = time.monotonic()
        self.at.button[[b.label for b in self.at.button].index(label)].click().run()
        return round(time.monotonic() - started, 1)

    def snapshot(self, name: str, note: str, seconds: float | None = None, tables: tuple[str, ...] = ()) -> None:
        at = self.at
        lines = [f"# {name}", "", note, ""]
        for kind in ("success", "info", "warning", "error"):
            for element in getattr(at, kind):
                lines.append(f"- {kind.upper()}: {element.value}")
        if at.metric:
            lines += ["", "| Metric | Value |", "|---|---|", *[f"| {m.label} | {m.value} |" for m in at.metric]]
        for df in at.dataframe:
            frame = df.value
            if tables and not any(column in frame.columns for column in tables):
                continue
            lines += ["", _table(frame)]
        path = self.output / f"{name}.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.steps.append({"step": name, "note": note, "seconds": seconds,
                           "errors": [e.value for e in at.error], "exceptions": [str(e.value) for e in at.exception]})

    def export(self, case_id: str, name: str) -> None:
        run = RunStore(self.db).latest(case_id)
        export_assessment_markdown(run, self.output / f"{name}.memo.md")
        export_assessment_docx(run, self.output / f"{name}.memo.docx")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="docs/remediation/r4-runs")
    parser.add_argument("--transport", choices=("stdio", "memory"), default="stdio")
    parser.add_argument("--as-of", default="2026-12-14")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    output = Path(args.output_dir)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    db = Path(tempfile.mkdtemp(prefix="r4-walkthrough-")) / "r4.sqlite3"  # scratch store, not evidence
    w = Walkthrough(output, db, args.transport, date.fromisoformat(args.as_of))
    at = w.at

    w.snapshot("00-empty", "Before any assessment: no results are shown.")

    # 1-4: synthetic workload, vendor proposal, constraints, start
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_area(key=f"proposal:{STORAGE}").set_value(
        "Our managed storage tier delivers 16,000 IOPS baseline on gp3 at no extra charge. "
        "Throughput of 1,000 MiB/s is included as baseline.")
    at.text_input(key=f"budget:{STORAGE}").set_value("1600")
    at.selectbox(key=f"period:{STORAGE}").set_value("monthly")
    at.selectbox(key=f"view:{STORAGE}").set_value("amortized")
    at.text_input(key=f"caseid:{STORAGE}").set_value("storage-migration")
    seconds = w.click("Start new assessment")
    w.snapshot("01-storage-assessment", "Steps 1-7: storage workload + vendor proposal + budget 1600 USD/month "
               "(monthly, amortized); agent events, evidence, candidates, conflicts.", seconds)
    run = RunStore(db).latest("storage-migration")
    leading = run.memo.figures.get("leading_candidate") if run.memo else ""
    if leading:
        at.selectbox(key="calc_cand").set_value(leading).run()
        w.snapshot("02-leading-candidate-calculations", f"Step 8: cost lines, terms, capacity and constraints "
                   f"for {leading}.", tables=("Formula", "Term (months)", "Dimension", "Constraint"))
    w.export("storage-migration", "03-storage-draft")

    # 11: human review (requester cannot approve; second reviewer decides)
    if run.status in ("awaiting_human", "escalated"):
        at.text_input(key="requester").set_value("analyst-a")
        at.text_input(key="request_note").set_value("please check the 3-year commitment")
        w.click("Request human review")
        at.text_input(key="reviewer").set_value("analyst-a")
        at.text_input(key="reason").set_value("self approval attempt")
        w.click("Record decision")
        w.snapshot("04-self-approval-refused", "Step 11: the requester tries to approve their own request.",
                   tables=("Check",))
        at.text_input(key="reviewer").set_value("reviewer-b")
        if run.status == "awaiting_human":
            at.selectbox(key="decision").set_value("approved")
        else:
            at.selectbox(key="decision").set_value("rejected")
        at.text_input(key="reason").set_value("figures and citations checked against the evidence")
        w.click("Record decision")
        w.snapshot("05-human-decision", "Step 11: a second reviewer records the decision; release gate.",
                   tables=("Check",))
        w.export("storage-migration", "06-storage-human-reviewed")

    # 10: modified workload on a new case, rerun as v2
    # set every input explicitly: the form keeps earlier values per workload
    at.selectbox(key="choice").set_value(STORAGE).run()
    at.text_area(key=f"proposal:{STORAGE}").set_value("")
    at.text_input(key=f"budget:{STORAGE}").set_value("1500")
    at.selectbox(key=f"period:{STORAGE}").set_value("monthly")
    at.selectbox(key=f"view:{STORAGE}").set_value("amortized")
    at.text_input(key=f"caseid:{STORAGE}").set_value("storage-change")
    seconds = w.click("Start new assessment")
    w.snapshot("07a-storage-change-v1", "Step 10 (before): budget 1500 USD/month (monthly, amortized), no vendor "
               "proposal, 6000 IOPS / 250 MiB/s.", seconds, tables=("Run-rate USD/mo (known)",))
    key = "case:storage-change"
    at.selectbox(key="choice").set_value(key).run()
    at.text_input(key=f"iops:{key}").set_value("8000")
    at.text_input(key=f"mibs:{key}").set_value("400")
    seconds = w.click("Rerun current case as a new version")
    w.snapshot("07b-modified-workload-v2", "Step 10 (after): only IOPS 6000 -> 8000 and throughput 250 -> 400 "
               "MiB/s changed; rerun as v2.", seconds, tables=("Version", "Before", "Run-rate USD/mo (known)", "Kind"))
    w.export("storage-change", "08-storage-change-v2")

    # alternative architectures with actual TCO: GPU workload
    at.selectbox(key="choice").set_value(GPU).run()
    at.text_input(key=f"caseid:{GPU}").set_value("gpu-inference")
    seconds = w.click("Start new assessment")
    w.snapshot("09-gpu-alternatives", "GPU workload: three alternative architectures with candidate-specific TCO.",
               seconds, tables=("Run-rate USD/mo (known)", "Kind"))
    w.export("gpu-inference", "10-gpu")

    # missing evidence / declared missing input: the original storage fixture
    at.selectbox(key="choice").set_value("fixture:storage").run()
    at.text_input(key="caseid:fixture:storage").set_value("storage-fixture")
    seconds = w.click("Start new assessment")
    w.snapshot("11-declared-missing-input", "Storage fixture that declares a missing input: escalated.", seconds,
               tables=("Kind", "Check"))
    w.export("storage-fixture", "12-storage-fixture-escalated")

    summary = {"transport": args.transport, "as_of": args.as_of, "steps": w.steps,
               "cases": {case: {"version": r.request.case_version, "status": r.status,
                                "tool_calls": len(r.tool_calls),
                                "denied": sum(not c.allowed for c in r.tool_calls),
                                "leading": r.memo.figures.get("leading_candidate") if r.memo else None}
                         for case in RunStore(db).case_ids() for r in [RunStore(db).latest(case)]}}
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary["cases"], indent=2))
    failures = [s for s in w.steps if s["exceptions"]]
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
