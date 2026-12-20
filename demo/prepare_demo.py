"""Reset the demo store and pre-execute the scenarios shown from saved state (S2 fallback, S3, S4b).

    .\\.venv\\Scripts\\python.exe demo/prepare_demo.py            # reset, then pre-execute S2, S3, S4b
    .\\.venv\\Scripts\\python.exe demo/prepare_demo.py --reset-only

"Pre-executed" means: each scenario runs now, on this machine, through the frozen R6.1 five-agent graph (the
same path the Streamlit UI uses), and the genuine AssessmentRun is stored in .data/demo.sqlite3. Nothing is
typed in or fabricated. .data/demo-prepared.json records when each run happened, from which commit and src
tree, how long it took, and whether the scenario's checks passed, so the presentation page can show its
provenance. Only demo files inside .data/ are deleted; evaluation evidence (evals/, data/, docs/) is never touched.

Stop the Streamlit app before resetting (on Windows an open app can hold the SQLite file).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_common as dc  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset-only", action="store_true", help="delete the demo store and stop")
    parser.add_argument("--only", nargs="*", default=list(dc.PREPARED_SCENARIOS), help="scenario ids to pre-execute")
    parser.add_argument("--transport", choices=("stdio", "memory"), default="stdio")
    args = parser.parse_args()

    try:
        removed = dc.reset_demo_state()
    except PermissionError as error:
        print(f"Could not delete the demo store ({error}). Stop the Streamlit app and try again.")
        return 2
    print("Reset: removed " + (", ".join(removed) if removed else "nothing (already clean)"))
    if args.reset_only:
        return 0

    manifest = {
        "label": "PRE-EXECUTED demo scenarios: genuine LIVE-DETERMINISTIC runs of the frozen R6.1 graph on this "
                 "machine, stored for the presentation. SYNTHETIC inputs; not an evaluation holdout.",
        "prepared_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": dc._git("rev-parse", "HEAD"),
        "src_tree": dc._git("rev-parse", "HEAD:src"),
        "src_uncommitted_changes": bool(dc._git("status", "--porcelain", "--", "src")),
        "freeze_src_tree": dc.FREEZE_SRC_TREE,
        "transport": args.transport,
        "db": dc.DEMO_DB,
        "scenarios": {},
    }
    ok = True
    for scenario_id in args.only:
        scenario = dc.scenario_by_id(scenario_id)
        case_id = scenario["case_id"] + "-prepared"
        started_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        started = time.monotonic()
        run = dc.run_scenario(scenario, dc.DEMO_DB, case_suffix="-prepared", transport=args.transport)
        seconds = round(time.monotonic() - started, 1)
        checks = dc.check_scenario(scenario, run)
        passed = all(c["passed"] for c in checks)
        ok &= passed
        manifest["scenarios"][scenario_id] = {
            "scenario": scenario_id, "title": scenario["title"], "case_id": case_id,
            "case_version": run.request.case_version, "status": run.status,
            "started_utc": started_utc, "seconds": seconds, "checks_passed": passed, "checks": checks,
            "execution_mode": "LIVE-DETERMINISTIC run (no LLM call), stored and shown later as PRE-EXECUTED",
        }
        print(f"{scenario_id}: {case_id} {run.status} in {seconds} s; "
              f"{sum(c['passed'] for c in checks)}/{len(checks)} checks {'PASS' if passed else 'FAIL'}")
    dc.PREPARED_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    dc.PREPARED_MANIFEST.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print(f"Manifest: {dc.PREPARED_MANIFEST.relative_to(dc.ROOT).as_posix()}  "
          f"(src tree {str(manifest['src_tree'])[:12]}, freeze {dc.FREEZE_SRC_TREE[:12]})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
