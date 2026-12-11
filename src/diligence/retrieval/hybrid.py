from __future__ import annotations

from collections import Counter
from datetime import date
from math import log, sqrt
from typing import Iterable, Mapping


_HYBRID_RRF_K = 60


def _tokens(text: str) -> list[str]:
    return [token for token in "".join(
        character.lower() if character.isalnum() else " "
        for character in text
    ).split() if token]


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.documents: list[Mapping[str, object]] = []
        self.term_counts: list[Counter[str]] = []
        self.document_lengths: list[int] = []
        self.average_length = 0.0

    def add_documents(self, documents: Iterable[Mapping[str, object]]) -> None:
        for document in documents:
            terms = _tokens(str(document["excerpt"]))
            self.documents.append(document)
            self.term_counts.append(Counter(terms))
            self.document_lengths.append(len(terms))
        self.average_length = (
            sum(self.document_lengths) / len(self.document_lengths)
            if self.document_lengths
            else 0.0
        )

    def search(self, query: str, limit: int = 5) -> list[tuple[str, float]]:
        query_terms = _tokens(query)
        document_frequency: Counter[str] = Counter()
        for counts in self.term_counts:
            document_frequency.update(counts.keys())

        scores: list[tuple[int, float]] = []
        total = len(self.documents)
        for index, counts in enumerate(self.term_counts):
            score = 0.0
            length = self.document_lengths[index]
            for term in query_terms:
                frequency = counts[term]
                if not frequency:
                    continue
                frequency_adjusted = (
                    log((total - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5) + 1)
                )
                denominator = frequency + self.k1 * (
                    1 - self.b + self.b * length / max(self.average_length, 1)
                )
                score += frequency_adjusted * frequency * (self.k1 + 1) / denominator
            if score:
                scores.append((index, score))

        scores.sort(key=lambda item: (-item[1], str(self.documents[item[0]]["evidence_id"])))
        return [
            (str(self.documents[index]["evidence_id"]), score)
            for index, score in scores[:limit]
        ]


class TfidfDenseIndex:
    def __init__(self) -> None:
        self.documents: list[Mapping[str, object]] = []
        self.vectors: list[dict[str, float]] = []

    def add_documents(self, documents: Iterable[Mapping[str, object]]) -> None:
        documents = list(documents)
        self.documents.extend(documents)
        document_frequency: Counter[str] = Counter()
        term_documents: list[Counter[str]] = []
        for document in documents:
            terms = Counter(_tokens(str(document["excerpt"])))
            term_documents.append(terms)
            document_frequency.update(terms.keys())

        total = len(documents)
        for terms in term_documents:
            vector: dict[str, float] = {}
            for term, frequency in terms.items():
                inverse_frequency = log((total + 1) / (document_frequency[term] + 1)) + 1
                vector[term] = frequency * inverse_frequency
            norm = sqrt(sum(value * value for value in vector.values()))
            self.vectors.append(
                {term: value / norm for term, value in vector.items()} if norm else {}
            )

    def search(self, query: str, limit: int = 5) -> list[tuple[str, float]]:
        query_terms = Counter(_tokens(query))
        if not query_terms:
            return []

        document_frequency: Counter[str] = Counter()
        for document in self.documents:
            document_frequency.update(set(_tokens(str(document["excerpt"]))))

        query_vector: dict[str, float] = {}
        total = len(self.documents)
        for term, frequency in query_terms.items():
            inverse_frequency = log((total + 1) / (document_frequency[term] + 1)) + 1
            query_vector[term] = frequency * inverse_frequency
        query_norm = sqrt(sum(value * value for value in query_vector.values()))
        if query_norm:
            query_vector = {term: value / query_norm for term, value in query_vector.items()}

        scores: list[tuple[int, float]] = []
        for index, vector in enumerate(self.vectors):
            score = sum(query_vector.get(term, 0.0) * value for term, value in vector.items())
            if score:
                scores.append((index, score))
        scores.sort(key=lambda item: (-item[1], str(self.documents[item[0]]["evidence_id"])))
        return [
            (str(self.documents[index]["evidence_id"]), score)
            for index, score in scores[:limit]
        ]


class RetrievedEvidence:
    def __init__(
        self,
        evidence_id: str,
        provider: str,
        sku: str,
        region: str,
        effective_date: date,
        tier: str,
        excerpt: str,
        source_url: str,
        verification_status: str,
        rrf_score: float,
    ) -> None:
        self.evidence_id = evidence_id
        self.provider = provider
        self.sku = sku
        self.region = region
        self.effective_date = effective_date
        self.tier = tier
        self.excerpt = excerpt
        self.source_url = source_url
        self.verification_status = verification_status
        self.rrf_score = rrf_score


class HybridRetriever:
    def __init__(self, bm25: BM25Index, dense: TfidfDenseIndex) -> None:
        self.bm25 = bm25
        self.dense = dense
        self.documents: dict[str, Mapping[str, object]] = {}

    def add_documents(self, documents: Iterable[Mapping[str, object]]) -> None:
        documents = list(documents)
        self.documents = {
            str(document["evidence_id"]): document
            for document in documents
        }
        self.bm25.add_documents(documents)
        self.dense.add_documents(documents)

    def search(
        self,
        query: str,
        sku: str | None = None,
        region: str | None = None,
        freshness_cutoff: date | None = None,
        dense_limit: int = 5,
        bm25_limit: int = 5,
        final_limit: int = 5,
    ) -> list[RetrievedEvidence]:
        dense_hits = self.dense.search(query, dense_limit)
        bm25_hits = self.bm25.search(query, bm25_limit)

        rrf: dict[str, float] = {}
        for rank, (evidence_id, _) in enumerate(dense_hits, start=1):
            rrf[evidence_id] = rrf.get(evidence_id, 0.0) + 1.0 / (_HYBRID_RRF_K + rank)
        for rank, (evidence_id, _) in enumerate(bm25_hits, start=1):
            rrf[evidence_id] = rrf.get(evidence_id, 0.0) + 1.0 / (_HYBRID_RRF_K + rank)

        results: list[RetrievedEvidence] = []
        for evidence_id, score in sorted(rrf.items(), key=lambda item: (-item[1], item[0])):
            document = self.documents[evidence_id]
            if sku and str(document["sku"]) != sku:
                continue
            if region and str(document["region"]) != region:
                continue
            effective_date = date.fromisoformat(str(document["effective_date"]))
            if freshness_cutoff and effective_date < freshness_cutoff:
                continue
            if str(document["verification_status"]) != "verified":
                continue
            results.append(
                RetrievedEvidence(
                    evidence_id=evidence_id,
                    provider=str(document["provider"]),
                    sku=str(document["sku"]),
                    region=str(document["region"]),
                    effective_date=effective_date,
                    tier=str(document["tier"]),
                    excerpt=str(document["excerpt"]),
                    source_url=str(document["source_url"]),
                    verification_status=str(document["verification_status"]),
                    rrf_score=score,
                )
            )
            if len(results) >= final_limit:
                break
        return results
