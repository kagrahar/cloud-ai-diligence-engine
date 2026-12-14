"""Final verification: drive the real Streamlit app through the five required demonstrations.

Uses streamlit.testing AppTest (headless) against src/diligence/ui/app.py with the real five-agent
graph, the MCP evidence server, the Checkpoint 3.1 retriever and the verified price snapshot. With
--model-proposals the Architecture Specialist's model-proposal step calls a live Ollama model; the
model's responses, latency, tokens and the tools' verdicts are stored in each run and saved here.

Demonstrations (all inputs SYNTHETIC):
  D1 valid enterprise storage migration -> draft -> human review -> release gate -> export
  D2 vendor claim that conflicts with authoritative evidence
  D3 alternative architecture comparison with candidate-specific TCO (GPU workload, vendor design review)
  D4 missing-evidence escalation (an evidence corpus copy with the gp3 baseline passages withheld)
  D5 modified workload (D2's case, IOPS and throughput raised) re-evaluated as a new version

    python scripts/final_verification_walkthrough.py --output-dir docs/remediation/final-runs \
        --model-proposals --ollama-model qwen3.5:9b
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from diligence.infrastructure.run_store import RunStore  # noqa: E402
from scripts.r4_ui_walkthrough import Walkthrough  # noqa: E402

STORAGE = "file:data/workloads/synthetic-storage-migration.json"
GPU = "fixture:gpu"
CORPUS = ROOT / "data" / "evidence" / "checkpoint31" / "aws-gp3-evidence.json"
WITHHELD = ("aws-gp3-iops-1", "aws-gp3-throughput-1", "aws-gp3-migration-cost-1")


def _start(w: Walkthrough, choice: str, case_id: str, proposal: str, budget: str) -> float:
    at = w.at
    at.selectbox(key="choice").set_value(choice).run()
    # set every input explicitly: the form keeps earlier values per workload
    at.text_area(key=f"proposal:{choice}").set_value(proposal)
    at.text_input(key=f"budget:{choice}").set_value(budget)
    at.selectbox(key=f"period:{choice}").set_value("monthly")
    at.selectbox(key=f"view:{choice}").set_value("amortized")
    at.text_input(key=f"caseid:{choice}").set_value(case_id)
    return w.click("Start new assessment")


def _summary(run) -> dict:
    proposals = run.architecture.model_proposals if run.architecture else None
    rounds = (proposals or {}).get("rounds", [])
    return {
        "version": run.request.case_version,
        "status": run.status,
        "escalation_reasons": list(run.escalation_reasons),
        "leading": run.memo.figures.get("leading_candidate") if run.memo else None,
        "candidates": [{"id": c.candidate_id, "profile": c.objective_profile, "status": c.status,
                        "config": f"{c.region} {c.compute.instance_count} x {c.compute.spec.instance_type} "
                                  f"({c.compute.purchase_option}); {c.storage.volume_count} x "
                                  f"{c.storage.volume_type}; {c.resilience.pattern}",
                        "run_rate_known_usd": str(r.monthly_run_rate_known_usd) if r else None,
                        "terms_known_usd": dict(r.term_known_usd) if r else None}
                       for c in (run.architecture.selected if run.architecture else ())
                       for r in [run.financial_for(c.candidate_id)]],
        "conflicts": [f"{c.claim_source}: {c.parameter}={c.claimed_value} vs {c.authoritative_value} "
                      f"({c.resolution})" for c in (run.evidence.conflicts if run.evidence else ())],
        "vendor_design_findings": [f"{f.status} {f.category}: {f.detail}" for f in
                                   (run.architecture.vendor_design.findings
                                    if run.architecture and run.architecture.vendor_design else ())],
        "model_proposals": None if proposals is None else {
            "status": proposals.get("status"), "summary": proposals.get("summary"),
            "models": sorted({f"{r['model'].get('provider')}:{r['model'].get('model')}" for r in rounds}),
            "latency_ms": [r["model"].get("latency_ms") for r in rounds],
            "tokens": [(r["model"].get("prompt_tokens"), r["model"].get("completion_tokens")) for r in rounds],
        },
        "tool_calls": len(run.tool_calls),
        "denied_tool_calls": sum(not c.allowed for c in run.tool_calls),
        "review_decisions": [r.decision for r in run.reviews],
        "human_decision": run.human_decision.action if run.human_decision else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="docs/remediation/final-runs")
    parser.add_argument("--transport", choices=("stdio", "memory"), default="stdio")
    parser.add_argument("--as-of", default="2026-12-14")
    parser.add_argument("--model-proposals", action="store_true", help="live Ollama model-proposal step")
    parser.add_argument("--ollama-model", default="qwen3.5:9b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    output = Path(args.output_dir)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    scratch = Path(tempfile.mkdtemp(prefix="final-walkthrough-"))
    db = scratch / "final.sqlite3"  # scratch store; what matters is saved to the output directory
    withheld = scratch / "corpus-gp3-baseline-withheld.json"
    chunks = [c for c in json.loads(CORPUS.read_text(encoding="utf-8")) if c["chunk_id"] not in WITHHELD]
    withheld.write_text(json.dumps(chunks), encoding="utf-8")

    w = Walkthrough(output, db, args.transport, date.fromisoformat(args.as_of))
    at = w.at
    if args.model_proposals:
        at.toggle(key="model_proposals").set_value(True).run()
        at.text_input(key="ollama_model").set_value(args.ollama_model)
        at.text_input(key="ollama_url").set_value(args.ollama_url)
        at.run()
    tables = ("Run-rate USD/mo (known)", "Conflict", "Finding", "Tool verdict", "Kind")

    # D1 -- valid enterprise storage migration
    seconds = _start(w, STORAGE, "fv-storage", "Proposed design: one m6i.4xlarge in us-east-1 with an 8,192 GiB "
                     "gp3 volume provisioned at 6,000 IOPS and 250 MiB/s, plus hourly EBS snapshots.", "2000")
    w.snapshot("D1-01-storage-assessment", "D1: storage migration, budget 2,000 USD/month (monthly, amortized), "
               "vendor design stated.", seconds, tables=tables)
    run = RunStore(db).latest("fv-storage")
    w.export("fv-storage", "D1-02-storage-draft")
    if run.status in ("awaiting_human", "escalated"):
        at.text_input(key="requester").set_value("analyst-a")
        at.text_input(key="request_note").set_value("final verification D1")
        w.click("Request human review")
        at.text_input(key="reviewer").set_value("analyst-a")
        at.text_input(key="reason").set_value("self approval attempt")
        w.click("Record decision")
        w.snapshot("D1-03-self-approval-refused", "D1: the requester tries to approve their own request.",
                   tables=("Check",))
        at.text_input(key="reviewer").set_value("reviewer-b")
        at.selectbox(key="decision").set_value("approved" if run.status == "awaiting_human" else "rejected")
        at.text_input(key="reason").set_value("figures, citations and vendor review checked")
        w.click("Record decision")
        w.snapshot("D1-04-human-decision", "D1: a second reviewer decides; release gate.", tables=("Check",))
        w.export("fv-storage", "D1-05-storage-human-reviewed")

    # D2 -- vendor claim conflicting with authoritative evidence
    seconds = _start(w, STORAGE, "fv-vendor-conflict", "gp3 volumes include a baseline of 16,000 IOPS and 1,000 "
                     "MiB/s at no extra cost, so no performance provisioning is needed.", "2000")
    w.snapshot("D2-01-vendor-conflict", "D2: vendor claims gp3 baseline 16,000 IOPS and 1,000 MiB/s.", seconds,
               tables=tables)
    w.export("fv-vendor-conflict", "D2-02-vendor-conflict")

    # D5 -- modified workload re-evaluated as a new version of D2's case
    key = "case:fv-vendor-conflict"
    at.selectbox(key="choice").set_value(key).run()
    at.text_input(key=f"iops:{key}").set_value("8000")
    at.text_input(key=f"mibs:{key}").set_value("400")
    seconds = w.click("Rerun current case as a new version")
    w.snapshot("D5-01-modified-workload-v2", "D5: only IOPS 6000 -> 8000 and throughput 250 -> 400 MiB/s "
               "changed; rerun as v2.", seconds, tables=("Version", "Before", *tables))
    w.export("fv-vendor-conflict", "D5-02-modified-workload-v2")

    # D3 -- alternative architectures with candidate-specific TCO (GPU), vendor design reviewed
    seconds = _start(w, GPU, "fv-gpu", "Proposed design: one g5.12xlarge instance (4 x NVIDIA A10G with 24 GB "
                     "each) in us-east-1 with a 2,048 GiB gp3 volume at 20,000 IOPS and 500 MiB/s.", "9000")
    w.snapshot("D3-01-gpu-alternatives", "D3: GPU workload, budget 9,000 USD/month; three alternatives and the "
               "vendor's design checked.", seconds, tables=tables)
    gpu = RunStore(db).latest("fv-gpu")
    for candidate in (gpu.architecture.selected if gpu.architecture else ()):
        at.selectbox(key="calc_cand").set_value(candidate.candidate_id).run()
        w.snapshot(f"D3-02-calculations-{candidate.candidate_id}", f"D3: cost lines, terms, capacity and "
                   f"constraints for {candidate.candidate_id} ({candidate.objective_profile}).",
                   tables=("Formula", "Term (months)", "Dimension", "Constraint"))
    w.export("fv-gpu", "D3-03-gpu")

    # D4 -- missing evidence: the gp3 baseline passages are withheld from the corpus (test condition)
    at.text_input(key="corpus_path").set_value(str(withheld))
    at.run()
    seconds = _start(w, STORAGE, "fv-missing-evidence", "", "2000")
    w.snapshot("D4-01-missing-evidence", f"D4: evidence corpus copy without {list(WITHHELD)} (SYNTHETIC test "
               "condition); escalation expected.", seconds, tables=("Kind", "Evidence ID", "Check"))
    w.export("fv-missing-evidence", "D4-02-missing-evidence")
    at.text_input(key="corpus_path").set_value("")
    at.run()

    store = RunStore(db)
    summary = {"transport": args.transport, "as_of": args.as_of,
               "model_proposals": args.model_proposals, "ollama_model": args.ollama_model if args.model_proposals else None,
               "steps": w.steps,
               "cases": {case: _summary(store.latest(case)) for case in store.case_ids()},
               "versions": {case: [{"version": r.request.case_version, "status": r.status}
                                   for r in store.versions(case)] for case in store.case_ids()}}
    for case in store.case_ids():
        (output / f"run-{case}.json").write_text(store.latest(case).model_dump_json(indent=1), encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps({case: {k: v for k, v in info.items() if k in ("version", "status", "leading")}
                      for case, info in summary["cases"].items()}, indent=2))
    failures = [s for s in w.steps if s["exceptions"]]
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
