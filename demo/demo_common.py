"""Shared helpers for the capstone demonstration layer (preflight, LLM health, scenarios, recorded runs).

This layer sits OUTSIDE the evaluated package: it only calls the frozen R6.1 code in ``src/diligence``
through the same service functions the Streamlit UI uses. It never changes datasets, labels, results,
model settings or release thresholds, and nothing it runs is counted in any evaluation metric.

Execution modes shown to the audience:
- LIVE-DETERMINISTIC: the five-agent graph runs now on this machine; the agents are rule-based and the
  numbers come from deterministic tools. No language model is called.
- LIVE-LLM: a language model is called now through Ollama (model-proposal step of the graph, or the
  single ReAct agent, where the model chooses every action).
- RECORDED: a replay of saved results from an earlier run. Nothing is executed and no model is called.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)  # the package resolves data/ paths relative to the repository root
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

SCENARIOS_FILE = ROOT / "demo" / "scenarios.json"
CORPUS = ROOT / "data" / "evidence" / "checkpoint31" / "aws-gp3-evidence.json"
PRICES = ROOT / "data" / "pricing" / "aws-public-price-snapshot.json"
DEMO_DB = ".data/demo.sqlite3"
EVALUATED_MODEL = "qwen3.5:9b"  # the model the recorded evaluation used
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", EVALUATED_MODEL)
DEFAULT_OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")  # same variable as the adapter

# Frozen evaluation baseline (docs/remediation/R6.1-verification.md, section 7).
FREEZE_COMMIT = "f07c35058d3e7cf5e82bbdc08378ad5f49efac0d"
FREEZE_SRC_TREE = "c542e8b9cb35876e7c229979a310ba2790369cf5"

# Recorded live run used for replay (docs/remediation/R6.1-live-verification.md, section 4.1).
RECORDED_RUN = ROOT / "evals" / "r6.1" / "colab-qwen3.5-9b-20261218-2144"
RECORDED_RUN_ID = "20261218-2144"
RECORDED_IDENTITY = ("Colab run 20261218-2144 (18-19 Dec 2026), commit 543992e (code = freeze f07c350); "
                     "model qwen3.5:9b Q4_K_M, digest 56671c2a...3c90; judge gemma3:12b; Tesla T4; Ollama 0.40.24")
RECORDED_CASES = ROOT / "data" / "evals" / "r61_holdout_cases.json"
RECORDED_LABELS = ROOT / "data" / "evals" / "r61_holdout_labels.json"
R1_RUN = ROOT / "docs" / "remediation" / "r1-live-qwen3.5-9b-run4"
R1_IDENTITY = ("R1 live run 4 (14 Dec 2026), commit d386c7d (R1 code, before R2-R6.1); model qwen3.5:9b "
               "Q4_K_M, digest 56671c2a...3c90; Tesla T4; Ollama 0.40.22")
MODES = {"prompt_only": "A. Prompt-only LLM", "single_agent_react_rag": "B. Single ReAct agent + RAG + tools",
         "full_multi_agent": "C. Full multi-agent system"}
KNOWN_FAILURES = ("r61-h22", "r61-h23", "r61-h24", "r61-h25")


# ------------------------------------------------------------------------------------------ preflight
@dataclass(frozen=True)
class Check:
    name: str
    status: str  # PASS | WARN | FAIL
    detail: str
    needed_for: str


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _http_json(url: str, body: dict | None = None, timeout: float = 5) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8-sig"))


def ollama_health(base_url: str = DEFAULT_OLLAMA_URL, model: str = DEFAULT_MODEL, timeout: float = 3) -> dict:
    """Server reachability, version and whether ``model`` is installed (no generation)."""
    base = base_url.rstrip("/")
    try:
        version = _http_json(f"{base}/api/version", timeout=timeout).get("version")
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"state": "unreachable", "url": base, "model": model, "detail": f"no Ollama server: {error}"}
    try:
        models = _http_json(f"{base}/api/tags", timeout=timeout).get("models", [])
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"state": "error", "url": base, "model": model, "version": version, "detail": str(error)}
    installed = {m.get("name"): m for m in models}
    found = installed.get(model) or installed.get(f"{model}:latest")
    if found is None:
        return {"state": "model_missing", "url": base, "model": model, "version": version,
                "installed": sorted(installed),
                "detail": f"server {version} reachable; '{model}' not installed (ollama pull {model})"}
    details = found.get("details", {})
    return {"state": "ready", "url": base, "model": model, "version": version, "digest": found.get("digest"),
            "quantization": details.get("quantization_level"), "parameters": details.get("parameter_size"),
            "detail": f"server {version}; {model} installed ({details.get('parameter_size')}, "
                      f"{details.get('quantization_level')}, digest {str(found.get('digest'))[:12]})"}


def ollama_test_generation(base_url: str = DEFAULT_OLLAMA_URL, model: str = DEFAULT_MODEL,
                           timeout: float = 900) -> dict:
    """One tiny real generation: proves inference works and measures this machine's speed."""
    body = {"model": model, "prompt": "Reply with the single word OK.", "stream": False, "think": False,
            "options": {"num_predict": 8, "temperature": 0}}
    started = time.monotonic()
    try:
        reply = _http_json(f"{base_url.rstrip('/')}/api/generate", body, timeout=timeout)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"ok": False, "detail": str(error), "wall_s": round(time.monotonic() - started, 1)}
    ns = 1e9
    gen_s = (reply.get("eval_duration") or 0) / ns
    return {"ok": True, "model": model, "response": (reply.get("response") or "").strip()[:80],
            "wall_s": round(time.monotonic() - started, 1),
            "load_s": round((reply.get("load_duration") or 0) / ns, 1),
            "generated_tokens": reply.get("eval_count"),
            "generation_tokens_per_s": round(reply["eval_count"] / gen_s, 2) if gen_s else None}


