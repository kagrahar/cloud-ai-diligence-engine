"""R5 evaluation runner: predict first (no labels), then score, then gate.

Phase 1 runs each mode over the inputs in ``r5_cases.json`` and writes ``predictions-<mode>.json``.
This phase has no access to labels: it never opens the label file and the prediction functions take
only an ``EvalCase``. Phase 2 (``diligence.evaluation.scoring``) joins the saved predictions with
``r5_labels.json``. Phase 3 applies the release gate.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import time
from typing import Callable

from diligence.evaluation.cases import DEFAULT_CASES, load_cases
from diligence.evaluation.groundedness import evaluate_prediction
from diligence.evaluation.modes import (DEFAULT_CORPUS, DEFAULT_PRICING, MODES, SingleAgentSettings,
                                        run_multi_agent, run_prompt_only, run_single_agent)
from diligence.evaluation.release import evaluate_release
from diligence.evaluation.scoring import DEFAULT_LABELS, load_labels, score_predictions


def _git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def predict(modes: tuple[str, ...], cases_path: str | Path = DEFAULT_CASES, *, model=None, judge=None,
            corpus_path: str | Path = DEFAULT_CORPUS, pricing_path: str | Path = DEFAULT_PRICING,
            transport: str = "memory", case_ids: tuple[str, ...] = (), settings: SingleAgentSettings | None = None,
            retriever_factory: Callable | None = None, progress: Callable[[str], None] = print,
            judge_max_claims: int = 15, multi_agent_model=None) -> dict:
    """Phase 1. Returns {"metadata": ..., "predictions": {mode: [prediction, ...]}}."""
    metadata, cases = load_cases(cases_path)
    if case_ids:
        cases = tuple(case for case in cases if case.case_id in case_ids)
    corpus = {item["chunk_id"]: item for item in json.loads(Path(corpus_path).read_text(encoding="utf-8"))}
    results: dict[str, list[dict]] = {}
    for mode in modes:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode}; choose from {MODES}")
        if mode in ("prompt_only", "single_agent_react_rag") and model is None:
            raise ValueError(f"{mode} needs a model adapter")
        results[mode] = []
        for case in cases:
            began = time.monotonic()
            if mode == "prompt_only":
                prediction = run_prompt_only(case, model, pricing_path)
            elif mode == "single_agent_react_rag":
                prediction = run_single_agent(case, model, corpus_path, settings, retriever_factory)
            else:
                # multi_agent_model: the live model for the R3 graph's model-proposal step (None = offline)
                prediction = run_multi_agent(case, corpus_path, pricing_path, transport, model=multi_agent_model)
            # The same untrusted proposal text is added to every mode's context, so attributed quotes
            # ("the vendor claims ...") are checkable alike in all modes.
            prediction["context"]["vendor_proposal"] = case.vendor_proposal
            prediction["groundedness"] = evaluate_prediction(prediction, corpus, judge, judge_max_claims)
            results[mode].append(prediction)
            progress(f"{mode} {case.case_id} {case.scenario}: {prediction['status']} ({prediction['handoff']}) "
                     f"in {time.monotonic() - began:.1f}s")
    return {"metadata": metadata, "predictions": results}


def score(predicted: dict, labels_path: str | Path = DEFAULT_LABELS, *, live_modes: tuple[str, ...] = (),
          manual_citation_audit: dict | None = None, manual_review_baseline: dict | None = None,
          run_info: dict | None = None) -> dict:
    """Phases 2 and 3."""
    label_meta, labels = load_labels(labels_path)
    report = {
        "dataset": {"inputs": predicted["metadata"].get("dataset_version"), "labels": label_meta.get("dataset_version")},
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "run": run_info or {},
        "modes": {},
    }
    for mode, predictions in predicted["predictions"].items():
        report["modes"][mode] = {
            "live_model": mode in live_modes,
            "metrics": score_predictions(predictions, labels),
        }
    decision = evaluate_release(report, manual_citation_audit, manual_review_baseline)
    report["release_gate"] = {"status": decision.status, "failures": list(decision.failures),
                              "passes": list(decision.passes), **decision.measured}
    return report


def _git_dirty() -> bool | None:
    try:
        return bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                                   text=True, timeout=10).stdout.strip())
    except Exception:
        return None


def run_info(model_name: str | None, judge_name: str | None, transport: str) -> dict:
    return {"git_commit": _git_commit(), "git_uncommitted_changes": _git_dirty(),
            "python": platform.python_version(), "platform": platform.platform(),
            "model": model_name, "judge": judge_name, "mcp_transport": transport,
            "started_utc": datetime.now(timezone.utc).isoformat()}


def write_outputs(output_dir: str | Path, predicted: dict, report: dict) -> list[Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    written = []
    for mode, predictions in predicted["predictions"].items():
        path = output / f"predictions-{mode}.json"
        path.write_text(json.dumps({"metadata": predicted["metadata"], "mode": mode, "predictions": predictions},
                                   indent=2, default=str), encoding="utf-8")
        written.append(path)
    path = output / "report.json"
    path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    written.append(path)
    return written


def load_predictions(output_dir: str | Path) -> dict:
    """Reload saved phase-1 predictions (e.g. modes A and B from a Colab run, C from a local run)."""
    predictions: dict[str, list[dict]] = {}
    metadata: dict = {}
    for path in sorted(Path(output_dir).glob("predictions-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        predictions[data["mode"]] = data["predictions"]
        metadata = data["metadata"]
    return {"metadata": metadata, "predictions": predictions}
