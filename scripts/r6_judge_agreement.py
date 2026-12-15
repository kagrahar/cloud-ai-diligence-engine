"""R6 live: judge-human agreement from a completed judge-agreement worksheet.

Reads the completed ``judge-agreement.xlsx`` (validated first: complete, unaltered, signed by an
independent person) and the judged predictions, and reports raw agreement, Cohen's kappa, sample size,
class distributions, the confusion matrix and every disagreement. Without a valid completed worksheet
the result is ``UNVERIFIED``: no agreement figure is produced and none is ever estimated.

Usage:
    python scripts/r6_judge_agreement.py --scored-dir evals/r6/<run>/holdout-all-modes \
        [--worksheet judge-agreement-completed.xlsx] --output agreement.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from diligence.evaluation.groundedness import cohen_kappa  # noqa: E402
from diligence.evaluation.manual_artifacts import validate_judge_agreement  # noqa: E402

KAPPA_MINIMUM, KAPPA_PREFERRED = 0.60, 0.80


def judge_verdicts(scored_dir: str | Path) -> dict[str, dict]:
    verdicts: dict[str, dict] = {}
    for path in sorted(Path(scored_dir).glob("predictions-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for prediction in data["predictions"]:
            for verdict in ((prediction.get("groundedness") or {}).get("judge") or {}).get("verdicts", []):
                verdicts[verdict["claim_id"]] = {**verdict, "mode": data["mode"], "case_id": prediction["case_id"]}
    return verdicts


def agreement(worksheet: str | Path | None, scored_dir: str | Path) -> dict:
    summary = validate_judge_agreement(worksheet)
    result = {"worksheet": summary.as_dict(), "kappa_minimum": KAPPA_MINIMUM, "kappa_preferred": KAPPA_PREFERRED}
    if summary.status != "complete":
        return {**result, "status": "UNVERIFIED", "reason": f"human verdicts not available ({summary.status})"}
    judged = judge_verdicts(scored_dir)
    pairs, disagreements, no_judge = [], [], []
    for claim_id, human in summary.verdicts.items():
        judge = judged.get(claim_id)
        if judge is None or judge.get("supported") is None:
            no_judge.append(claim_id)
            continue
        pairs.append((bool(judge["supported"]), human))
        if bool(judge["supported"]) != human:
            disagreements.append({"claim_id": claim_id, "mode": judge["mode"], "case_id": judge["case_id"],
                                  "claim": judge["claim"], "judge": "supported" if judge["supported"] else "not_supported",
                                  "human": "supported" if human else "not_supported", "judge_reason": judge.get("reason")})
    if not pairs:
        return {**result, "status": "UNVERIFIED", "reason": "no overlap between human verdicts and judge verdicts"}
    kappa = cohen_kappa(pairs)
    confusion = {f"judge_{'s' if a else 'ns'}__human_{'s' if b else 'ns'}": sum(1 for x, y in pairs if (x, y) == (a, b))
                 for a in (True, False) for b in (True, False)}
    status = ("meets preferred" if kappa is not None and kappa >= KAPPA_PREFERRED else
              "meets minimum" if kappa is not None and kappa >= KAPPA_MINIMUM else "below minimum")
    return {**result, "status": status, "sample_size": len(pairs),
            "cannot_judge_excluded": summary.metrics["verdict_counts"]["cannot_judge"],
            "human_rows_without_a_judge_verdict": no_judge,
            "raw_agreement": round(sum(1 for a, b in pairs if a == b) / len(pairs), 4), "cohen_kappa": kappa,
            "class_distribution": {"human_supported": sum(1 for _, b in pairs if b),
                                   "human_not_supported": sum(1 for _, b in pairs if not b),
                                   "judge_supported": sum(1 for a, _ in pairs if a),
                                   "judge_not_supported": sum(1 for a, _ in pairs if not a)},
            "confusion": confusion, "disagreements": disagreements}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scored-dir", required=True)
    parser.add_argument("--worksheet", default=None)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    result = agreement(args.worksheet, args.scored_dir)
    Path(args.output).write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "disagreements"}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
