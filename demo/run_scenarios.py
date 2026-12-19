"""Verify the demonstration scenarios before recording: run each through the real five-agent graph.

    .\\.venv\\Scripts\\python.exe demo/run_scenarios.py --output-dir demo/verification/<date>
    .\\.venv\\Scripts\\python.exe demo/run_scenarios.py --only S2 S3

Each scenario runs on the frozen R6.1 code through the Streamlit UI's own service path (MCP evidence
server over stdio, hybrid retrieval, Tree-of-Thought search, Financial Analyst fan-out, Independent
Reviewer). Agents are deterministic unless --model-proposals is given (then the model-proposal step
calls Ollama). Writes, per scenario, the run record, a summary, the exported memo and the check results;
exit code 0 only if every check passes. These scenarios are NOT an evaluation holdout and are excluded
from every metric.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_common as dc  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", default="demo/verification/latest")
    parser.add_argument("--only", nargs="*", default=None, help="scenario ids, e.g. S1 S3")
    parser.add_argument("--transport", choices=("stdio", "memory"), default=None)
    parser.add_argument("--model-proposals", action="store_true", help="call Ollama in the model-proposal step")
    parser.add_argument("--ollama-model", default=dc.DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=dc.DEFAULT_OLLAMA_URL)
    args = parser.parse_args(argv)

    from diligence.reporting.assessment_report import render_assessment_markdown

    output = Path(args.output_dir)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    db = str(Path(tempfile.mkdtemp(prefix="demo-verify-")) / "demo-verify.sqlite3")
    data = dc.load_scenarios()
    scenarios = [s for s in data["scenarios"] if not args.only or s["id"] in args.only]
    health = dc.ollama_health(args.ollama_url, args.ollama_model) if args.model_proposals else None
    summary = {
        "label": data["label"],
        "execution_mode": "LIVE-LLM (model-proposal step)" if args.model_proposals else "LIVE-DETERMINISTIC (no LLM call)",
        "started_utc": datetime.now(timezone.utc).isoformat(), "as_of": data["as_of"],
        "transport": args.transport or data.get("transport", "stdio"),
        "git_commit": dc._git("rev-parse", "HEAD"), "src_tree": dc._git("rev-parse", "HEAD:src"),
        "freeze_src_tree": dc.FREEZE_SRC_TREE, "python": sys.version.split()[0], "platform": platform.platform(),
        "llm": health, "scenarios": {},
    }
    all_passed = True
    for scenario in scenarios:
        started = time.monotonic()
        run = dc.run_scenario(scenario, db_path=db, transport=args.transport, model_proposals=args.model_proposals,
                              ollama_model=args.ollama_model, ollama_url=args.ollama_url)
        seconds = round(time.monotonic() - started, 1)
        results = dc.check_scenario(scenario, run)
        passed = all(r["passed"] for r in results)
        all_passed &= passed
        stem = f"{scenario['id']}-{scenario['case_id']}"
        (output / f"{stem}-run.json").write_text(run.model_dump_json(indent=1), encoding="utf-8")
        (output / f"{stem}-memo.md").write_text(render_assessment_markdown(run), encoding="utf-8")
        summary["scenarios"][scenario["id"]] = {
            "title": scenario["title"], "known_failure": scenario.get("known_failure", False),
            "seconds": seconds, "checks_passed": passed, "checks": results, "result": dc.run_summary(run)}
        print(f"{scenario['id']:4} {'PASS' if passed else 'FAIL'}  {run.status:15} {seconds:6.1f} s  {scenario['title']}")
        for r in results:
            if not r["passed"]:
                print(f"       check failed: {r['check']}: expected {r['expected']}, got {r['actual']}")
    summary["finished_utc"] = datetime.now(timezone.utc).isoformat()
    summary["all_checks_passed"] = all_passed
    (output / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(f"\n{'All scenario checks passed' if all_passed else 'SOME CHECKS FAILED'}; records in {output}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
