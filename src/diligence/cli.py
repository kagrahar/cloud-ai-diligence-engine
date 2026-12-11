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

    fixtures = subcommands.add_parser("fixtures", help="List synthetic workload fixtures")

    react = subcommands.add_parser("react", help="Run the M2 bounded ReAct baseline")
    react.add_argument("--db", default=".data/diligence.sqlite3")
    react.add_argument("--workload", choices=("storage", "gpu", "regional-dr"), default="storage")
    react.add_argument("--max-steps", type=int, default=6)
    react.add_argument("--max-tool-calls", type=int, default=4)
    react.add_argument("--max-seconds", type=int, default=120)

    resume = subcommands.add_parser("resume", help="Resume a paused M2 case")
    resume.add_argument("--case-id", required=True)
    resume.add_argument("--db", default=".data/diligence.sqlite3")
    resume.add_argument("--max-steps", type=int, default=6)
    resume.add_argument("--max-tool-calls", type=int, default=4)
    resume.add_argument("--max-seconds", type=int, default=120)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "fixtures":
        for workload_id in ("storage", "gpu", "regional-dr"):
            workload = workload_by_id(workload_id)
            print(f"{workload_id}: {workload.workload_id}")
        return 0

    if args.command in ("react", "resume"):
        from diligence.application.react import ExecutionLimits, ReActEngine

        store = SQLiteStore(args.db)
        if args.command == "resume":
            state = store.load_state(args.case_id)
        else:
            state = initial_state(args.workload)
        result = ReActEngine(store).run(
            state,
            ExecutionLimits(
                max_steps=args.max_steps,
                max_tool_calls=args.max_tool_calls,
                max_seconds=args.max_seconds,
            ),
        )
        print(f"case={result.state.case_id} version={result.state.case_version}")
        print(f"status={result.status}")
        for event in result.trace:
            print(f"{event.action}: {event.rationale}")
        if result.state.candidates:
            tco = result.state.candidates[0].tco
            if tco:
                print(f"monthly_tco={tco.monthly_total}")
                print(f"yearly_tco={tco.yearly_total}")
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
