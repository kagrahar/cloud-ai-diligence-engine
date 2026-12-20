"""Start the CloudDiligence AI demonstration: offline settings, preflight, prepared scenarios, Streamlit.

    .\\.venv\\Scripts\\python.exe demo/start_demo.py              # prepare if needed, then serve on :8501
    .\\.venv\\Scripts\\python.exe demo/start_demo.py --reset      # fresh demo store before recording
    .\\.venv\\Scripts\\python.exe demo/start_demo.py --check-only # preflight and preparation, no server

Offline after the one-time setup: Hugging Face access is disabled (the embedding model must be cached),
Streamlit usage statistics are off, and the MCP evidence server runs locally over stdio.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OFFLINE_ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONIOENCODING": "utf-8",
               "DILIGENCE_UI_DB": ".data/demo.sqlite3"}
STREAMLIT_FLAGS = [
    "--server.headless", "true", "--server.address", "localhost", "--browser.gatherUsageStats", "false",
    "--server.fileWatcherType", "none",
    "--client.toolbarMode", "minimal", "--client.showErrorDetails", "full",
    "--theme.base", "light", "--theme.primaryColor", "#1f4e9c", "--theme.baseFontSize", "17",
    "--theme.codeFontSize", "0.95rem",
]


def step(title: str, command: list[str], env: dict) -> int:
    print(f"\n== {title}", flush=True)
    return subprocess.call(command, cwd=ROOT, env=env)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="delete the demo store and re-prepare S2, S3, S4b")
    parser.add_argument("--check-only", action="store_true", help="run preflight and preparation, then stop")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()

    env = {**os.environ, **OFFLINE_ENV}
    python = sys.executable
    if not args.check_only:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", args.port)) == 0:
                print(f"Port {args.port} is already in use (another Streamlit app?). Stop it, or start with "
                      f"--port {args.port + 1}.")
                return 3
    if step("Preflight", [python, "demo/preflight.py"], env) != 0:
        print("Preflight failed: fix the FAIL rows above (see docs/academic/demo-readiness/DEMO-SETUP-GUIDE.md).")
        return 1
    manifest = ROOT / ".data" / "demo-prepared.json"
    if args.reset or not manifest.exists():
        if step("Prepare pre-executed scenarios (S2 fallback, S3, S4b)", [python, "demo/prepare_demo.py"], env) != 0:
            print("Preparation failed or a scenario check failed: do not record until it passes.")
            return 1
    else:
        print(f"\n== Pre-executed scenarios already prepared ({manifest.relative_to(ROOT).as_posix()}); "
              "use --reset for a fresh store")
    if args.check_only:
        return 0
    print(f"\n== Starting the demo app on http://localhost:{args.port}  (Ctrl+C to stop)", flush=True)
    return step("Streamlit", [python, "-m", "streamlit", "run", "demo/demo_app.py", "--server.port", str(args.port),
                              *STREAMLIT_FLAGS], env)


if __name__ == "__main__":
    raise SystemExit(main())
