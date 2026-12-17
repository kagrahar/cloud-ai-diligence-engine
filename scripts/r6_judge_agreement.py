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

from diligence.evaluation import judge_agreement as library  # noqa: E402
from diligence.evaluation.manual_artifacts import validate_judge_agreement  # noqa: E402

KAPPA_MINIMUM, KAPPA_PREFERRED = library.KAPPA_MINIMUM, library.KAPPA_PREFERRED


def judge_verdicts(scored_dir: str | Path) -> dict[str, dict]:
    predictions = []
    for path in sorted(Path(scored_dir).glob("predictions-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        predictions += [{**p, "mode": p.get("mode") or data["mode"]} for p in data["predictions"]]
    return library.judge_verdicts(predictions)


def agreement(worksheet: str | Path | None, scored_dir: str | Path, registered_sha256: str | None = None) -> dict:
    """R6.1 (OI-18): the same validation and statistics the release gate uses (evaluation/judge_agreement.py)."""
    return library.measure(validate_judge_agreement(worksheet, registered_sha256), judge_verdicts(scored_dir))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scored-dir", required=True)
    parser.add_argument("--worksheet", default=None)
    parser.add_argument("--registered-sha256", default=None,
                        help="registration digest recorded before the judge ran (run metadata)")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    result = agreement(args.worksheet, args.scored_dir, args.registered_sha256)
    Path(args.output).write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "disagreements"}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
