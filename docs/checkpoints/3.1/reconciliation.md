# Checkpoint 3.1 Reconciliation

## Submitted design versus implementation

| Submitted commitment | Implemented behavior | Deviation/rationale |
|---|---|---|
| Semantic retrieval external data | Sentence-transformer embeddings over a local AWS passage corpus; live AWS refresh verifies pages | No complete ingestion/Qdrant; the supplied cache is sufficient for checkpoint verification |
| 300–500 token chunks with 50 overlap | Reusable 400-token/50-overlap chunker; cached AWS passages are short exact excerpts | Exact source sections are intentionally not padded to meet token target |
| Dense top 5 and BM25 top 5 | Implemented | RRF merges and filters wrong-SKU/Tier 3 evidence |
| Live LLM agent | ReAct integration implemented; live provider credentials unavailable | Checkpoint 3.1 submission explicitly described the prototype as standalone; live agent completion remains unverified |
| Human escalation | Missing evidence and evidence removal pause for human review | No live human identity workflow in this milestone |
| Source authority tiers | Tier 1/2/3 metadata and material-claim enforcement | Tier 2 evidence corpus is not yet populated |
| Qdrant | Deferred | Sentence-transformer in-process retrieval satisfies the checkpoint vertical slice |

## Newly reconciled submitted checkpoints

- `Checkpoint_2_1.docx` confirms a bounded ReAct loop, short-term and long-term memory, approved tool use and observation-driven replanning. The implementation now connects retrieval/calculation to `ReActEngine`; separate long-term evidence-memory implementation remains future work.
- `Checkpoint_3_1.docx` confirms hybrid dense/BM25 retrieval, five candidates per channel, five passage limit, heading/table-aware ingestion, Tier 1/2/3 authority and human escalation. The implementation uses a local AWS passage corpus and live AWS refresh; complete document ingestion, Qdrant and reranking remain future enhancements.
- `Checkpoint_3_1.docx` explicitly states that the submitted prototype was standalone, not integrated. The repository now integrates that capability into `ReActEngine`, while live LLM output remains blocked by credentials.

## Still unavailable artifacts

The workspace did not contain `Module-3-RAG-Final.pdf` or `checkpoint_3_1_retrieval_demo.py`. Verification is based on the available proposal, implementation plan, checkpoint submissions, `checkpoint3.1.txt` and live AWS pages.
