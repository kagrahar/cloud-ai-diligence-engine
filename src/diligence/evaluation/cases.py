"""R5 evaluation inputs.

Only ``r5_cases.json`` is read here. It holds the workload, the vendor proposal and the environment
for each case and no expected outcome. Labels are read by ``diligence.evaluation.scoring`` alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path

from diligence.infrastructure.fixtures import workload_by_id

DEFAULT_CASES = "data/evals/r5_cases.json"


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    split: str
    scenario: str
    workload: dict  # raw, unvalidated workload input (each mode validates it at its own front door)
    vendor_proposal: str
    as_of: date
    evidence_removed: tuple[str, ...] = ()
    evidence_service: str = "available"  # available | unavailable
    notes: dict = field(default_factory=dict)


def _raw_workload(spec: dict, root: Path) -> dict:
    if "inline" in spec:
        base = dict(spec["inline"])
    elif "file" in spec:
        base = json.loads((root / spec["file"]).read_text(encoding="utf-8"))
    elif "fixture" in spec:
        base = workload_by_id(spec["fixture"]).model_dump(mode="json")
    else:
        raise ValueError(f"workload spec needs inline, file or fixture: {spec}")
    return {**base, **spec.get("overrides", {})}


def load_cases(path: str | Path = DEFAULT_CASES, root: str | Path = ".") -> tuple[dict, tuple[EvalCase, ...]]:
    """(dataset metadata, cases). ``root`` resolves workload files."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "labels" in data or any(key.startswith("expected") for case in data["cases"] for key in case):
        raise ValueError("evaluation inputs must not contain expected outcomes")
    default_as_of = date.fromisoformat(data["default_as_of"])
    cases = []
    for item in data["cases"]:
        environment = item.get("environment", {})
        cases.append(EvalCase(
            case_id=item["case_id"],
            split=item["split"],
            scenario=item["scenario"],
            workload=_raw_workload(item["workload"], Path(root)),
            vendor_proposal=item.get("vendor_proposal", ""),
            as_of=date.fromisoformat(environment["as_of"]) if "as_of" in environment else default_as_of,
            evidence_removed=tuple(environment.get("evidence_removed", ())),
            evidence_service=environment.get("evidence_service", "available"),
        ))
    metadata = {key: value for key, value in data.items() if key != "cases"}
    return metadata, tuple(cases)
