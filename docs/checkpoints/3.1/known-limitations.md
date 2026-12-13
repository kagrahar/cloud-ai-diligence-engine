# Checkpoint 3.1 Known Limitations

## Source ingestion

- The corpus cache contains curated exact passages and source metadata. It is not a complete ingestion of every AWS document section.
- The live refresh stores downloaded HTML/text and verifies required phrases, but it does not replace the cached passage corpus dynamically.
- `publication_date` is not populated because the pages did not expose a verified publication date in the checked content.

## Chunking

- Narrative chunks are short source excerpts, so they naturally deviate below 300–500 tokens.
- The reusable `chunk_narrative` helper provides approximately 400-token chunks with 50-token overlap for longer text.
- Table and footnote preservation is not fully implemented across arbitrary AWS documents.

## Retrieval

- Dense embeddings use `all-MiniLM-L6-v2` and cosine similarity.
- BM25 and RRF are implemented locally.
- No Qdrant vector store or reranking model is used in this checkpoint implementation.
- RRF is not evidence reliability or calibrated confidence.

## Agent and model

- The demonstration has no LLM API credential dependency and uses a deterministic response composer.
- OFF/ON causality is therefore demonstrated through evidence consumption and deterministic sizing, not a live generative model response.

## Financial and architecture constraints

- No regional pricing is invented or finalized.
- Instance-level EBS bandwidth, volume limits and configuration feasibility remain unresolved.
- The result is conditional and routes missing evidence to human review.

## Missing course artifacts

- The supplied workspace did not contain `Checkpoint_2_1.docx`, `Checkpoint_3_1.docx`, `Module-3-RAG-Final.pdf`, or `checkpoint_3_1_retrieval_demo.py`. Verification is based on the locally available proposal, implementation plan, checkpoint3.1.txt and live AWS pages.
