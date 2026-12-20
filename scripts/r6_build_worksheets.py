"""R6 Task 6: build the human-review worksheets.

* manual-architecture-review.xlsx from the fresh holdout INPUTS only (no labels, no system output).
* manual-citation-audit.xlsx from the predictions of an actual evaluation run (claims and the
  passages they cite); the human verdict columns are left blank.
* label-review.xlsx (--label-review): the holdout inputs with their expected labels, for an
  independent check of the labels (a separate task from the blind architecture review).
* judge-agreement.xlsx (--judge-agreement): a pre-registered, seeded sample of material claims with
  the exact judge context, for measuring judge-human agreement. Build it BEFORE the judge runs.

Usage:
    python scripts/r6_build_worksheets.py --predictions-dir evals/r6/<run>/holdout-all-modes \
        --run-label "<run id>" --output-dir docs/remediation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from diligence.evaluation.cases import load_cases  # noqa: E402
from diligence.evaluation.manual_artifacts import (build_architecture_review, build_citation_audit,  # noqa: E402
                                                   build_judge_agreement, build_label_review)

CASES = ROOT / "data/evals/r6_holdout_cases.json"
LABELS = ROOT / "data/evals/r6_holdout_labels.json"
CORPUS = ROOT / "data/evidence/checkpoint31/aws-gp3-evidence.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions-dir", default=None, help="Run folder with predictions-<mode>.json files")
    parser.add_argument("--run-label", default="")
    parser.add_argument("--output-dir", default="docs/remediation")
    parser.add_argument("--modes", nargs="+", default=["full_multi_agent", "single_agent_react_rag"])
    parser.add_argument("--label-review", action="store_true", help="Also build label-review.xlsx")
    parser.add_argument("--cases", default=str(CASES), help="holdout inputs (R6.1: data/evals/r61_holdout_cases.json)")
    parser.add_argument("--labels", default=str(LABELS), help="holdout labels (label review only)")
    parser.add_argument("--judge-agreement", nargs="*", default=None, metavar="PREDICTIONS_DIR",
                        help="Build only judge-agreement.xlsx from these prediction folders (all modes)")
    args = parser.parse_args(argv)
    if args.judge_agreement is not None:
        predictions = []
        for directory in args.judge_agreement:
            for path in sorted(Path(directory).glob("predictions-*.json")):
                predictions += json.loads(path.read_text(encoding="utf-8"))["predictions"]
        target = Path(args.output_dir) / "judge-agreement.xlsx"
        rows = build_judge_agreement(target, predictions, args.run_label or " ".join(args.judge_agreement))
        from diligence.evaluation.manual_artifacts import validate_judge_agreement
        digest = validate_judge_agreement(target).metrics.get("registration_sha256")
        print(f"judge-agreement.xlsx: {rows} claims sampled from {len(predictions)} predictions (before judging)")
        print(f"registration_sha256: {digest}")  # R6.1 (OI-18): record before the judge runs
        return 0
    output = Path(args.output_dir)
    metadata, cases = load_cases(Path(args.cases), ROOT)
    count = build_architecture_review(output / "manual-architecture-review.xlsx", cases, metadata["dataset_version"])
    print(f"manual-architecture-review.xlsx: {count} cases")
    if args.label_review:
        labels = json.loads(Path(args.labels).read_text(encoding="utf-8"))
        count = build_label_review(output / "label-review.xlsx", cases, labels, metadata["dataset_version"])
        print(f"label-review.xlsx: {count} cases")
    if args.predictions_dir:
        corpus = {item["chunk_id"]: item for item in json.loads(CORPUS.read_text(encoding="utf-8"))}
        predictions = []
        for mode in args.modes:
            path = Path(args.predictions_dir) / f"predictions-{mode}.json"
            if path.exists():
                predictions += json.loads(path.read_text(encoding="utf-8"))["predictions"]
        rows = build_citation_audit(output / "manual-citation-audit.xlsx", predictions, corpus,
                                    args.run_label or str(args.predictions_dir))
        print(f"manual-citation-audit.xlsx: {rows} claim/passage rows from {len(predictions)} predictions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
