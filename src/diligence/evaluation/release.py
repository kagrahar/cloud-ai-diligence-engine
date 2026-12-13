from dataclasses import dataclass


@dataclass(frozen=True)
class ReleaseGate:
    status: str
    failures: tuple[str, ...]


def evaluate_release(report: dict) -> ReleaseGate:
    failures: list[str] = []

    if report["unmeasured_targets"]["claim_groundedness_95"] != "not_measured_live_model_or_ragas":
        if report["unmeasured_targets"]["claim_groundedness_95"] < 0.95:
            failures.append("claim_groundedness_below_95")
    else:
        failures.append("claim_groundedness_not_measured")

    for mode in report["modes"]:
        if mode["tco_variance"] != "not_applicable_no_live_tco_run":
            if mode["tco_variance"] != "0.00":
                failures.append(f"{mode['mode']}_tco_variance")
        else:
            failures.append(f"{mode['mode']}_tco_not_measured")

        if mode["escalation_recall"] < 1.0:
            failures.append(f"{mode['mode']}_escalation_recall_below_100")

        if mode["unauthorized_actions"] != 0:
            failures.append(f"{mode['mode']}_unauthorized_actions")

    if report["unmeasured_targets"]["independent_manual_review_baseline"] != "not_available":
        pass

    return ReleaseGate(
        status="blocked_unmeasured_required_gates" if failures else "ready",
        failures=tuple(failures),
    )