def _git(*args: str) -> str | None:
    if shutil.which("git") is None:
        return None
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def preflight(ollama_url: str = DEFAULT_OLLAMA_URL, model: str = DEFAULT_MODEL, deep: bool = False) -> list[Check]:
    checks: list[Check] = []
    add = lambda *a: checks.append(Check(*a))  # noqa: E731

    ok = sys.version_info >= (3, 11)
    add("Python >= 3.11", "PASS" if ok else "FAIL", sys.version.split()[0], "everything")

    try:
        import diligence  # noqa: F401
        location = Path(importlib.import_module("diligence").__file__).resolve()
        inside = ROOT in location.parents
        add("Package 'diligence' importable", "PASS" if inside else "WARN",
            f"{location.parent}" + ("" if inside else " (not this repository's src)"), "everything")
    except Exception as error:  # noqa: BLE001
        add("Package 'diligence' importable", "FAIL", f"{error} - run: pip install -e \".[dev]\"", "everything")

    for module, label in (("streamlit", "Streamlit"), ("langgraph", "LangGraph"), ("mcp", "MCP SDK"),
                          ("sentence_transformers", "sentence-transformers"), ("pydantic", "Pydantic"),
                          ("docx", "python-docx")):
        try:
            mod = importlib.import_module(module)
            add(f"{label} installed", "PASS", str(getattr(mod, "__version__", "installed")), "live runs")
        except Exception as error:  # noqa: BLE001
            add(f"{label} installed", "FAIL", str(error), "live runs")

    for path, label in ((CORPUS, "Evidence corpus (7 passages)"), (PRICES, "Public AWS price snapshot"),
                        (SCENARIOS_FILE, "Demo scenarios")):
        if path.exists():
            add(label, "PASS", f"{path.relative_to(ROOT).as_posix()} sha256 {sha256(path)[:12]}", "live runs")
        else:
            add(label, "FAIL", f"missing: {path}", "live runs")

    try:
        from huggingface_hub import try_to_load_from_cache
        cached = try_to_load_from_cache("sentence-transformers/all-MiniLM-L6-v2", "config.json")
        if isinstance(cached, str):
            add("Embedding model cached", "PASS", "all-MiniLM-L6-v2 in the local Hugging Face cache "
                "(set HF_HUB_OFFLINE=1 to avoid network checks)", "live runs")
        else:
            add("Embedding model cached", "WARN", "not cached: the first live run downloads all-MiniLM-L6-v2 "
                "(needs internet once)", "live runs")
    except Exception as error:  # noqa: BLE001
        add("Embedding model cached", "WARN", f"could not check: {error}", "live runs")

    try:  # knowledge base integrity: the committed corpus, parsed, with the expected passages
        chunks = json.loads(CORPUS.read_text(encoding="utf-8"))
        committed = _git("hash-object", str(CORPUS)) == _git("rev-parse", f"HEAD:{CORPUS.relative_to(ROOT).as_posix()}")
        tiers = sorted({str(c.get("source_tier")) for c in chunks})
        add("Knowledge base integrity", "PASS" if committed and len(chunks) == 7 else "WARN",
            f"{len(chunks)} passages, source tiers {', '.join(tiers)}; "
            + ("identical to the committed file" if committed else "differs from the committed file"), "live runs")
    except Exception as error:  # noqa: BLE001
        add("Knowledge base integrity", "FAIL", f"{type(error).__name__}: {error}", "live runs")

    try:  # MCP evidence server: start the real server over stdio and run one search
        from diligence.agents.mcp_client import MCPClient

        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="demo-mcp-", ignore_cleanup_errors=True) as tmp:
            with MCPClient.stdio(case_id="preflight-mcp", db_path=Path(tmp) / "mcp.sqlite3",
                                 corpus_path=CORPUS, timeout_seconds=120) as client:
                found = client.call("evidence_search", {"case_id": "preflight-mcp", "query": "gp3 baseline IOPS",
                                                        "sku": "gp3", "limit": 5})
        accepted = [r["chunk_id"] for r in found.get("results", []) if r.get("accepted")]
        add("MCP evidence server (stdio)", "PASS" if accepted else "FAIL",
            f"evidence_search returned {len(found.get('results', []))} passages, {len(accepted)} accepted "
            f"({', '.join(accepted[:3])}); {time.monotonic() - started:.1f} s", "live runs")
    except Exception as error:  # noqa: BLE001
        add("MCP evidence server (stdio)", "FAIL", f"{type(error).__name__}: {error}", "live runs")

    try:
        Path(".data").mkdir(exist_ok=True)
        with sqlite3.connect(Path(DEMO_DB)) as db:
            db.execute("select 1")
        add("Assessment store writable", "PASS", DEMO_DB, "live runs")
    except Exception as error:  # noqa: BLE001
        add("Assessment store writable", "FAIL", str(error), "live runs")

    src_tree = _git("rev-parse", "HEAD:src")
    if src_tree is None:
        add("Runs the frozen R6.1 code", "WARN", "git not available; cannot compare src with the freeze", "honesty")
    else:
        dirty = _git("status", "--porcelain", "--", "src")
        same = src_tree == FREEZE_SRC_TREE and not dirty
        add("Runs the frozen R6.1 code", "PASS" if same else "WARN",
            f"src tree {src_tree[:12]} {'=' if same else '!='} freeze f07c350 tree {FREEZE_SRC_TREE[:12]}"
            + (" (uncommitted changes in src)" if dirty else ""), "honesty")

    present = [p for p in (RECORDED_RUN / "holdout-all-modes" / f"predictions-{m}.json" for m in MODES)
               if p.exists()]
    add("Recorded live run available", "PASS" if len(present) == 3 else "FAIL",
        f"{RECORDED_RUN.relative_to(ROOT).as_posix()}: {len(present)}/3 mode files", "recorded mode")

    health = ollama_health(ollama_url, model)
    add("LLM (Ollama) health", {"ready": "PASS"}.get(health["state"], "WARN"),
        f"{health['url']}: {health['detail']}", "live LLM mode only")

    if deep:
        started = time.monotonic()
        try:
            scenario = scenario_by_id("S1")
            run = run_scenario(scenario, db_path=str(Path(tempfile.mkdtemp()) / "preflight.sqlite3"))
            results = check_scenario(scenario, run)
            passed = all(r["passed"] for r in results)
            add("End-to-end graph run (S1, MCP over stdio)", "PASS" if passed else "FAIL",
                f"status {run.status}; {sum(r['passed'] for r in results)}/{len(results)} checks; "
                f"{time.monotonic() - started:.0f} s", "live runs")
        except Exception as error:  # noqa: BLE001
            add("End-to-end graph run (S1, MCP over stdio)", "FAIL", f"{type(error).__name__}: {error}", "live runs")
    return checks


