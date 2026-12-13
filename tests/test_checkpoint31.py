from pathlib import Path

import pytest

from diligence.retrieval.checkpoint31 import (
    Checkpoint31Retriever,
    chunk_narrative,
    refresh_authoritative_sources,
)


CORPUS = Path("data/evidence/checkpoint31/aws-gp3-evidence.json")


@pytest.fixture(scope="module")
def retriever():
    return Checkpoint31Retriever(CORPUS)


def test_authoritative_gp3_passage_is_retrieved(retriever):
    trace = retriever.assess(
        "What gp3 IOPS and throughput are included in baseline storage?",
        retrieval_enabled=True,
    )
    assert trace.response_status == "conditional"
    assert trace.additional_iops == 3000
    assert trace.additional_throughput == 125


def test_retrieval_disabled_abstains(retriever):
    trace = retriever.assess("gp3 baseline 6000 IOPS 250 MiB/s", retrieval_enabled=False)
    assert trace.response_status == "human_review"
    assert trace.additional_iops is None


def test_evidence_removal_abstains(retriever):
    trace = retriever.assess(
        "gp3 baseline IOPS throughput",
        retrieval_enabled=True,
        evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1"),
    )
    assert trace.response_status == "human_review"


def test_wrong_storage_class_is_rejected(retriever):
    gp2_ranked = retriever.search("gp2 throughput volume baseline", sku="gp3")
    io2_ranked = retriever.search("io2 provisioned IOPS throughput", sku="gp3")
    gp2 = [item for item in gp2_ranked if item.chunk.sku == "gp2"]
    io2 = [item for item in io2_ranked if item.chunk.sku == "io2"]
    assert gp2
    assert io2
    assert all(item.accepted is False for item in gp2 + io2)


def test_tier3_vendor_claim_is_rejected(retriever):
    ranked = retriever.search("6,000 IOPS 250 MiB/s included gp3 baseline", sku="gp3")
    vendor = [item for item in ranked if item.chunk.source_type == "synthetic_vendor_claim"]
    assert vendor
    assert all(item.accepted is False for item in vendor)


def test_paraphrased_query_retrieves_gp3_baseline(retriever):
    ranked = retriever.search(
        "What disk operation capacity and data transfer rate are included without provisioning additional storage performance?",
        sku="gp3",
    )
    assert ranked
    gp3_iops = next((item for item in ranked if item.chunk.chunk_id == "aws-gp3-iops-1"), None)
    assert gp3_iops is not None


def test_missing_authoritative_passage_escalates(retriever):
    trace = retriever.assess(
        "gp3 baseline",
        retrieval_enabled=True,
        evidence_removed=("aws-gp3-iops-1", "aws-gp3-throughput-1", "aws-gp3-migration-cost-1"),
    )
    assert trace.response_status == "human_review"


def test_chunker_supports_heading_context_and_overlap():
    text = " ".join([f"word{i}" for i in range(500)])
    chunks = chunk_narrative(text, "gp3 performance", target_tokens=400, overlap_tokens=50)
    assert len(chunks) == 2
    assert all(chunk.startswith("gp3 performance:") for chunk in chunks)


def test_passed_passages_have_integral_citations(retriever):
    trace = retriever.assess("gp3 baseline 3000 IOPS 125 MiB/s", retrieval_enabled=True)
    assert trace.passed_chunks
    for chunk in trace.passed_chunks:
        assert chunk.source_url.startswith("https://docs.aws.amazon.com/")
        assert len(chunk.content_hash) == 64


def test_recall_at_k_labeled_gp3_queries(retriever):
    labeled = (
        ("gp3 3000 IOPS baseline", "aws-gp3-iops-1"),
        ("gp3 125 MiB/s throughput baseline", "aws-gp3-throughput-1"),
        ("gp3 volume can be 64 TiB", "aws-gp3-limits-1"),
    )
    hits = 0
    for query, relevant_id in labeled:
        ranked = retriever.search(query, sku="gp3", final_limit=5)
        if any(item.chunk.chunk_id == relevant_id and item.accepted for item in ranked):
            hits += 1
    recall_at_5 = hits / len(labeled)
    assert recall_at_5 == 1.0


@pytest.mark.integration
def test_allowlisted_aws_sources_refresh(tmp_path):
    result = refresh_authoritative_sources(tmp_path)
    assert all(result["verified"].values())
