"""R6 live: assemble the deliverable result files from a completed run folder.

Writes ``R6-live-evaluation-results.json`` and ``R6-judge-results.json``. Every figure is copied or
summed from the run's own files (scored report, judged predictions, per-call model logs, injection
report, run metadata); nothing is estimated. The 14 December results are attached as a separately
labelled reference: a different holdout and different code, so not a controlled comparison.

Usage:
    python scripts/r6_live_report.py --run-dir evals/r6/<run> --output-dir <dir> \
        [--baseline-report evals/final/colab-qwen3.5-9b-20261214-2028/holdout-all-modes/report.json] \
        [--judge-agreement-worksheet <completed.xlsx>]
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from diligence.evaluation.runner import read_jsonl  # noqa: E402
from r6_judge_agreement import agreement  # noqa: E402

MODES = ("prompt_only", "single_agent_react_rag", "full_multi_agent")


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _calls(run_dir: Path) -> list[dict]:
    calls = []
    for log in sorted(run_dir.glob("predictions-*/model-calls.jsonl")):
        calls += read_jsonl(log)
    return calls


def _call_totals(calls: list[dict]) -> dict:
    latencies = [c["wall_ms"] for c in calls if c.get("wall_ms") is not None]
    return {"calls": len(calls), "failed_calls": sum(1 for c in calls if c.get("status") != "success"),
            "failure_statuses": dict(Counter(c.get("status") for c in calls if c.get("status") != "success")),
            "retried_calls": sum(1 for c in calls if (c.get("attempts") or 0) > 1),
            "transport_attempts": sum(int(c.get("attempts") or 0) for c in calls),
            "prompt_tokens": sum(int(c.get("prompt_tokens") or 0) for c in calls),
            "completion_tokens": sum(int(c.get("completion_tokens") or 0) for c in calls),
            "model_wall_ms_total": sum(latencies),
            "model_wall_ms_median": int(statistics.median(latencies)) if latencies else None,
            "max_prompt_chars": max((c.get("prompt_chars") or 0 for c in calls), default=0)}


def _derived(items: list[dict], metrics: dict | None) -> dict:
    """Figures computed here from recorded values (the scorer does not report them); definitions included."""
    oversights = (metrics or {}).get("oversights") or {}
    identified, extra = oversights.get("identified"), len(oversights.get("unlabeled_flags") or [])
    outside = [p["wall_ms"] - (p.get("model_call_log") or {}).get("model_wall_ms", 0) for p in items if "wall_ms" in p]
    return {
        "oversight_precision": (round(identified / (identified + extra), 4) if identified is not None and identified + extra
                                else None),
        "oversight_precision_definition": "labelled oversights identified / (identified + flags raised outside the labels, "
                                          "including 'other'); an unlabelled flag may still be a genuine finding",
        "non_model_ms_median": int(statistics.median(outside)) if outside else None,
        "non_model_ms_definition": "per-case wall time minus time inside model calls: tools, retrieval, orchestration, "
                                   "scoring of groundedness",
    }


def evaluation_results(run_dir: Path, baseline: dict | None) -> dict:
    scored = run_dir / "holdout-all-modes"
    report = _load(scored / "report.json") or {}
    predictions = {mode: (_load(scored / f"predictions-{mode}.json") or {}).get("predictions", []) for mode in MODES}
    calls = _calls(run_dir)
    modes = {}
    for mode in MODES:
        items = predictions[mode]
        metrics = (report.get("modes", {}).get(mode) or {}).get("metrics", {}).get("holdout")
        modes[mode] = {
            "live_model": (report.get("modes", {}).get(mode) or {}).get("live_model"),
            "attempts_recorded": len(items),
            "final_status_counts": dict(Counter(p.get("status") for p in items)),
            "handoff_counts": dict(Counter(p.get("handoff") for p in items)),
            "errors": [{"case_id": p["case_id"], "error": p.get("error")} for p in items if p.get("status") == "error"],
            "model_calls": _call_totals([c for c in calls if c.get("mode") == mode]),
            "wall_ms_per_case": {"median": int(statistics.median([p["wall_ms"] for p in items if "wall_ms" in p]))
                                 if any("wall_ms" in p for p in items) else None},
            "metrics": metrics,
            "derived": _derived(items, metrics),
        }
    reference = None
    if baseline:
        reference = {"label": "14 December 2026 live run (17-case holdout, pre-R6 code). Different cases and code: "
                              "shown for context only, NOT a controlled before/after comparison.",
                     "modes": {mode: {key: (info["metrics"]["holdout"] or {}).get(key)
                                      for key in ("cases", "status_accuracy", "escalation", "conflicts", "oversights")}
                               for mode, info in baseline.get("modes", {}).items()}}
    return {
        "label": "Live qwen3.5:9b evaluation of the frozen R6 implementation on the fresh R6 holdout (SYNTHETIC cases). "
                 "Figures are copied or summed from the run's own files.",
        "run_metadata": _load(run_dir / "run-metadata.json"),
        "scoring_run": report.get("run"),
        "dataset": report.get("dataset"),
        "attempts": {"expected": 75, "recorded": sum(len(v) for v in predictions.values()),
                     "resumed_from_checkpoint": {m: ((_load(scored / f"predictions-{m}.json") or {}).get("metadata") or {})
                                                 .get("resumed_from_checkpoint") for m in MODES}},
        "modes": modes,
        "injection_screen": _load(run_dir / "injection" / "report.json"),
        "manual_artifacts": report.get("manual_artifacts"),
        "release_gate": report.get("release_gate"),
        "reference_not_controlled": reference,
    }


def judge_results(run_dir: Path, worksheet: str | None) -> dict:
    scored = run_dir / "holdout-all-modes"
    report = _load(scored / "report.json") or {}
    per_mode, verdicts = {}, []
    for mode in MODES:
        data = _load(scored / f"predictions-{mode}.json") or {"predictions": []}
        records = []
        for prediction in data["predictions"]:
            judge = (prediction.get("groundedness") or {}).get("judge") or {}
            for v in judge.get("verdicts", []):
                records.append({"mode": mode, "case_id": prediction["case_id"], **v})
        decided = [r for r in records if r.get("supported") is not None]
        calls = [r.get("judge_call") or {} for r in records]
        latencies = [c["latency_ms"] for c in calls if c.get("latency_ms")]
        summary = ((report.get("modes", {}).get(mode) or {}).get("metrics", {}).get("holdout") or {}).get(
            "groundedness", {}).get("judge")
        per_mode[mode] = {
            "summary": summary,
            "verdict_distribution": {"supported": sum(1 for r in decided if r["supported"]),
                                     "not_supported": sum(1 for r in decided if not r["supported"]),
                                     "undecided": len(records) - len(decided)},
            "undecided_reasons": dict(Counter(r.get("reason") for r in records if r.get("supported") is None)),
            "context": {"verdicts_with_omitted_context": sum(1 for r in records if r.get("omitted_context")),
                        "verdicts_with_truncated_context": sum(1 for r in records if r.get("truncated_context")),
                        "max_prompt_chars": max((r.get("prompt_chars") or 0 for r in records), default=0)},
            "judge_calls": {"calls": len(records), "retried": sum(1 for c in calls if (c.get("attempts") or 0) > 1),
                            "prompt_tokens": sum(int(c.get("prompt_tokens") or 0) for c in calls),
                            "completion_tokens": sum(int(c.get("completion_tokens") or 0) for c in calls),
                            "latency_ms_median": int(statistics.median(latencies)) if latencies else None,
                            "latency_ms_total": sum(latencies)},
        }
        verdicts += records
    return {
        "label": "Independent judge results for the live R6 run. Judge-human agreement stays UNVERIFIED until a "
                 "completed, validated human claim-labelling worksheet is loaded; it is never estimated.",
        "judge": (report.get("run") or {}).get("judge"),
        "judge_settings": (report.get("run") or {}).get("judge_settings"),
        "model_under_test": (report.get("run") or {}).get("model"),
        "per_mode": per_mode,
        "human_agreement": agreement(worksheet, scored),
        "release_gate_kappa_source_note": "From R6.1 (OI-18) the release gate takes kappa only from the validated "
                                          "judge-agreement worksheet; citation-audit verdicts are not used.",
        "verdicts": verdicts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--baseline-report", default=None)
    parser.add_argument("--judge-agreement-worksheet", default=None)
    parser.add_argument("--prefix", default="R6", help="output file prefix (R6.1 runs: R6.1)")
    args = parser.parse_args(argv)
    run_dir, output = Path(args.run_dir), Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    baseline = _load(Path(args.baseline_report)) if args.baseline_report else None
    for name, payload in ((f"{args.prefix}-live-evaluation-results.json", evaluation_results(run_dir, baseline)),
                          (f"{args.prefix}-judge-results.json", judge_results(run_dir, args.judge_agreement_worksheet))):
        (output / name).write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        print(f"wrote {output / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