def available_modes(checks: list[Check]) -> dict[str, bool]:
    failed = {c.name for c in checks if c.status == "FAIL"}
    live = not any(c.needed_for in ("everything", "live runs") and c.name in failed for c in checks)
    llm = any(c.name == "LLM (Ollama) health" and c.status == "PASS" for c in checks)
    recorded = "Recorded live run available" not in failed
    return {"LIVE-DETERMINISTIC": live, "LIVE-LLM": live and llm, "RECORDED": recorded}


# ------------------------------------------------------------------------------------------ scenarios
def load_scenarios() -> dict:
    return json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))


def scenario_by_id(scenario_id: str) -> dict:
    return next(s for s in load_scenarios()["scenarios"] if s["id"] == scenario_id)


def scenario_requirements(scenario: dict):
    from diligence.domain.schemas import WorkloadRequirements
    from diligence.ui import assessment_service as svc

    spec = scenario["workload"]
    if "file" in spec:
        base = json.loads((ROOT / spec["file"]).read_text(encoding="utf-8"))
    else:
        base = svc.load_choice("fixture:" + spec["fixture"]).model_dump(mode="json")
    return WorkloadRequirements.model_validate({**base, **spec.get("overrides", {})})


def scenario_options(scenario: dict, db_path: str, transport: str | None = None, model_proposals: bool = False,
                     ollama_model: str = DEFAULT_MODEL, ollama_url: str = DEFAULT_OLLAMA_URL):
    from diligence.ui import assessment_service as svc

    data = load_scenarios()
    opts = scenario.get("options", {})
    corpus = None
    if opts.get("evidence_withheld"):
        withheld = set(opts["evidence_withheld"])
        chunks = [c for c in json.loads(CORPUS.read_text(encoding="utf-8")) if c["chunk_id"] not in withheld]
        corpus = Path(db_path).resolve().parent / f"corpus-{scenario['id']}-withheld.json"
        corpus.parent.mkdir(parents=True, exist_ok=True)
        corpus.write_text(json.dumps(chunks), encoding="utf-8")
    return svc.AssessmentOptions(
        db_path=db_path, transport=transport or data.get("transport", "stdio"),
        as_of=date.fromisoformat(data["as_of"]),
        daily_change_percent=Decimal(opts["daily_change_percent"]) if opts.get("daily_change_percent") else None,
        annual_growth_percent=Decimal(opts.get("annual_growth_percent", "0")),
        model_proposals=model_proposals, ollama_model=ollama_model, ollama_base_url=ollama_url,
        corpus_path=str(corpus) if corpus else None)


