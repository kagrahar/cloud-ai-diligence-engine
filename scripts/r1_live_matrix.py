"""Run the R1 live verification matrix against a real model and record the environment.

Usage (local or Google Colab):
    python scripts/r1_live_matrix.py --model qwen3.5:9b --output-dir docs/remediation/r1-live-qwen3.5-9b

Each scenario invokes the production CLI path (`diligence.cli r1-react`) in a fresh process and
writes its full trace JSON. A `summary.json` and `run-metadata.json` (model, Ollama version, GPU,
git commit, timings) are written alongside. Workloads are SYNTHETIC.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
from urllib.request import Request, urlopen

REMOVED_BASELINE_EVIDENCE = ("aws-gp3-iops-1", "aws-gp3-throughput-1", "aws-gp3-migration-cost-1")

SCENARIOS: dict[str, list[str]] = {
    "storage": ["--workload", "storage"],
    "modified": ["--workload", "storage", "--required-iops", "8000", "--required-throughput", "400"],
    "missing-evidence": ["--workload", "storage",
                         *[arg for chunk in REMOVED_BASELINE_EVIDENCE for arg in ("--remove-evidence", chunk)]],
    "gpu": ["--workload", "gpu"],
    "regional-dr": ["--workload", "regional-dr"],
    "unseen": ["--workload-file", "data/workloads/synthetic-unseen-log-archive.json"],
}


def _http_json(url: str, payload: dict | None = None) -> dict | None:
    try:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(url, data=data, headers={"Content-Type": "application/json"},
                          method="POST" if payload is not None else "GET")
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as error:  # metadata is best-effort
        return {"error": type(error).__name__}


def _command(args: list[str]) -> str | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=30, check=False).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def collect_metadata(base_url: str, model: str) -> dict:
    show = _http_json(f"{base_url}/api/show", {"model": model}) or {}
    tags = _http_json(f"{base_url}/api/tags") or {}
    digest = next((item.get("digest") for item in tags.get("models", []) if item.get("name") == model), None)
    return {
        "model": model,
        "model_digest": digest,
        "model_details": show.get("details", show.get("error")),
        "ollama_version": (_http_json(f"{base_url}/api/version") or {}).get("version"),
        "ollama_base_url": base_url,
        "gpu": _command(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"]),
        "git_commit": _command(["git", "rev-parse", "HEAD"]),
        "git_branch": _command(["git", "rev-parse", "--abbrev-ref", "HEAD"]),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "colab": "COLAB_RELEASE_TAG" in os.environ or "COLAB_GPU" in os.environ,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "qwen3.5:9b"))
    parser.add_argument("--base-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--scenarios", nargs="*", choices=sorted(SCENARIOS), default=list(SCENARIOS))
    parser.add_argument("--timeout", type=int, default=600, help="Per-request model timeout (seconds)")
    parser.add_argument("--max-steps", type=int, default=6)
    args = parser.parse_args()

    safe_model = args.model.replace(":", "-").replace("/", "-")
    output_dir = Path(args.output_dir or f"docs/remediation/r1-live-{safe_model}")
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = collect_metadata(args.base_url.rstrip("/"), args.model)
    metadata["started_utc"] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(metadata, indent=2))

    summary = []
    for name in args.scenarios:
        trace_path = output_dir / f"r1-live-{name}.json"
        command = [sys.executable, "-m", "diligence.cli", "r1-react", "--provider", "ollama",
                   "--model", args.model, "--base-url", args.base_url, "--timeout", str(args.timeout),
                   "--max-steps", str(args.max_steps), "--case-id", f"r1-live-{safe_model}-{name}",
                   "--db", str(output_dir / "r1-live.sqlite3"), "--output", str(trace_path),
                   *SCENARIOS[name]]
        print(f"\n=== {name}", flush=True)
        started = time.monotonic()
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        wall_seconds = round(time.monotonic() - started, 1)
        if completed.returncode != 0 or not trace_path.exists():
            print(completed.stderr[-2000:])
            summary.append({"scenario": name, "status": "cli_error", "returncode": completed.returncode,
                            "wall_seconds": wall_seconds})
            continue
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        terminal = trace["terminal_event"]
        sizing = terminal["result"].get("sizing") or next(
            (event["result"] for event in reversed(trace["trace"]) if event["action"] == "calculate_sizing"), {})
        row = {
            "scenario": name,
            "status": trace["status"],
            "terminal_action": terminal["action"],
            "models_reported": trace["models_reported"],
            **{key: trace["budget_counters"].get(key) for key in ("model_calls", "tool_calls", "invalid_decisions", "model_tokens")},
            "sizing_status": sizing.get("status"),
            "additional_iops": sizing.get("additional_iops"),
            "additional_throughput_mib_s": sizing.get("additional_throughput_mib_s"),
            "open_issues": terminal["result"].get("open_issues"),
            "final_response": terminal["result"].get("final_response"),
            "escalation_reason": terminal["arguments"].get("reason"),
            "model_latency_ms_total": trace["model_latency_ms_total"],
            "wall_seconds": wall_seconds,
        }
        summary.append(row)
        print(json.dumps({key: row[key] for key in ("status", "terminal_action", "model_calls", "invalid_decisions",
                                                     "additional_iops", "additional_throughput_mib_s", "wall_seconds")}),
              flush=True)

    metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (output_dir / "run-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nWrote {len(summary)} scenario traces, summary.json and run-metadata.json to {output_dir}")
    return 0 if all(row["status"] != "cli_error" for row in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
