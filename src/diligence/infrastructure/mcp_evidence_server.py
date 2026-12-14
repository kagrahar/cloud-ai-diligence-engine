"""MCP server: typed evidence lookup and case-scoped branch records (R3).

This is a real Model Context Protocol server (official `mcp` Python SDK, FastMCP). It exposes the
backing storage to the agents; it is not the state manager. Tools:

- evidence_search (read-only): runs the Checkpoint 3.1 hybrid retriever (dense embeddings + BM25,
  reciprocal-rank fusion) over the evidence corpus and returns ranked passages with the retriever's
  acceptance decision;
- branch_record_put (scoped write): stores one Tree-of-Thought branch record for the bound case;
- branch_records_list (read-only): lists the bound case's branch records.

The server is bound to one case at start-up; any request for another case_id is refused (case
isolation). There are no execution, shell, network or provisioning tools.

Run over stdio:  python -m diligence.infrastructure.mcp_evidence_server --corpus ... --db ... --case-id ...
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

DEFAULT_CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


class BranchRecordStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS branch_records (
                    case_id TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    PRIMARY KEY (case_id, record_id)
                )
                """
            )

    def put(self, case_id: str, record_id: str, record: dict[str, Any]) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO branch_records (case_id, record_id, record_json) VALUES (?, ?, ?)",
                (case_id, record_id, json.dumps(record, sort_keys=True, default=str)),
            )

    def list(self, case_id: str) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                "SELECT record_id, record_json FROM branch_records WHERE case_id = ? ORDER BY record_id", (case_id,)
            ).fetchall()
        return [{"record_id": record_id, **json.loads(payload)} for record_id, payload in rows]


def build_server(*, case_id: str, db_path: str | Path, corpus_path: str | Path = DEFAULT_CORPUS,
                 retriever: Any = None) -> FastMCP:
    """Create the MCP server bound to one case. `retriever` defaults to the Checkpoint 3.1 retriever."""
    if retriever is None:
        from diligence.retrieval.checkpoint31 import Checkpoint31Retriever

        retriever = Checkpoint31Retriever(corpus_path)
    store = BranchRecordStore(db_path)
    server = FastMCP(
        "diligence-evidence",
        log_level="WARNING",
        instructions=("Typed evidence lookup over the approved evidence corpus and case-scoped Tree-of-Thought "
                      f"branch records. Bound to case {case_id}."),
    )

    def scope(requested: str) -> None:
        if requested != case_id:
            raise PermissionError(f"this server is bound to case {case_id}; cross-case access is forbidden")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False), structured_output=True)
    def evidence_search(case_id: str, query: str, sku: str, limit: int = 5) -> dict[str, Any]:
        """Hybrid (dense + BM25, RRF) search of the evidence corpus with SKU/tier/verification screening."""
        scope(case_id)
        if not 1 <= limit <= 10:
            raise ValueError("limit must be between 1 and 10")
        if not query.strip():
            raise ValueError("query must not be empty")
        ranked = retriever.search(query=query, sku=sku, dense_limit=limit, bm25_limit=limit, final_limit=limit)
        return {
            "query": query,
            "sku": sku,
            "retriever": type(retriever).__name__,
            "results": [
                {**item.chunk.to_dict(), "dense_score": item.dense_score, "bm25_score": item.bm25_score,
                 "rrf_score": item.rrf_score, "accepted": item.accepted, "rejection_reason": item.rejection_reason}
                for item in ranked
            ],
        }

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                                             openWorldHint=False), structured_output=True)
    def branch_record_put(case_id: str, record_id: str, record: dict[str, Any]) -> dict[str, Any]:
        """Store one Tree-of-Thought branch record for the bound case (idempotent upsert)."""
        scope(case_id)
        if not record_id or len(record_id) > 120:
            raise ValueError("record_id must be 1-120 characters")
        store.put(case_id, record_id, record)
        return {"stored": record_id, "case_id": case_id}

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False), structured_output=True)
    def branch_records_list(case_id: str) -> dict[str, Any]:
        """List the bound case's Tree-of-Thought branch records."""
        scope(case_id)
        return {"case_id": case_id, "records": store.list(case_id)}

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Diligence evidence MCP server (stdio)")
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--corpus", default=DEFAULT_CORPUS)
    args = parser.parse_args()
    build_server(case_id=args.case_id, db_path=args.db, corpus_path=args.corpus).run("stdio")


if __name__ == "__main__":
    main()
