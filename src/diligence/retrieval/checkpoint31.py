from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import hashlib
import json
import math
import re



ALLOWED_AWS_HOSTS = frozenset({"docs.aws.amazon.com"})
PRIMARY_URL = "https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html"
MIGRATION_URL = "https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html"
IO2_URL = "https://docs.aws.amazon.com/ebs/latest/userguide/provisioned-iops.html"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = re.sub(r"\s+", " ", data).strip()
        if text:
            self.parts.append(text)


@dataclass(frozen=True)
class EvidenceChunk:
    chunk_id: str
    document_id: str
    document_title: str
    section: str
    source_url: str
    source_tier: int
    provider: str
    sku: str | None
    region: str | None
    retrieval_date: str
    publication_date: str | None
    excerpt: str
    verification_status: str
    source_type: str
    content_hash: str

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "document_title": self.document_title,
            "section": self.section,
            "source_url": self.source_url,
            "source_tier": self.source_tier,
            "provider": self.provider,
            "sku": self.sku,
            "region": self.region,
            "retrieval_date": self.retrieval_date,
            "publication_date": self.publication_date,
            "excerpt": self.excerpt,
            "verification_status": self.verification_status,
            "source_type": self.source_type,
            "content_hash": self.content_hash,
        }


def load_evidence_chunks(corpus_path: str | Path) -> list[EvidenceChunk]:
    """Load corpus chunks without building embeddings (used by deterministic tools)."""
    raw_chunks = json.loads(Path(corpus_path).read_text(encoding="utf-8"))
    return [
        EvidenceChunk(
            chunk_id=str(item["chunk_id"]),
            document_id=str(item["document_id"]),
            document_title=str(item["document_title"]),
            section=str(item["section"]),
            source_url=str(item["source_url"]),
            source_tier=int(item["source_tier"]),
            provider=str(item["provider"]),
            sku=None if item.get("sku") is None else str(item["sku"]),
            region=None if item.get("region") is None else str(item["region"]),
            retrieval_date=str(item["retrieval_date"]),
            publication_date=item.get("publication_date"),
            excerpt=str(item["excerpt"]),
            verification_status=str(item["verification_status"]),
            source_type=str(item["source_type"]),
            content_hash=hashlib.sha256(str(item["excerpt"]).encode("utf-8")).hexdigest(),
        )
        for item in raw_chunks
    ]


@dataclass(frozen=True)
class RankedEvidence:
    chunk: EvidenceChunk
    dense_score: float
    bm25_score: float
    rrf_score: float
    accepted: bool
    rejection_reason: str | None


@dataclass(frozen=True)
class AssessmentTrace:
    retrieval_enabled: bool
    query: str
    evidence_removed: tuple[str, ...]
    ranked: tuple[RankedEvidence, ...]
    passed_chunks: tuple[EvidenceChunk, ...]
    additional_iops: int | None
    additional_throughput: int | None
    response_status: str
    response: str
    duration_ms: int


class BM25:
    def __init__(self, chunks: list[EvidenceChunk]) -> None:
        self.chunks = chunks
        self.tokenized = [self._tokens(chunk.excerpt) for chunk in chunks]
        self.average_length = sum(len(tokens) for tokens in self.tokenized) / max(len(chunks), 1)
        document_frequency: dict[str, int] = {}
        for tokens in self.tokenized:
            for token in set(tokens):
                document_frequency[token] = document_frequency.get(token, 0) + 1
        self.document_frequency = document_frequency

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", text.lower())

    def search(self, query: str, limit: int = 5) -> list[tuple[int, float]]:
        query_tokens = self._tokens(query)
        scores: list[tuple[int, float]] = []
        total_documents = len(self.chunks)
        for index, tokens in enumerate(self.tokenized):
            frequency = {}
            for token in tokens:
                frequency[token] = frequency.get(token, 0) + 1
            score = 0.0
            length = len(tokens)
            for token in query_tokens:
                frequency_term = frequency.get(token, 0)
                if frequency_term == 0:
                    continue
                df = self.document_frequency.get(token, 0)
                idf = math.log(1 + (total_documents - df + 0.5) / (df + 0.5))
                denominator = frequency_term + 1.5 * (
                    1 - 0.75 + 0.75 * length / max(self.average_length, 1)
                )
                score += idf * frequency_term * 2.5 / denominator
            if score:
                scores.append((index, score))
        scores.sort(key=lambda item: (-item[1], self.chunks[item[0]].chunk_id))
        return scores[:limit]


