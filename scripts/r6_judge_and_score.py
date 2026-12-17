"""R6 Tasks 3/7/8: judge saved predictions with an independent model, then score and gate.

Phase 1 (``evaluate``) writes predictions without a judge. This script then:
1. re-computes groundedness for every saved prediction with the judge model (all material claims,
   or a seeded stratified sample when --judge-max-claims is set), never reading labels;
2. scores the judged predictions against the labels, validates any completed human worksheets, and
   applies the release gate.

The judge should be a different model family from the model under test; the report records both.

Evaluation capture (R6 live run): the judge's context window is pinned (``--judge-context-window``,
default 32768) and recorded; a prompt too long for it is refused and counted as undecided rather than
cut. Each judged prediction is appended to ``<output-dir>/judged.jsonl`` as soon as it finishes;
``--resume`` keeps those and judges only the rest.

Usage:
    python scripts/r6_judge_and_score.py --predictions-dir <dir> [<dir> ...] --output-dir <dir> \
        --labels data/evals/r6_holdout_labels.json --judge-model gemma3:12b --model-under-test ollama:qwen3.5:9b
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from diligence.cli import _FixedOllamaJudge  # noqa: E402
from diligence.evaluation.groundedness import evaluate_prediction  # noqa: E402
from diligence.evaluation.runner import (_append_jsonl, load_predictions, read_jsonl, run_info, score,  # noqa: E402
                                         write_outputs)

CORPUS = ROOT / "data/evidence/checkpoint31/aws-gp3-evidence.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions-dir", nargs="+", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--judge-model", default=None, help="Ollama judge model (omit to score without a judge)")
    parser.add_argument("--judge-max-claims", type=int, default=None)
    parser.add_argument("--judge-context-window", type=int, default=32768)
    parser.add_argument("--resume", action="store_true", help="Keep predictions already judged in --output-dir/judged.jsonl")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--model-under-test", default=None, help="e.g. ollama:qwen3.5:9b (recorded for the gate)")
    parser.add_argument("--live-modes", nargs="*", default=["prompt_only", "single_agent_react_rag", "full_multi_agent"])
    parser.add_argument("--transport", default="stdio")
    parser.add_argument("--manual-citation-audit", default=None)
    parser.add_argument("--manual-review-baseline", default=None)
    parser.add_argument("--judge-agreement-worksheet", default=None,
                        help="completed judge-agreement.xlsx (R6.1, OI-18: the only source of judge-human kappa)")
    parser.add_argument("--judge-agreement-registered-sha256", default=None,
                        help="registration digest recorded before the judge ran")
    args = parser.parse_args(argv)

    predicted = {"metadata": {}, "predictions": {}}
    for directory in args.predictions_dir:
        loaded = load_predictions(directory)
        predicted["metadata"] = predicted["metadata"] or loaded["metadata"]
        for mode, items in loaded["predictions"].items():
            predicted["predictions"].setdefault(mode, items)

    judge = (_FixedOllamaJudge(args.judge_model, args.base_url, args.judge_context_window)
             if args.judge_model else None)
    judge_name = f"ollama:{args.judge_model}" if args.judge_model else None
    corpus = {item["chunk_id"]: item for item in json.loads(CORPUS.read_text(encoding="utf-8"))}
    checkpoint = Path(args.output_dir) / "judged.jsonl"
    done = {(r["mode"], r["case_id"]): r["groundedness"] for r in read_jsonl(checkpoint)} if args.resume else {}
    if not args.resume and checkpoint.exists():
        raise SystemExit(f"{checkpoint} exists: pass --resume to keep it, or choose a new --output-dir")
    for mode, items in predicted["predictions"].items():
        for prediction in items:
            key = (mode, prediction["case_id"])
            if key in done:
                prediction["groundedness"] = done[key]
                print(f"{mode} {prediction['case_id']}: kept from checkpoint", flush=True)
                continue
            began = time.monotonic()
            prediction["groundedness"] = evaluate_prediction(prediction, corpus, judge, args.judge_max_claims, judge_name)
            _append_jsonl(checkpoint, {"mode": mode, "case_id": prediction["case_id"],
                                       "seconds": round(time.monotonic() - began, 1),
                                       "groundedness": prediction["groundedness"]})
            judged = (prediction["groundedness"].get("judge") or {}).get("judged")
            print(f"{mode} {prediction['case_id']}: {prediction['groundedness']['material_claims']} claims, "
                  f"judged {judged} in {time.monotonic() - began:.1f}s", flush=True)

    info = run_info(args.model_under_test, judge_name, args.transport)
    info["judge_settings"] = {"context_window": args.judge_context_window if judge else None,
                              "min_chars_per_token_guard": _FixedOllamaJudge.MIN_CHARS_PER_TOKEN if judge else None,
                              "max_claims_per_case": args.judge_max_claims,
                              "resumed_from_checkpoint": sorted(f"{m}|{c}" for m, c in done)}
    report = score(predicted, args.labels, live_modes=tuple(args.live_modes),
                   manual_citation_audit=args.manual_citation_audit,
                   manual_review_baseline=args.manual_review_baseline, run_info=info,
                   judge_agreement=args.judge_agreement_worksheet,
                   judge_agreement_registered_sha256=args.judge_agreement_registered_sha256)
    for path in write_outputs(args.output_dir, predicted, report):
        print(f"wrote {path}")
    print(json.dumps(report["release_gate"], indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