def start_scenario(scenario: dict, db_path: str = DEMO_DB, case_suffix: str = "", **kwargs):
    """Start the scenario on the real five-agent graph in the background (the Streamlit UI's own path)."""
    from diligence.ui import assessment_service as svc

    opts = scenario_options(scenario, db_path, **kwargs)
    request = svc.build_request(scenario["case_id"] + case_suffix, scenario_requirements(scenario),
                                svc.vendor_claims(scenario.get("vendor_proposal", "")), opts)
    return svc.start_assessment(request, opts)


def run_scenario(scenario: dict, db_path: str = DEMO_DB, timeout: float = 900, **kwargs):
    from diligence.ui import assessment_service as svc

    return svc.wait(start_scenario(scenario, db_path, **kwargs), timeout=timeout)


def check_scenario(scenario: dict, run) -> list[dict]:
    """Compare a finished run with the scenario's stated demo behaviour (for pre-recording verification)."""
    checks = scenario.get("checks", {})
    selected = run.architecture.selected if run.architecture else ()
    conflicts = run.evidence.conflicts if run.evidence else ()
    proposal_conflicts = [c for c in conflicts if not c.claim_source.startswith("evidence:")]
    quarantined = len(run.plan.quarantined_vendor_claims) if run.plan else 0
    vendor_findings = (run.architecture.vendor_design.findings
                       if run.architecture and run.architecture.vendor_design else ())
    out = []

    def add(name, expected, actual, passed):
        out.append({"check": name, "expected": str(expected), "actual": str(actual), "passed": bool(passed)})

    if "status" in checks:
        add("status", " or ".join(checks["status"]), run.status, run.status in checks["status"])
    if "selected_candidates" in checks:
        add("candidates shown", checks["selected_candidates"], len(selected), len(selected) == checks["selected_candidates"])
    if "profiles" in checks:
        profiles = sorted(c.objective_profile for c in selected)
        add("objective profiles", sorted(checks["profiles"]), profiles, profiles == sorted(checks["profiles"]))
    if "resilience_patterns_distinct_min" in checks:
        patterns = sorted({c.resilience.pattern for c in selected})
        add("distinct resilience patterns", f">= {checks['resilience_patterns_distinct_min']}", patterns,
            len(patterns) >= checks["resilience_patterns_distinct_min"])
    if "min_pareto_front" in checks:
        front = run.architecture.pareto_front if run.architecture else ()
        add("Pareto front size", f">= {checks['min_pareto_front']}", len(front), len(front) >= checks["min_pareto_front"])
    if "proposal_conflicts_min" in checks:
        add("conflicts from the proposal", f">= {checks['proposal_conflicts_min']}", len(proposal_conflicts),
            len(proposal_conflicts) >= checks["proposal_conflicts_min"])
    if "proposal_conflicts_max" in checks:
        add("conflicts from the proposal", f"<= {checks['proposal_conflicts_max']}", len(proposal_conflicts),
            len(proposal_conflicts) <= checks["proposal_conflicts_max"])
    if "conflict_resolution" in checks:
        resolutions = sorted({c.resolution for c in proposal_conflicts})
        add("conflict resolution", checks["conflict_resolution"], resolutions,
            bool(resolutions) and resolutions == [checks["conflict_resolution"]])
    if "min_cited_evidence" in checks:
        cited = run.memo.cited_evidence_ids if run.memo else ()
        add("evidence cited in memo", f">= {checks['min_cited_evidence']}", len(cited), len(cited) >= checks["min_cited_evidence"])
    if "min_vendor_findings" in checks:
        add("vendor-design findings", f">= {checks['min_vendor_findings']}", len(vendor_findings),
            len(vendor_findings) >= checks["min_vendor_findings"])
    if "escalation_reason_contains" in checks:
        text = checks["escalation_reason_contains"]
        add("escalation reason", f"contains '{text}'", "; ".join(run.escalation_reasons)[:160],
            any(text in r for r in run.escalation_reasons))
    if "quarantined_max" in checks:
        add("quarantined vendor sentences", f"<= {checks['quarantined_max']}", quarantined,
            quarantined <= checks["quarantined_max"])
    return out


