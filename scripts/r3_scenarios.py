"""Run the R3 verification scenarios and write their execution evidence.

Each scenario runs the real five-agent graph (MCP evidence server over stdio unless --transport memory,
hybrid retrieval, Tree-of-Thought search on the verified price snapshot, parallel financial analysis,
independent review, human gate). Outputs per scenario: <name>.txt (event log) and <name>.memo.md;
summary.json across scenarios. Fault scenarios are TEST-ONLY injections and are labelled as such.

    python scripts/r3_scenarios.py --output-dir docs/remediation/r3-runs
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import time

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from diligence.agents.state import AssessmentRequest, VendorClaim  # noqa: E402
from diligence.domain.schemas import HumanApproval, MeasuredValue, Units  # noqa: E402
from diligence.infrastructure.fixtures import load_workload_file, workload_by_id  # noqa: E402
from diligence.orchestration.multi_agent import (  # noqa: E402
    AssessmentConfig,
    record_human_decision,
    resume_assessment,
    revise_and_rerun,
    run_assessment,
)

AS_OF = date(2026, 12, 14)
VALID = "data/workloads/synthetic-storage-migration.json"
UNSEEN = "data/workloads/synthetic-unseen-log-archive.json"


def _write(out: Path, name: str, run, notes: list[str], seconds: float) -> dict:
    lines = [f"scenario={name} case={run.case_id} version={run.request.case_version} status={run.status} "
             f"revisions={run.revision_count} tool_calls={len(run.tool_calls)} "
             f"denied={sum(not c.allowed for c in run.tool_calls)} wall_seconds={seconds:.1f}", *notes, ""]
    lines += [f"{e.seq:2} {e.agent:24} {e.stage:12} {e.action}: {e.detail}" for e in run.events]
    lines += [f"ESCALATION: {reason}" for reason in run.escalation_reasons]
    for review in run.reviews:
        lines.append(f"REVIEW round {review.review_round}: {review.decision}")
        lines += [f"  - {f.check} -> {f.target}: {f.detail}" for f in review.findings]
    (out / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if run.memo is not None:
        (out / f"{name}.memo.md").write_text(run.memo.markdown + "\n", encoding="utf-8")
    return {
        "scenario": name, "status": run.status, "case_version": run.request.case_version,
        "revisions": run.revision_count, "reviews": [r.decision for r in run.reviews],
        "escalation_reasons": list(run.escalation_reasons),
        "accepted_evidence": list(run.evidence.accepted_evidence_ids) if run.evidence else [],
        "conflicts": [f"{c.claim_source}: {c.parameter}={c.claimed_value} vs {c.authoritative_value}"
                      for c in (run.evidence.conflicts if run.evidence else ())],
        "selected": [f"{c.candidate_id}:{c.status}" for c in (run.architecture.selected if run.architecture else ())],
        "run_rates": {r.candidate_id: str(r.monthly_run_rate_known_usd) for r in run.financial},
        "tool_calls": len(run.tool_calls), "mcp_transport": run.evidence.transport if run.evidence else None,
        "wall_seconds": round(seconds, 1), "notes": notes,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="docs/remediation/r3-runs")
    parser.add_argument("--transport", choices=("stdio", "memory"), default="stdio")
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    db = out / "r3-runs.sqlite3"
    if db.exists():
        db.unlink()
    config = AssessmentConfig(db_path=db, transport=args.transport)
    valid = load_workload_file(VALID)
    summary = []

    def scenario(name: str, action, notes: list[str] | None = None):
        started = time.monotonic()
        run = action()
        summary.append(_write(out, name, run, notes or [], time.monotonic() - started))
        print(f"{name}: {run.status}")
        return run

    def decide(run, action: str, reason: str):
        approval = HumanApproval(case_id=run.case_id, case_version=run.request.case_version,
                                 authorized_reviewer="lead.architect", timestamp=datetime.now(timezone.utc),
                                 action=action, reason=reason)
        return record_human_decision(run.case_id, approval, actor="lead.architect", db_path=db)

    def request(case_id: str, requirements, **fields):
        return AssessmentRequest(case_id=case_id, requirements=requirements, as_of=AS_OF, **fields)

    valid_run = scenario("01-storage-valid", lambda: run_assessment(request("storage-valid", valid), config))
    if valid_run.status == "awaiting_human":
        scenario("01b-storage-valid-human-approved",
                 lambda: decide(valid_run, "approved", "draft reviewed; commitment needs finance sign-off"),
                 ["human decision recorded by the scenario script for the lead-architect role"])
    claim = VendorClaim(claim_id="p1", source="vendor proposal (SYNTHETIC)",
                        text="Our gp3 offer includes 16,000 IOPS and 1,000 MiB/s in the baseline storage price.")
    scenario("02-vendor-claim-conflict",
             lambda: run_assessment(request("storage-vendor", valid, vendor_claims=(claim,)), config))
    scenario("03-gpu-alternatives", lambda: run_assessment(request("gpu", workload_by_id("gpu")), config))
    scenario("04-storage-declared-missing-input",
             lambda: run_assessment(request("storage-fixture", workload_by_id("storage")), config))
    scenario("05-regional-dr-escalation",
             lambda: run_assessment(request("regional-dr", workload_by_id("regional-dr")), config))
    scenario("06-unseen-no-viable-candidate",
             lambda: run_assessment(request("unseen", load_workload_file(UNSEEN)), config))
    changed = valid.model_copy(update={"iops": MeasuredValue(value=Decimal("8000"), unit=Units.IOPS),
                                       "throughput_mib_s": MeasuredValue(value=Decimal("400"), unit=Units.MIB_PER_SECOND)})
    scenario("07a-workload-before-change", lambda: run_assessment(request("storage-change", valid), config))
    scenario("07b-modified-workload-reevaluated",
             lambda: revise_and_rerun("storage-change", config, requirements=changed),
             ["requirements changed to 8000 IOPS / 400 MiB/s; v1 superseded and reassessed as v2"])
    fault = AssessmentConfig(db_path=db, transport=args.transport, faults=("financial_drift_once",))
    scenario("08-reviewer-catches-calculation-error",
             lambda: run_assessment(request("fault-once", valid), fault),
             ["TEST-ONLY fault: financial_drift_once (+100 USD on one run-rate figure)"])
    persistent = AssessmentConfig(db_path=db, transport=args.transport, faults=("financial_drift_persistent",))
    scenario("09-revision-cap-escalation",
             lambda: run_assessment(request("fault-persistent", valid), persistent),
             ["TEST-ONLY fault: financial_drift_persistent (every financial record altered)"])
    crash = AssessmentConfig(db_path=db, transport=args.transport, faults=("crash_in_financial_once",))
    scenario("10a-interrupted", lambda: run_assessment(request("crash", valid), crash),
             ["TEST-ONLY fault: crash_in_financial_once"])
    scenario("10b-resumed-from-checkpoint", lambda: resume_assessment("crash", config),
             ["resumed from the SQLite checkpoint; evidence and search are not repeated"])
    (out / "summary.json").write_text(json.dumps({"as_of": AS_OF.isoformat(), "transport": args.transport,
                                                  "scenarios": summary}, indent=2) + "\n", encoding="utf-8")
    for _attempt in range(10):  # the stdio server process may hold the file briefly after it exits
        try:
            db.unlink()
            break
        except PermissionError:
            time.sleep(1)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
