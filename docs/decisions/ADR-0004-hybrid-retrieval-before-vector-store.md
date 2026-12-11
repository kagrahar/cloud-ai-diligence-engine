# ADR-0004: Hybrid Retrieval Before Vector Store Integration

- Status: Accepted for M3
- Date: 2026-12-11

## Context

M3 requires hybrid retrieval, source filtering, and conflict/missing-evidence escalation. The implementation contract also requires exact applicability and evidence provenance, with no invented live sources.

## Decision

Implement M3 with a pure-Python BM25 sparse index and TF-IDF dense-style cosine index over a labeled local synthetic evidence corpus. Fuse rankings with reciprocal rank fusion. Keep retrieval adapter boundaries so a later dense vector store and sentence embeddings can replace the in-process implementation.

## Consequences

- M3 remains offline, reproducible, and deterministic.
- BM25 and TF-IDF use a synthetic corpus because no verified live AWS evidence corpus was supplied.
- Qdrant and production embedding models are deferred rather than simulated.
- Exact SKU, region, freshness, and verification filters remain mandatory before evidence is returned.