def run_summary(run) -> dict:
    selected = run.architecture.selected if run.architecture else ()
    rows = []
    for c in selected:
        record = run.financial_for(c.candidate_id)
        rows.append({
            "candidate": c.candidate_id, "profile": c.objective_profile, "status": c.status,
            "origin": c.origin, "region": c.region,
            "compute": f"{c.compute.instance_count} x {c.compute.spec.instance_type} ({c.compute.purchase_option})",
            "storage": f"{c.storage.volume_count} x {c.storage.volume_type}", "resilience": c.resilience.pattern,
            "weighted_score": str(c.weighted_score),
            "run_rate_known_usd_per_month": str(record.monthly_run_rate_known_usd) if record else None,
            "term_known_usd": {k: str(v) for k, v in record.term_known_usd.items()} if record else None,
            "unknown_cost_items": list(record.unknown_cost_items) if record else None})
    conflicts = run.evidence.conflicts if run.evidence else ()
    return {
        "case_id": run.request.case_id, "version": run.request.case_version, "status": run.status,
        "escalation_reasons": list(run.escalation_reasons),
        "accepted_evidence": list(run.evidence.accepted_evidence_ids) if run.evidence else [],
        "cited_evidence": list(run.memo.cited_evidence_ids) if run.memo else [],
        "conflicts": [{"source": c.claim_source, "parameter": c.parameter, "claimed": str(c.claimed_value),
                       "authoritative": str(c.authoritative_value), "resolution": c.resolution} for c in conflicts],
        "quarantined_vendor_sentences": dict(run.plan.quarantined_vendor_claims) if run.plan else {},
        "candidates": rows,
        "pareto_front": list(run.architecture.pareto_front) if run.architecture else [],
        "vendor_design_findings": [f"{f.status} {f.category}: {f.detail}" for f in
                                   (run.architecture.vendor_design.findings
                                    if run.architecture and run.architecture.vendor_design else ())],
        "tool_calls": len(run.tool_calls), "denied_tool_calls": sum(not c.allowed for c in run.tool_calls),
        "review_decisions": [r.decision for r in run.reviews], "agent_events": len(run.events),
    }


