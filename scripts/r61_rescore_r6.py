"""R6.1 SEPARATE ANALYSIS: corrected scoring of the preserved R6 predictions (OI-13, OI-16).

This is not a new measurement and does not replace any R6 result. It re-scores the R6 predictions exactly as
recorded, changing only the two evaluation defects R6.1 corrected:

* OI-13: the independent reference TCO now prices the one-time initial cross-region copy (evaluation/reference_tco.py);
  each recorded candidate configuration is re-priced with the same exclusions the R6 reference applied.
* OI-16: vendor-design ``availability_dr`` findings map to the ``availability_dr`` oversight category instead of
  ``other``; oversights are recomputed from the recorded finding texts and vendor-design findings.

No system output is changed; labels are not changed. The R6 files are read, never written. Output goes to its own
folder, labelled as a post-hoc corrected-scoring analysis.

Usage:
    python scripts/r61_rescore_r6.py --predictions-dir evals/r6/colab-qwen3.5-9b-20261215-1816/holdout-all-modes \
        --labels data/evals/r6_holdout_labels.json --output-dir evals/r6.1/rescoring-r6-live
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from diligence.evaluation.modes import VENDOR_OVERSIGHT, categories_in  # noqa: E402
from diligence.evaluation.reference_tco import reference_cost  # noqa: E402
from diligence.evaluation.scoring import load_labels, score_predictions  # noqa: E402

PRICING = ROOT / "data/pricing/aws-public-price-snapshot.json"
EXCLUDED_PREFIX = "excluded (unknown in the system under test): "


def corrected(prediction: dict) -> dict:
    item = copy.deepcopy(prediction)
    workload = json.loads(item.get("context", {}).get("workload") or "{}")
    for record in item.get("financial") or []:
        old = record.get("reference")
        if not old or not record.get("configuration"):
            continue
        exclude = tuple(entry[len(EXCLUDED_PREFIX):] for entry in old.get("unknown", []) if entry.startswith(EXCLUDED_PREFIX))
        record["reference"] = reference_cost(record["configuration"], workload, PRICING, exclude).as_dict()
    detail = item.get("detail") or {}
    if item.get("mode") == "full_multi_agent" and "finding_texts" in detail:
        oversights = set(categories_in(detail["finding_texts"]))
        vendor = detail.get("vendor_design") or {}
        oversights |= {VENDOR_OVERSIGHT[f["category"]] for f in vendor.get("findings", []) if f.get("status") == "fail"}
        item["oversights"] = sorted(oversights)
    return item


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions-dir", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    _meta, labels = load_labels(args.labels)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = {"analysis": "R6.1 SEPARATE ANALYSIS - post-hoc corrected scoring of preserved R6 predictions "
                          "(OI-13 reference initial copy, OI-16 availability_dr mapping); not a new measurement; "
                          "R6 results stand as recorded",
              "created_utc": datetime.now(timezone.utc).isoformat(), "labels": args.labels,
              "inputs_sha256": {}, "modes": {}}
    for path in sorted(Path(args.predictions_dir).glob("predictions-*.json")):
        report["inputs_sha256"][str(path)] = _sha(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        predictions = data["predictions"]
        original = score_predictions(predictions, labels).get("holdout", {})
        fixed = score_predictions([corrected(p) for p in predictions], labels).get("holdout", {})
        report["modes"][data["mode"]] = {
            "original_r6": {"financial": original.get("financial"), "oversights": original.get("oversights"),
                            "status_accuracy": original.get("status_accuracy")},
            "corrected_scoring": {"financial": fixed.get("financial"), "oversights": fixed.get("oversights"),
                                  "status_accuracy": fixed.get("status_accuracy")},
        }
    (out / "rescoring-report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    for mode, values in report["modes"].items():
        print(mode)
        for key in ("original_r6", "corrected_scoring"):
            fin = values[key]["financial"] or {}
            ov = values[key]["oversights"] or {}
            print(f"  {key:18} term exact {fin.get('term_totals_exact_matches')}/{fin.get('term_totals_compared')}"
                  f"  oversight recall {ov.get('recall')} precision {ov.get('precision')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
