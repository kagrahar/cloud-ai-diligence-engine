from __future__ import annotations

import argparse

from diligence.infrastructure.fixtures import initial_state, workload_by_id
from diligence.infrastructure.model_adapters import ScriptedModelAdapter
from diligence.infrastructure.sqlite_store import SQLiteStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="diligence")
    subcommands = parser.add_subparsers(dest="command", required=True)

    smoke = subcommands.add_parser("smoke", help="Run the M1 offline smoke test")
    smoke.add_argument("--db", default=".data/diligence.sqlite3")
    smoke.add_argument("--workload", choices=("storage", "gpu", "regional-dr"), default="storage")

    fixtures = subcommands.add_parser("fixtures", help="List M1 synthetic workload fixtures")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "fixtures":
        for workload_id in ("storage", "gpu", "regional-dr"):
            workload = workload_by_id(workload_id)
            print(f"{workload_id}: {workload.workload_id}")
        return 0

    state = initial_state(args.workload)
    store = SQLiteStore(args.db)
    store.save_state(state)
    loaded = store.load_state(state.case_id)
    response = ScriptedModelAdapter().complete("parse the workload requirements")
    print(f"case={loaded.case_id} version={loaded.case_version}")
    print(f"workload={loaded.requirements.workload_id}")
    print(f"status={loaded.status}")
    print(response)
    print("M1 offline smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
