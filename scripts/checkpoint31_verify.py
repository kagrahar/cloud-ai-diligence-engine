from __future__ import annotations

import argparse
import json
from pathlib import Path

from diligence.retrieval.checkpoint31 import (
    Checkpoint31Retriever,
    refresh_authoritative_sources,
)


CORPUS = Path("data/evidence/checkpoint31/aws-gp3-evidence.json")
OUTPUT = Path("docs/checkpoints/3.1")


def ranked_dict(item) -> dict:
    return {
        "chunk_id": item.chunk.chunk_id,
        "document_title": item.chunk.document_title,
        "section": item.chunk.section,
        "source_url": item.chunk.source_url,
        "source_tier": item.chunk.source_tier,
        "provider": item.chunk.provider,
        "sku": item.chunk.sku,
        "excerpt": item.chunk.excerpt,
        "dense_score": round(item.dense_score, 6),
        "bm25_score": round(item.bm25_score, 6),
        "rrf_score": round(item.rrf_score, 6),
        "accepted": item.accepted,
        "rejection_reason": item.rejection_reason,
        "content_hash": item.chunk.content_hash,
    }


def trace_dict(trace) -> dict:
    return {
        "retrieval_enabled": trace.retrieval_enabled,
        "query": trace.query,
        "evidence_removed": list(trace.evidence_removed),
        "ranked_results": [ranked_dict(item) for item in trace.ranked],
        "passed_chunks": [item.chunk_id for item in trace.passed_chunks],
        "additional_iops": trace.additional_iops,
        "additional_throughput_mib_s": trace.additional_throughput,
        "response_status": trace.response_status,
        "response": trace.response,
        "duration_ms": trace.duration_ms,
    }


def recall_at_k(retriever: Checkpoint31Retriever, k: int = 5) -> float:
    labeled = (
        ("gp3 3000 IOPS baseline", "aws-gp3-iops-1"),
        ("gp3 125 MiB/s throughput baseline", "aws-gp3-throughput-1"),
        ("gp3 volume can be 64 TiB", "aws-gp3-limits-1"),
    )
    hits = 0
    for query, relevant_id in labeled:
        ranked = retriever.search(query, sku="gp3", final_limit=k)
        if any(item.chunk.chunk_id == relevant_id and item.accepted for item in ranked):
            hits += 1
    return hits / len(labeled)


