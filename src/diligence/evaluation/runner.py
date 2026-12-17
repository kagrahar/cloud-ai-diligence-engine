"""R5 evaluation runner: predict first (no labels), then score, then gate.

Phase 1 runs each mode over the inputs in ``r5_cases.json`` and writes ``predictions-<mode>.json``.
This phase has no access to labels: it never opens the label file and the prediction functions take
only an ``EvalCase``. Phase 2 (``diligence.evaluation.scoring``) joins the saved predictions with
``r5_labels.json``. Phase 3 applies the release gate.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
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


class CallRecorder:
    """Evaluation capture only: wraps a model adapter, passes every call through unchanged, and appends
    one record per call (case, status, transport attempts, tokens, latency) to a JSONL log as it happens.
    A transport retry inside the adapter is therefore visible (attempts > 1), never silently absorbed."""

    def __init__(self, inner, log_path: str | Path | None = None):
        self.inner = inner
        self.log_path = Path(log_path) if log_path else None
        self.mode: str | None = None
        self.case_id: str | None = None
        self.records: list[dict] = []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def start(self, mode: str, case_id: str) -> None:
        self.mode, self.case_id, self.records = mode, case_id, []

    def complete(self, prompt: str, response_schema: dict | None = None):
        began = time.monotonic()
        execution = self.inner.complete(prompt, response_schema=response_schema)
        record = {"mode": self.mode, "case_id": self.case_id, "call": len(self.records) + 1,
                  "finished_utc": datetime.now(timezone.utc).isoformat(),
                  "provider": getattr(execution, "provider", None), "model": getattr(execution, "model", None),
                  "status": getattr(execution, "status", None), "attempts": getattr(execution, "attempts", None),
                  "latency_ms": getattr(execution, "latency_ms", None), "wall_ms": int((time.monotonic() - began) * 1000),
                  "prompt_tokens": getattr(execution, "prompt_tokens", None),
                  "completion_tokens": getattr(execution, "completion_tokens", None), "prompt_chars": len(prompt)}
        self.records.append(record)
        if self.log_path:
            _append_jsonl(self.log_path, record)
        return execution

    @staticmethod
    def summarise(records: list[dict]) -> dict:
        return {"calls": len(records),
                "transport_attempts": sum(int(r["attempts"] or 0) for r in records),
                "retried_calls": sum(1 for r in records if (r["attempts"] or 0) > 1),
                "failed_calls": sum(1 for r in records if r["status"] != "success"),
                "prompt_tokens": sum(int(r["prompt_tokens"] or 0) for r in records),
                "completion_tokens": sum(int(r["completion_tokens"] or 0) for r in records),
                "model_wall_ms": sum(r["wall_ms"] for r in records)}


def _append_jsonl(path: Path, record: dict) -> None:
    """Append one record and force it to disk, so an interrupted run keeps every finished record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, default=str) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: str | Path) -> list[dict]:
    """Records of a JSONL checkpoint; a final partial line (write cut by an interruption) is ignored."""
    records = []
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
    return records