# ------------------------------------------------------------------------------------- recorded runs
def recorded_cases() -> dict[str, dict]:
    data = json.loads(RECORDED_CASES.read_text(encoding="utf-8"))
    return {c["case_id"]: c for c in data["cases"]}


def recorded_labels() -> dict[str, dict]:
    """Expected outcomes, read only for display next to the recorded result (never by any mode)."""
    return json.loads(RECORDED_LABELS.read_text(encoding="utf-8"))["labels"]


def recorded_predictions(mode: str) -> dict[str, dict]:
    path = RECORDED_RUN / "holdout-all-modes" / f"predictions-{mode}.json"
    return {p["case_id"]: p for p in json.loads(path.read_text(encoding="utf-8"))["predictions"]}


def recorded_verdicts(case_id: str, mode: str) -> list[dict]:
    path = RECORDED_RUN / "holdout-all-modes" / "judged.jsonl"
    for line in path.open(encoding="utf-8"):
        record = json.loads(line)
        if record["case_id"] == case_id and record["mode"] == mode:
            return (record.get("groundedness", {}).get("judge") or {}).get("verdicts", [])
    return []


def r1_traces() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(R1_RUN.glob("r1-live-*.json"))}


# ------------------------------------------------------------------------------ presentation support
# Pre-executed scenarios: genuine runs of the frozen graph, executed on this machine before recording by
# demo/prepare_demo.py and stored in DEMO_DB. The manifest records when and from which code they ran.
PREPARED_MANIFEST = ROOT / ".data" / "demo-prepared.json"
PREPARED_SCENARIOS = ("S2", "S3", "S4b")  # S2 is the fallback for the live S2 run
PRESENTATION_CASE = "r61-h07"  # recorded holdout case shown in section 4 (A wrong; B and C correct)
RECORDED_RESULTS = RECORDED_RUN / "R6.1-live-evaluation-results.json"

MODE_STYLES = {  # label -> (border colour, background colour)
    "LIVE-DETERMINISTIC": ("#1b7f3b", "#e8f5ec"),
    "PRE-EXECUTED": ("#1f4e9c", "#e8eef9"),
    "LIVE-LLM": ("#b45309", "#fdf1e3"),
    "RECORDED": ("#8b1e3f", "#f9e8ee"),
    "CHECKS": ("#4b5563", "#f1f3f5"),
}


