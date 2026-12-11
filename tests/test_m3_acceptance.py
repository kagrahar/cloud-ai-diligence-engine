from datetime import date

from diligence.retrieval.hybrid import BM25Index, HybridRetriever, TfidfDenseIndex


def synthetic_corpus():
    return [
        {
            "evidence_id": "ev-gp3-synthetic",
            "provider": "Synthetic AWS-style corpus",
            "sku": "gp3",
            "region": "us-east-1",
            "effective_date": "2026-01-01",
            "tier": "tier-1",
            "excerpt": "Synthetic gp3 baseline: 3000 IOPS and 125 MiB/s per volume.",
            "source_url": "synthetic://gp3-baseline",
            "verification_status": "verified",
        },
        {
            "evidence_id": "ev-io2-synthetic",
            "provider": "Synthetic AWS-style corpus",
            "sku": "io2",
            "region": "us-east-1",
            "effective_date": "2026-01-01",
            "tier": "tier-1",
            "excerpt": "Synthetic io2 provisioned IOPS benchmark for storage comparison.",
            "source_url": "synthetic://io2-baseline",
            "verification_status": "verified",
        },
        {
            "evidence_id": "ev-gp3-old-synthetic",
            "provider": "Synthetic stale corpus",
            "sku": "gp3",
            "region": "us-east-1",
            "effective_date": "2024-01-01",
            "tier": "tier-1",
            "excerpt": "Synthetic old gp3 limits and pricing snapshot.",
            "source_url": "synthetic://gp3-old",
            "verification_status": "verified",
        },
    ]


def test_hybrid_retrieval_returns_relevant_gp3_excerpt():
    retriever = HybridRetriever(BM25Index(), TfidfDenseIndex())
    retriever.add_documents(synthetic_corpus())
    results = retriever.search("gp3 baseline IOPS throughput", sku="gp3", region="us-east-1")

    assert results
    assert results[0].evidence_id == "ev-gp3-synthetic"
    assert results[0].source_url == "synthetic://gp3-baseline"


def test_wrong_sku_is_rejected():
    retriever = HybridRetriever(BM25Index(), TfidfDenseIndex())
    retriever.add_documents(synthetic_corpus())
    results = retriever.search("gp3 baseline", sku="gp3", region="us-east-1")

    assert all(result.sku == "gp3" for result in results)
    assert all(result.evidence_id != "ev-io2-synthetic" for result in results)


def test_stale_evidence_is_rejected_for_current_request():
    retriever = HybridRetriever(BM25Index(), TfidfDenseIndex())
    retriever.add_documents(synthetic_corpus())
    results = retriever.search(
        "gp3 limits",
        sku="gp3",
        region="us-east-1",
        freshness_cutoff=date(2026, 1, 1),
    )

    assert all(result.effective_date >= date(2026, 1, 1) for result in results)


def test_conflicting_claims_escalate():
    from diligence.retrieval.arbitration import arbitrate_conflicts

    result = arbitrate_conflicts(
        [("ev-gp3-synthetic", 3000, "IOPS"), ("ev-gp3-old-synthetic", 16000, "IOPS")]
    )
    assert result.status == "escalate"
    assert result.conflict_ids == ("ev-gp3-synthetic", "ev-gp3-old-synthetic")


def test_missing_evidence_escalates():
    from diligence.retrieval.arbitration import arbitrate_missing

    result = arbitrate_missing([], material_claim="gp3 regional throughput")
    assert result.status == "escalate"
    assert "gp3 regional throughput" in result.reason