def predict(modes: tuple[str, ...], cases_path: str | Path = DEFAULT_CASES, *, model=None, judge=None,
            corpus_path: str | Path = DEFAULT_CORPUS, pricing_path: str | Path = DEFAULT_PRICING,
            transport: str = "memory", case_ids: tuple[str, ...] = (), settings: SingleAgentSettings | None = None,
            retriever_factory: Callable | None = None, progress: Callable[[str], None] = print,
            judge_max_claims: int | None = None, multi_agent_model=None, judge_name: str | None = None,
            checkpoint_dir: str | Path | None = None, resume: bool = False) -> dict:
    """Phase 1. Returns {"metadata": ..., "predictions": {mode: [prediction, ...]}}.

    With ``checkpoint_dir`` every finished prediction is appended to ``partial-<mode>.jsonl`` and every
    model call to ``model-calls.jsonl`` immediately. With ``resume`` the predictions already in the
    checkpoint (successes and failures alike) are kept as recorded and only the missing cases run: a
    failed attempt is never re-run or replaced. Evaluation capture only; no effect on the modes.
    """
    metadata, cases = load_cases(cases_path)
    if case_ids:
        cases = tuple(case for case in cases if case.case_id in case_ids)
    corpus = {item["chunk_id"]: item for item in json.loads(Path(corpus_path).read_text(encoding="utf-8"))}
    checkpoint = Path(checkpoint_dir) if checkpoint_dir else None
    log = checkpoint / "model-calls.jsonl" if checkpoint else None
    recorder = CallRecorder(model, log) if model is not None else None
    if multi_agent_model is not None and multi_agent_model is not model:
        proposal_recorder = CallRecorder(multi_agent_model, log)
    else:
        proposal_recorder = recorder if multi_agent_model is not None else None
    model, multi_agent_model = recorder or model, proposal_recorder
    recorders = [r for r in dict.fromkeys([recorder, proposal_recorder]) if r is not None]
    results: dict[str, list[dict]] = {}
    resumed: dict[str, list[str]] = {}
    interrupted_attempts: dict[str, list[str]] = {}
    for mode in modes:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode}; choose from {MODES}")
        if mode in ("prompt_only", "single_agent_react_rag") and model is None:
            raise ValueError(f"{mode} needs a model adapter")
        results[mode] = []
        partial = checkpoint / f"partial-{mode}.jsonl" if checkpoint else None
        if partial and partial.exists() and not resume:
            raise FileExistsError(f"{partial} exists: pass resume (--resume) to keep it, or choose a new output folder")
        done = {}
        for item in read_jsonl(partial) if (partial and resume) else []:
            done.setdefault(item["case_id"], item)  # the first recorded attempt is kept, never a later one
        # R6.1: every attempt is logged before it starts, so one lost to an interruption is still reported
        # (attempt started, no recorded outcome) instead of disappearing.
        attempts_log = checkpoint / f"attempts-{mode}.jsonl" if checkpoint else None
        started: dict[str, int] = {}
        for event in read_jsonl(attempts_log) if (attempts_log and attempts_log.exists()) else []:
            if event.get("event") == "started":
                started[event["case_id"]] = started.get(event["case_id"], 0) + 1
        interrupted = sorted(case_id for case_id, count in started.items()
                             if count > (1 if case_id in done else 0))
        if interrupted:
            interrupted_attempts.setdefault(mode, []).extend(interrupted)
        for case in cases:
            if case.case_id in done:
                results[mode].append(done[case.case_id])
                resumed.setdefault(mode, []).append(case.case_id)
                progress(f"{mode} {case.case_id}: kept from checkpoint ({done[case.case_id]['status']})")
                continue
            for active in recorders:
                active.start(mode, case.case_id)
            if attempts_log:
                _append_jsonl(attempts_log, {"mode": mode, "case_id": case.case_id, "event": "started",
                                             "attempt": started.get(case.case_id, 0) + 1,
                                             "utc": datetime.now(timezone.utc).isoformat()})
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
            prediction["groundedness"] = evaluate_prediction(prediction, corpus, judge, judge_max_claims, judge_name)
            calls = [r for active in recorders for r in active.records]
            if calls:
                prediction["model_call_log"] = CallRecorder.summarise(calls)
            prediction["wall_ms"] = int((time.monotonic() - began) * 1000)
            results[mode].append(prediction)
            if partial:
                _append_jsonl(partial, prediction)
            if attempts_log:
                _append_jsonl(attempts_log, {"mode": mode, "case_id": case.case_id, "event": "finished",
                                             "status": prediction["status"], "error": prediction.get("error"),
                                             "utc": datetime.now(timezone.utc).isoformat()})
            progress(f"{mode} {case.case_id} {case.scenario}: {prediction['status']} ({prediction['handoff']}) "
                     f"in {time.monotonic() - began:.1f}s")
    if resumed:
        metadata = {**metadata, "resumed_from_checkpoint": resumed}
    if interrupted_attempts:
        metadata = {**metadata, "interrupted_attempts_without_recorded_outcome": interrupted_attempts}
    return {"metadata": metadata, "predictions": results}


def _artifact(value, validator) -> dict | None:
    """A completed worksheet path is validated; a dict is taken as an already validated summary."""
    if value is None:
        return None
    if isinstance(value, (str, Path)):
        summary = validator(value)
        return {**summary.as_dict(), "_verdicts": summary.verdicts}
    return value


def score(predicted: dict, labels_path: str | Path = DEFAULT_LABELS, *, live_modes: tuple[str, ...] = (),
          manual_citation_audit=None, manual_review_baseline=None,
          run_info: dict | None = None, judge_agreement=None,
          judge_agreement_registered_sha256: str | None = None) -> dict:
    """Phases 2 and 3. Manual artifacts may be completed worksheet paths (validated here)."""
    from diligence.evaluation import judge_agreement as agreement
    from diligence.evaluation.manual_artifacts import (ArtifactSummary, validate_architecture_review,
                                                       validate_citation_audit, validate_judge_agreement)

    label_meta, labels = load_labels(labels_path)
    manual_citation_audit = _artifact(manual_citation_audit, validate_citation_audit)
    manual_review_baseline = _artifact(manual_review_baseline, validate_architecture_review)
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
    # R6.1 (OI-18): judge-human agreement comes only from the validated judge-agreement worksheet; the citation
    # audit is a separate release requirement and its verdicts are never used for kappa.
    if isinstance(judge_agreement, ArtifactSummary):
        worksheet = judge_agreement
    else:
        worksheet = validate_judge_agreement(judge_agreement, judge_agreement_registered_sha256)
    judged = agreement.judge_verdicts(p for predictions in predicted["predictions"].values() for p in predictions)
    report["judge_human_agreement"] = agreement.measure(worksheet, judged)
    if manual_review_baseline and manual_review_baseline.get("status") == "complete":
        reviewed = manual_review_baseline.get("_verdicts") or {}
        expected = {case: set(label["expected_oversights"]) for case, label in labels.items()
                    if case in reviewed and label["expected_oversights"]}
        found = sum(len(expected[case] & set(reviewed[case])) for case in expected)
        total = sum(len(items) for items in expected.values())
        oversights = report["modes"].get("full_multi_agent", {}).get("metrics", {}).get("holdout", {}).get("oversights", {})
        manual_review_baseline["measured"] = {
            "labeled_oversights": total, "baseline_identified": found,
            "baseline_recall": round(found / total, 4) if total else None,
            "system_recall": oversights.get("recall"),
        }
        for info in report["modes"].values():
            holdout = info["metrics"].get("holdout", {})
            if holdout.get("oversights"):
                holdout["oversights"]["reduction_vs_manual_review"] = manual_review_baseline["measured"]
    report["manual_artifacts"] = {name: {k: v for k, v in (value or {"status": "missing"}).items() if k != "_verdicts"}
                                  for name, value in (("citation_audit", manual_citation_audit),
                                                      ("architecture_review", manual_review_baseline))}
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
