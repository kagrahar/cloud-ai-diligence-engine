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

- The offline demonstration uses a deterministic response composer.
- The provider abstraction supports OpenAI and Anthropic, but no credential or SDK configuration was available in the verification environment; live model output is unverified.
- OFF/ON causality is therefore demonstrated through evidence consumption and deterministic sizing, not a live generative model response.

## Financial and architecture constraints

- No regional pricing is invented or finalized.
- Instance-level EBS bandwidth, volume limits and configuration feasibility remain unresolved.
- The result is conditional and routes missing evidence to human review.

## Missing course artifacts

- `Module-3-RAG-Final.pdf` and `checkpoint_3_1_retrieval_demo.py` remain unavailable in the workspace. `Checkpoint_2_1.docx` and `Checkpoint_3_1.docx` are available and reconciled above. Verification otherwise uses the proposal, implementation plan, checkpoint3.1.txt and live AWS pages.
