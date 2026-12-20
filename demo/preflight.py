"""Demo preflight: is this machine ready to demonstrate, and in which execution modes?

    .\\.venv\\Scripts\\python.exe demo/preflight.py                 # quick checks (a few seconds)
    .\\.venv\\Scripts\\python.exe demo/preflight.py --deep          # + one real five-agent run (S1), ~20-60 s
    .\\.venv\\Scripts\\python.exe demo/preflight.py --test-generation  # + one tiny real LLM generation

Exit code 0 when live deterministic runs are possible; 1 otherwise. The LLM is optional: without it
the live deterministic and recorded modes still work.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_common as dc  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ollama-url", default=dc.DEFAULT_OLLAMA_URL)
    parser.add_argument("--model", default=dc.DEFAULT_MODEL)
    parser.add_argument("--deep", action="store_true", help="also run scenario S1 through the real graph")
    parser.add_argument("--test-generation", action="store_true", help="also time one tiny LLM generation")
    parser.add_argument("--json", default=None, help="write the results to this JSON file")
    args = parser.parse_args(argv)

    checks = dc.preflight(args.ollama_url, args.model, deep=args.deep)
    width = max(len(c.name) for c in checks)
    for c in checks:
        print(f"[{c.status:4}] {c.name:<{width}}  {c.detail}")
    modes = dc.available_modes(checks)
    print("\nExecution modes available on this machine:")
    for mode, ok in modes.items():
        print(f"  {'yes' if ok else 'no ':3}  {mode}")
    generation = None
    if args.test_generation:
        print(f"\nTest generation with {args.model} at {args.ollama_url} (can take minutes on a CPU) ...")
        generation = dc.ollama_test_generation(args.ollama_url, args.model)
        print(json.dumps(generation, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps({"checks": [c.__dict__ for c in checks], "modes": modes,
                                               "test_generation": generation}, indent=1), encoding="utf-8")
    return 0 if modes["LIVE-DETERMINISTIC"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