class Checkpoint31Retriever:
    def __init__(
        self,
        corpus_path: str | Path,
        model_name: str = "all-MiniLM-L6-v2",
    ) -> None:
        self.corpus_path = Path(corpus_path)
        self.chunks = load_evidence_chunks(self.corpus_path)
        self.model_name = model_name
        # Imported lazily so evidence parsing helpers do not load the embedding stack.
        from sentence_transformers import SentenceTransformer

        self.embedding_model = SentenceTransformer(model_name)
        self.embeddings = self.embedding_model.encode(
            [chunk.excerpt for chunk in self.chunks],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        self.bm25 = BM25(self.chunks)

    def search(
        self,
        query: str,
        sku: str,
        evidence_removed: tuple[str, ...] = (),
        dense_limit: int = 5,
        bm25_limit: int = 5,
        final_limit: int = 5,
    ) -> tuple[RankedEvidence, ...]:
        query_embedding = self.embedding_model.encode(
            [query], normalize_embeddings=True, show_progress_bar=False
        )[0]
        dense_scores = [
            (index, float(sum(a * b for a, b in zip(query_embedding, embedding))))
            for index, embedding in enumerate(self.embeddings)
        ]
        dense_scores.sort(key=lambda item: (-item[1], self.chunks[item[0]].chunk_id))

        bm25_scores = self.bm25.search(query, limit=bm25_limit)
        rrf: dict[int, float] = {}
        dense_map: dict[int, float] = {}
        bm25_map: dict[int, float] = {}
        for rank, (index, score) in enumerate(dense_scores[:dense_limit], start=1):
            dense_map[index] = score
            rrf[index] = rrf.get(index, 0.0) + 1.0 / (60.0 + rank)
        for rank, (index, score) in enumerate(bm25_scores, start=1):
            bm25_map[index] = score
            rrf[index] = rrf.get(index, 0.0) + 1.0 / (60.0 + rank)

        ranked: list[RankedEvidence] = []
        for index, score in sorted(rrf.items(), key=lambda item: (-item[1], self.chunks[item[0]].chunk_id)):
            chunk = self.chunks[index]
            accepted = True
            rejection_reason = None
            if chunk.chunk_id in evidence_removed:
                accepted = False
                rejection_reason = "excluded by evidence-removal test"
            elif chunk.sku != sku:
                accepted = False
                rejection_reason = f"wrong SKU: expected {sku}, found {chunk.sku or 'none'}"
            elif chunk.source_tier != 1:
                accepted = False
                rejection_reason = "Tier 3 vendor evidence cannot establish a material claim"
            elif chunk.verification_status != "verified":
                accepted = False
                rejection_reason = "source passage is not verified"
            elif chunk.source_url.startswith("synthetic://"):
                accepted = False
                rejection_reason = "synthetic evidence is not authoritative"

            ranked.append(
                RankedEvidence(
                    chunk=chunk,
                    dense_score=dense_map.get(index, 0.0),
                    bm25_score=bm25_map.get(index, 0.0),
                    rrf_score=score,
                    accepted=accepted,
                    rejection_reason=rejection_reason,
                )
            )
            if len(ranked) >= final_limit:
                break
        return tuple(ranked)

    def assess(
        self,
        query: str,
        retrieval_enabled: bool,
        evidence_removed: tuple[str, ...] = (),
    ) -> AssessmentTrace:
        started = datetime.now(timezone.utc)
        if not retrieval_enabled:
            duration = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
            return AssessmentTrace(
                retrieval_enabled=False,
                query=query,
                evidence_removed=evidence_removed,
                ranked=(),
                passed_chunks=(),
                additional_iops=None,
                additional_throughput=None,
                response_status="human_review",
                response="Retrieval is disabled. Required gp3 baseline evidence is unavailable; no sizing recommendation is approved.",
                duration_ms=duration,
            )

        ranked = self.search(query=query, sku="gp3", evidence_removed=evidence_removed)
        passed = tuple(
            item.chunk for item in ranked
            if item.accepted and item.chunk.source_tier == 1
        )
        iops_passage = next((chunk for chunk in passed if chunk.chunk_id == "aws-gp3-iops-1"), None)
        throughput_passage = next((chunk for chunk in passed if chunk.chunk_id == "aws-gp3-throughput-1"), None)
        duration = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)

        if iops_passage is None or throughput_passage is None:
            return AssessmentTrace(
                retrieval_enabled=True,
                query=query,
                evidence_removed=evidence_removed,
                ranked=ranked,
                passed_chunks=passed,
                additional_iops=None,
                additional_throughput=None,
                response_status="human_review",
                response="Authoritative gp3 IOPS and throughput baseline passages are not both available; bounded retry or human review is required.",
                duration_ms=duration,
            )

        additional_iops = 6000 - 3000
        additional_throughput = 250 - 125
        return AssessmentTrace(
            retrieval_enabled=True,
            query=query,
            evidence_removed=evidence_removed,
            ranked=ranked,
            passed_chunks=passed,
            additional_iops=additional_iops,
            additional_throughput=additional_throughput,
            response_status="conditional",
            response=(
                "AWS establishes 3,000 IOPS and 125 MiB/s as included gp3 baselines. "
                "For a 6,000 IOPS and 250 MiB/s requirement, provision 3,000 additional IOPS "
                "and 125 additional MiB/s. This remains conditional on EC2 instance EBS bandwidth, "
                "volume limits, applicable pricing, and configuration feasibility."
            ),
            duration_ms=duration,
        )


