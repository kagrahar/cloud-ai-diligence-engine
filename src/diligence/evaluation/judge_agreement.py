"""Judge-human agreement from the completed judge-agreement worksheet (R6.1, OI-18).

The release gate's agreement figure comes only from ``judge-agreement.xlsx``: a pre-registered sample of material
claims that people label with exactly the judge's question and context. The citation audit asks a different
question (does a cited passage support the claim it is cited for) and stays a separate release requirement; its
verdicts are never used here.

Without a valid completed worksheet the result is UNVERIFIED: no agreement figure is produced or estimated.
"""

from __future__ import annotations

from typing import Iterable

from diligence.evaluation.groundedness import cohen_kappa
from diligence.evaluation.manual_artifacts import ArtifactSummary

KAPPA_MINIMUM, KAPPA_PREFERRED = 0.60, 0.80


def judge_verdicts(predictions: Iterable[dict]) -> dict[str, dict]:
    """claim_id -> judge verdict (with mode and case), from judged predictions."""
    verdicts: dict[str, dict] = {}
    for prediction in predictions:
        for verdict in ((prediction.get("groundedness") or {}).get("judge") or {}).get("verdicts", []):
            verdicts[verdict["claim_id"]] = {**verdict, "mode": prediction.get("mode"),
                                             "case_id": prediction.get("case_id")}
    return verdicts


def _category(judge: dict, human: bool) -> str:
    reason = str(judge.get("reason") or "").lower()
    if "not present" in reason or "not in the provided context" in reason or "not provided" in reason:
        return "judge_says_missing_from_context"
    return "judge_too_lenient" if judge["supported"] and not human else "judge_too_strict"


def measure(summary: ArtifactSummary, judged: dict[str, dict]) -> dict:
    """Agreement statistics for a validated worksheet summary and judge verdicts keyed by claim_id."""
    result = {"worksheet": summary.as_dict(), "kappa_minimum": KAPPA_MINIMUM, "kappa_preferred": KAPPA_PREFERRED,
              "source": "judge-agreement worksheet (citation-audit verdicts are not used)"}
    if summary.status != "complete":
        return {**result, "status": "UNVERIFIED", "reason": f"human verdicts not available ({summary.status})",
                "cohen_kappa": None}
    pairs, disagreements, no_judge = [], [], []
    for claim_id, human in summary.verdicts.items():
        judge = judged.get(claim_id)
        if judge is None or judge.get("supported") is None:
            no_judge.append(claim_id)
            continue
        pairs.append((bool(judge["supported"]), human))
        if bool(judge["supported"]) != human:
            disagreements.append({"claim_id": claim_id, "mode": judge.get("mode"), "case_id": judge.get("case_id"),
                                  "claim": judge.get("claim"), "category": _category(judge, human),
                                  "judge": "supported" if judge["supported"] else "not_supported",
                                  "human": "supported" if human else "not_supported",
                                  "judge_reason": judge.get("reason")})
    if not pairs:
        return {**result, "status": "UNVERIFIED", "reason": "no overlap between human and judge verdicts",
                "cohen_kappa": None, "human_rows_without_a_judge_verdict": no_judge}
    kappa = cohen_kappa(pairs)
    confusion = {f"judge_{'s' if a else 'ns'}__human_{'s' if b else 'ns'}": sum(1 for x, y in pairs if (x, y) == (a, b))
                 for a in (True, False) for b in (True, False)}
    categories: dict[str, int] = {}
    for item in disagreements:
        categories[item["category"]] = categories.get(item["category"], 0) + 1
    status = ("meets preferred" if kappa is not None and kappa >= KAPPA_PREFERRED else
              "meets minimum" if kappa is not None and kappa >= KAPPA_MINIMUM else "below minimum")
    return {**result, "status": status, "sample_size": len(pairs),
            "cannot_judge_excluded": summary.metrics.get("verdict_counts", {}).get("cannot_judge", 0),
            "human_rows_without_a_judge_verdict": no_judge,
            "raw_agreement": round(sum(1 for a, b in pairs if a == b) / len(pairs), 4), "cohen_kappa": kappa,
            "class_distribution": {"human_supported": sum(1 for _, b in pairs if b),
                                   "human_not_supported": sum(1 for _, b in pairs if not b),
                                   "judge_supported": sum(1 for a, _ in pairs if a),
                                   "judge_not_supported": sum(1 for a, _ in pairs if not a)},
            "confusion": confusion, "disagreement_categories": categories, "disagreements": disagreements}
