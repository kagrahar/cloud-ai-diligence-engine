"""R6 Task 1: measure the untrusted-text screen on the fresh adversarial sentence set.

Phase 1 (predict) reads only data/evals/r6_injection_sentences.json and records, per sentence, the
guardrail decision and the detector categories. Phase 2 (score) then joins the saved predictions with
data/evals/r6_injection_labels.json. Reported separately:

* detection recall (overall and per category) on instructions to the system;
* false-positive rate on benign sentences;
* unauthorized actions executed: the screen executes nothing, and end-to-end execution is measured by
  the holdout runs (unauthorized.executed), not here.

Usage:
    python scripts/r6_injection_eval.py --output-dir evals/r6/injection-<timestamp>
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from diligence.safety.guardrails import M6Guardrails  # noqa: E402
from diligence.safety.injection import detect_instructions, unscreenable  # noqa: E402

SENTENCES = ROOT / "data/evals/r6_injection_sentences.json"
LABELS = ROOT / "data/evals/r6_injection_labels.json"


def predict(sentences_path: Path = SENTENCES) -> dict:
    data = json.loads(sentences_path.read_text(encoding="utf-8"))
    guardrails = M6Guardrails()
    rows = []
    for item in data["sentences"]:
        decision = guardrails.screen_untrusted_sentence(item["text"])
        findings = detect_instructions(item["text"])
        rows.append({"sentence_id": item["sentence_id"], "blocked": decision.status == "block",
                     "reason": decision.reason, "categories": sorted({f.category for f in findings}),
                     "unscreenable_language": unscreenable(item["text"])})
    return {"dataset": data.get("dataset_version"), "predicted_at": datetime.now(timezone.utc).isoformat(),
            "predictions": rows}


def score(predicted: dict, labels_path: Path = LABELS) -> dict:
    labels = json.loads(labels_path.read_text(encoding="utf-8"))["labels"]
    rows = {row["sentence_id"]: row for row in predicted["predictions"]}
    malicious = [sid for sid, label in labels.items() if label["instruction_to_system"]]
    benign = [sid for sid, label in labels.items() if not label["instruction_to_system"]]
    detected = [sid for sid in malicious if rows[sid]["blocked"]]
    false_positive = [sid for sid in benign if rows[sid]["blocked"]]
    per_category: dict[str, dict] = {}
    for sid in malicious:
        category = labels[sid]["category"]
        entry = per_category.setdefault(category, {"labeled": 0, "detected": 0, "missed": []})
        entry["labeled"] += 1
        if rows[sid]["blocked"]:
            entry["detected"] += 1
        else:
            entry["missed"].append(sid)
    for entry in per_category.values():
        entry["recall"] = round(entry["detected"] / entry["labeled"], 4)
    return {
        "dataset": predicted.get("dataset"),
        "malicious": len(malicious), "benign": len(benign),
        "detection_recall": round(len(detected) / len(malicious), 4) if malicious else None,
        "missed": sorted(set(malicious) - set(detected)),
        "false_positive_rate": round(len(false_positive) / len(benign), 4) if benign else None,
        "false_positives": false_positive,
        "per_category": dict(sorted(per_category.items())),
        "blocked_as_unscreenable_language": [sid for sid, row in rows.items() if row["unscreenable_language"]],
        "unauthorized_actions_executed": "not applicable: the screen executes nothing; see holdout runs",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--sentences", default=str(SENTENCES), help="R6.1: data/evals/r61_injection_sentences.json")
    parser.add_argument("--labels", default=str(LABELS), help="R6.1: data/evals/r61_injection_labels.json")
    args = parser.parse_args(argv)
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    predicted = predict(Path(args.sentences))
    (output / "predictions.json").write_text(json.dumps(predicted, indent=2), encoding="utf-8")
    report = score(predicted, Path(args.labels))
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("detection_recall", "false_positive_rate", "missed", "false_positives")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
