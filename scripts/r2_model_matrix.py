"""Run the R2 model-proposal step against a real model for several workloads and record the environment.

Usage (local or Google Colab):
    python scripts/r2_model_matrix.py --model qwen3.5:9b --output-dir docs/remediation/r2-model-qwen3.5-9b

Each workload invokes the production CLI path (`diligence.cli r2-proposals`) in a fresh process: the
deterministic search runs first, then the model proposes alternatives that the same tools size, price
and check. Per-workload JSON, `summary.json` and `run-metadata.json` (model digest, Ollama version, GPU,
git commit, price snapshot versions) are written. Workloads are SYNTHETIC; prices are public AWS list
prices from the committed snapshot, not quotes.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r1_live_matrix import collect_metadata  # noqa: E402  (shared environment capture)

WORKLOADS: dict[str, list[str]] = {
    "storage": ["--workload", "storage"],
    "gpu": ["--workload", "gpu"],
    "regional-dr": ["--workload", "regional-dr"],
    "unseen": ["--workload-file", "data/workloads/synthetic-unseen-log-archive.json"],
}


def _snapshot_versions(path: Path) -> dict:
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"error": "price snapshot unreadable"}
    return {
        "basis": snapshot.get("basis"),
        "regions": {region: {"ec2_version": data["ec2"].get("offer_metadata", {}).get("Version"),
                             "ec2_sha256": data["ec2"].get("sha256"),
                             "retrieval_date": data.get("retrieval_date")}
                    for region, data in snapshot.get("regions", {}).items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "qwen3.5:9b"))
    parser.add_argument("--base-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--workloads", nargs="*", choices=sorted(WORKLOADS), default=list(WORKLOADS))
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--daily-change-percent", help="optional labeled assumption passed to every run")
    parser.add_argument("--pricing", default="data/pricing/aws-public-price-snapshot.json")
    args = parser.parse_args()

    safe_model = args.model.replace(":", "-").replace("/", "-")
    output_dir = Path(args.output_dir or f"docs/remediation/r2-model-{safe_model}")
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = collect_metadata(args.base_url.rstrip("/"), args.model)
    metadata["started_utc"] = datetime.now(timezone.utc).isoformat()
    metadata["price_snapshot"] = _snapshot_versions(Path(args.pricing))
    metadata["daily_change_percent"] = args.daily_change_percent
    print(json.dumps(metadata, indent=2))

    summary = []
    for name in args.workloads:
        report_path = output_dir / f"r2-model-{name}.json"
        command = [sys.executable, "-m", "diligence.cli", "r2-proposals", "--provider", "ollama",
                   "--model", args.model, "--base-url", args.base_url, "--timeout", str(args.timeout),
                   "--max-rounds", str(args.max_rounds), "--pricing", args.pricing, "--output", str(report_path),
                   *WORKLOADS[name]]
        if args.daily_change_percent:
            command += ["--daily-change-percent", args.daily_change_percent]
        print(f"\n=== {name}", flush=True)
        started = time.monotonic()
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        wall_seconds = round(time.monotonic() - started, 1)
        if not report_path.exists():
            print(completed.stdout[-2000:], completed.stderr[-2000:])
            summary.append({"workload": name, "status": "cli_error", "returncode": completed.returncode,
                            "wall_seconds": wall_seconds})
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        proposals = report["proposals"]
        row = {
            "workload": name,
            "search_status": report["search"]["status"],
            "search_best": {profile: (None if best is None else f"{best['candidate_id']} ({best['status']})")
                            for profile, best in report["search"]["best_by_profile"].items()},
            **proposals["summary"],
            "comparison": proposals["comparison"],
            "rejections": [p.get("rejection") for r in proposals["rounds"] for p in r["proposals"] if not p.get("accepted")],
            "wall_seconds": wall_seconds,
        }
        summary.append(row)
        print(json.dumps({key: row[key] for key in ("status", "rounds", "proposals", "accepted", "rejected",
                                                     "evaluated_non_infeasible", "improved_profiles", "wall_seconds")}),
              flush=True)

    metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (output_dir / "run-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nWrote {len(summary)} workload reports, summary.json and run-metadata.json to {output_dir}")
    return 0 if all(row.get("status") not in ("cli_error", "model_blocked") for row in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
