from __future__ import annotations

import csv
import json
from pathlib import Path

from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = Path("data/evidence/checkpoint31/aws-gp3-evidence.json")
LABELED = Path("data/evidence/checkpoint31/retrieval-labeled-queries.json")
OUTPUT = Path("docs/checkpoints/3.1/retrieval-evaluation.csv")


def main() -> int:
    retriever = Checkpoint31Retriever(CORPUS)
    labeled = json.loads(LABELED.read_text(encoding="utf-8"))
    rows = []

    dense_hits = 0
    bm25_hits = 0
    hybrid_hits = 0

    for item in labeled:
        query = item["query"]
        expected = item["expected_chunk_id"]

        dense_indices = retriever.embedding_model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        dense_scores = [
            (index, float(sum(a * b for a, b in zip(dense_indices, embedding))))
            for index, embedding in enumerate(retriever.embeddings)
        ]
        dense_scores.sort(key=lambda value: (-value[1], retriever.chunks[value[0]].chunk_id))
        dense_ids = [retriever.chunks[index].chunk_id for index, _score in dense_scores[:5]]

        bm25_ids = [retriever.chunks[index].chunk_id for index, _score in retriever.bm25.search(query, limit=5)]
        hybrid = retriever.search(query, sku="gp3", final_limit=5)
        hybrid_ids = [item.chunk.chunk_id for item in hybrid]

        dense_hit = expected in dense_ids
        bm25_hit = expected in bm25_ids
        hybrid_hit = expected in hybrid_ids
        dense_hits += dense_hit
        bm25_hits += bm25_hit
        hybrid_hits += hybrid_hit

        rows.append({
            "query_id": item["query_id"],
            "scenario": item["scenario"],
            "query": query,
            "expected_chunk_id": expected,
            "dense_top5": "|".join(dense_ids),
            "bm25_top5": "|".join(bm25_ids),
            "hybrid_top5": "|".join(hybrid_ids),
            "dense_hit_at_5": int(dense_hit),
            "bm25_hit_at_5": int(bm25_hit),
            "hybrid_hit_at_5": int(hybrid_hit),
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(json.dumps({
        "dataset_size": len(rows),
        "dense_recall_at_5": dense_hits / len(rows),
        "bm25_recall_at_5": bm25_hits / len(rows),
        "hybrid_recall_at_5": hybrid_hits / len(rows),
        "output": str(OUTPUT),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