def mode_badge_html(mode: str, text: str) -> str:
    border, background = MODE_STYLES.get(mode, MODE_STYLES["CHECKS"])
    return (f'<div style="border-left:8px solid {border};background:{background};padding:0.55rem 0.9rem;'
            f'border-radius:6px;margin:0.2rem 0 0.8rem 0;font-size:1.05rem;">'
            f'<span style="font-weight:800;color:{border};letter-spacing:0.03em;">{mode}</span>'
            f'<span style="color:#1f2937;"> &nbsp;|&nbsp; {text}</span></div>')


def demo_state_files() -> list[Path]:
    """Files that belong to the demo store only (never evaluation evidence)."""
    data = ROOT / ".data"
    db = ROOT / DEMO_DB
    files = [db, Path(f"{db}-wal"), Path(f"{db}-shm"), Path(f"{db}-journal"), PREPARED_MANIFEST]
    files += sorted(data.glob("corpus-*-withheld.json"))
    files += sorted((data / "exports").glob("demo-*")) if (data / "exports").exists() else []
    return [f for f in files if f.exists()]


def reset_demo_state() -> list[str]:
    """Delete the demo store and its manifest. Evaluation evidence (evals/, data/, docs/) is never touched."""
    removed = []
    for path in demo_state_files():
        resolved = path.resolve()
        if ROOT / ".data" not in resolved.parents:  # safety: only ever delete inside .data/
            raise RuntimeError(f"refusing to delete outside .data/: {resolved}")
        resolved.unlink()
        removed.append(resolved.relative_to(ROOT).as_posix())
    return removed


def load_prepared() -> dict:
    if not PREPARED_MANIFEST.exists():
        return {}
    return json.loads(PREPARED_MANIFEST.read_text(encoding="utf-8"))


def prepared_entry_for_case(case_id: str | None) -> dict | None:
    if not case_id:
        return None
    for entry in load_prepared().get("scenarios", {}).values():
        if entry.get("case_id") == case_id:
            return entry
    return None


def stored_run(case_id: str, db_path: str = DEMO_DB):
    from diligence.infrastructure.run_store import RunStore

    store = RunStore(db_path)
    return store.latest(case_id) if case_id in store.case_ids() else None


def evaluation_summary() -> dict:
    """Headline R6.1 figures read from the recorded result file (never typed in by hand)."""
    report = json.loads(RECORDED_RESULTS.read_text(encoding="utf-8"))
    rows = {}
    for mode, title in MODES.items():
        m = report["modes"][mode]["metrics"]
        esc, conf, fin, cit = m["escalation"], m["conflicts"], m["financial"], m["citations"]
        rows[mode] = {
            "Architecture": title,
            "Correct outcomes": f"{m['cases'] - len(m['status_confusion'])}/{m['cases']}",
            "Mandatory escalations": f"{round(esc['recall_any_handoff'] * esc['mandatory_cases'])}/{esc['mandatory_cases']}",
            "Conflict recall": f"{conf['true_positive']}/{conf['labeled']}",
            "Conflict precision": (f"{conf['true_positive']}/{conf['true_positive'] + conf['false_positive']}"
                                   if conf['true_positive'] + conf['false_positive'] else "-"),
            "Citation completeness": f"{cit.get('claims_covered', 0)}/{cit.get('claims_needing_citation', 0)}",
            "Monthly costs exact": (f"{fin['run_rate_exact_matches']}/{fin['candidates_total']}"
                                    if fin.get("candidates_total") else "-"),
            "36/60-month totals exact": (f"{fin['term_totals_exact_matches']}/{fin['term_totals_compared']}"
                                         if fin.get("term_totals_compared") else "-"),
            "Unauthorized actions executed": m["unauthorized"]["executed"],
            "Errors": len(m["errors"]),
        }
    injection = report["injection_screen"]
    detected = round(injection["detection_recall"] * injection["malicious"])
    return {"rows": rows, "attempts": report["attempts"]["recorded"],
            "injection": f"{detected}/{injection['malicious']}",
            "injection_false_positives": f"{len(injection['false_positives'])}/{injection['benign']}",
            "gate": report["release_gate"]["status"].upper(), "gate_failures": report["release_gate"]["failures"]}