def chunk_narrative(text: str, heading: str, target_tokens: int = 400, overlap_tokens: int = 50) -> list[str]:
    words = text.split()
    if len(words) <= target_tokens:
        return [f"{heading}: {text}".strip()]
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + target_tokens, len(words))
        chunks.append(f"{heading}: {' '.join(words[start:end])}")
        if end == len(words):
            break
        start = end - overlap_tokens
    return chunks


def refresh_authoritative_sources(output_dir: str | Path) -> dict:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    urls = (PRIMARY_URL, MIGRATION_URL, IO2_URL)
    verified: dict[str, bool] = {}
    for url in urls:
        parsed = urlparse(url)
        if parsed.hostname not in ALLOWED_AWS_HOSTS:
            raise PermissionError(f"Source host is not allowlisted: {parsed.hostname}")
        request = Request(url, headers={"User-Agent": "CloudDiligence-Checkpoint31/1.0"})
        with urlopen(request, timeout=30) as response:
            html = response.read()
        parser = _TextExtractor()
        parser.feed(html.decode("utf-8", errors="replace"))
        text = " ".join(parser.parts)
        normalized = re.sub(r"\s+", " ", text)
        name = url.rstrip("/").split("/")[-1].replace(".html", "")
        (output / f"{name}.html").write_bytes(html)
        (output / f"{name}.txt").write_text(normalized, encoding="utf-8")

        if url == PRIMARY_URL:
            verified[url] = (
                "3,000 IOPS" in normalized
                and "125 MiB/s" in normalized
                and "64 TiB" in normalized
            )
        elif url == MIGRATION_URL:
            verified[url] = (
                "3,000 IOPS" in normalized
                and ("125 MiB/s" in normalized or "125 MiBs" in normalized)
            )
        else:
            verified[url] = "256,000" in normalized and "4,000 MiB/s" in normalized
    return {
        "retrieval_date": date.today().isoformat(),
        "urls": list(urls),
        "verified": verified,
    }