def citation_support(retriever: Checkpoint31Retriever) -> float:
    queries = (
        "gp3 3000 IOPS baseline",
        "gp3 125 MiB/s throughput baseline",
        "gp3 volume can be 64 TiB",
    )
    supported = 0
    for query in queries:
        trace = retriever.assess(query, retrieval_enabled=True)
        if any(
            chunk.source_url.startswith("https://docs.aws.amazon.com/")
            and len(chunk.content_hash) == 64
            for chunk in trace.passed_chunks
        ):
            supported += 1
    return supported / len(queries)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="checkpoint31_verify")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)

    refresh_result = None
    if args.refresh:
        refresh_result = refresh_authoritative_sources("data/evidence/checkpoint31/live")

    retriever = Checkpoint31Retriever(CORPUS)
    query = "What disk operation capacity and data transfer rate are included without provisioning additional storage performance?"

    off = retriever.assess(query, retrieval_enabled=False)
    on = retriever.assess(query, retrieval_enabled=True)
    removed = retriever.assess(
        query,
        retrieval_enabled=True,
        evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1"),
    )

    scenario_results = {
        "correct_authoritative_evidence": retriever.assess(
            "gp3 baseline IOPS throughput", retrieval_enabled=True
        ),
        "wrong_storage_class_gp2": retriever.search("gp2 throughput volume baseline", sku="gp3"),
        "wrong_storage_class_io2": retriever.search("io2 provisioned IOPS throughput", sku="gp3"),
        "missing_evidence": retriever.assess(
            "gp3 baseline",
            retrieval_enabled=True,
            evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1", "aws-gp3-migration-cost-1"),
        ),
        "conflicting_vendor_claim": retriever.search(
            "All 6000 IOPS and 250 MiB/s included in gp3 baseline storage",
            sku="gp3",
        ),
        "paraphrased_query": retriever.assess(query, retrieval_enabled=True),
    }

    args.output.mkdir(parents=True, exist_ok=True)

    comparison = {
        "workload": {
            "storage_type": "gp3",
            "required_iops": 6000,
            "required_throughput_mib_s": 250,
            "vendor_assumption": "All required performance is included in baseline storage price",
        },
        "retrieval_off": trace_dict(off),
        "retrieval_on": trace_dict(on),
        "evidence_removed": trace_dict(removed),
        "calculation": {
            "baseline_iops": 3000,
            "baseline_throughput_mib_s": 125,
            "additional_iops": on.additional_iops,
            "additional_throughput_mib_s": on.additional_throughput,
            "conditional_on": [
                "EC2 instance EBS bandwidth",
                "volume limits",
                "applicable pricing",
                "configuration feasibility",
            ],
        },
        "refresh": refresh_result,
        "embedding_model": retriever.model_name,
        "similarity_metric": "cosine",
        "recall_at_5": recall_at_k(retriever, 5),
        "citation_support": citation_support(retriever),
    }
    (args.output / "retrieval-comparison.json").write_text(
        json.dumps(comparison, indent=2), encoding="utf-8"
    )

    traces = {
        "embedding_model": retriever.model_name,
        "similarity_metric": "cosine",
        "dense_limit": 5,
        "bm25_limit": 5,
        "fusion": "reciprocal rank fusion",
        "final_limit": 5,
        "scenarios": {},
    }
    for name, value in scenario_results.items():
        if hasattr(value, "ranked"):
            traces["scenarios"][name] = trace_dict(value)
        else:
            traces["scenarios"][name] = {
                "ranked_results": [ranked_dict(item) for item in value],
            }
    (args.output / "retrieval-traces.json").write_text(
        json.dumps(traces, indent=2), encoding="utf-8"
    )

    from diligence.application.react import ExecutionLimits, ReActEngine
    from diligence.infrastructure.fixtures import initial_state
    from diligence.infrastructure.model_adapters import ConfiguredModelAdapter
    from diligence.infrastructure.sqlite_store import SQLiteStore

    agent_store = SQLiteStore(args.output / "agent-traces.sqlite3")
    engine = ReActEngine(agent_store)

    offline_results = {}
    for name, retrieval_enabled, removed in (
        ("retrieval_off", False, ()),
        ("retrieval_on", True, ()),
        ("evidence_removed", True, ("aws-gp3-iops-1", "aws-gp3-throughput-1")),
    ):
        state = initial_state("storage").model_copy(update={"case_id": f"checkpoint31-{name}"})
        agent_result = engine.run_checkpoint31(
            state,
            retriever=retriever,
            retrieval_enabled=retrieval_enabled,
            evidence_removed=removed,
            limits=ExecutionLimits(),
        )
        model_prompt = (
            "Summarize this evidence-grounded gp3 assessment. "
            "Do not approve unsupported sizing. "
            + ("Retrieval output: " + json.dumps(comparison[name], default=str) if name in comparison else "")
        )
        model_execution = ConfiguredModelAdapter().complete(model_prompt)
        offline_results[name] = {
            "agent_status": agent_result.status,
            "action_trace": [
                {
                    "action": event.action,
                    "rationale": event.rationale,
                    "arguments": event.arguments,
                    "result": event.result,
                    "source_ids": list(event.source_ids),
                }
                for event in agent_result.trace
            ],
            "model_execution": {
                "mode": model_execution.mode,
                "provider": model_execution.provider,
                "model": model_execution.model,
                "status": model_execution.status,
                "latency_ms": model_execution.latency_ms,
                "response_present": bool(model_execution.response),
            },
        }

    (args.output / "live-agent-trace.json").write_text(
        json.dumps({
            "actual_live_llm_execution": False,
            "reason": "No live model credential or configured provider is available in the workspace",
            "executions": offline_results,
        }, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(comparison, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
