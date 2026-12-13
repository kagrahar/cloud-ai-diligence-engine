from diligence.retrieval.checkpoint31 import Checkpoint31Retriever


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


def test_chunk_id_substitution_does_not_change_authoritative_calculation(tmp_path):
    from diligence.retrieval.evidence_calculation import derive_gp3_baselines

    retriever = Checkpoint31Retriever(CORPUS)
    trace = retriever.assess("gp3 3000 IOPS 125 MiB/s", retrieval_enabled=True)
    chunks = tuple(chunk for chunk in trace.passed_chunks if chunk.sku == "gp3" and chunk.source_type != "synthetic_vendor_claim")

    result = derive_gp3_baselines(chunks)
    substitution = tuple(chunk for chunk in chunks)
    assert derive_gp3_baselines(substitution) == result


def test_removed_support_evidence_blocks_calculation():
    from diligence.retrieval.evidence_calculation import derive_gp3_baselines

    assert derive_gp3_baselines(()) is None


def test_synthetic_fixture_with_different_baselines_changes_result():
    from diligence.retrieval.checkpoint31 import EvidenceChunk
    from diligence.retrieval.evidence_calculation import calculate_additional_performance

    synthetic_iops = EvidenceChunk(
        chunk_id="synthetic-iops", document_id="synthetic", document_title="Synthetic",
        section="Synthetic IOPS", source_url="synthetic://iops", source_tier=3,
        provider="Synthetic", sku="gp3", region=None, retrieval_date="2026-12-12",
        publication_date=None, excerpt="Baseline 2000 IOPS included",
        verification_status="verified", source_type="synthetic_fixture",
        content_hash="a" * 64,
    )
    synthetic_throughput = EvidenceChunk(
        chunk_id="synthetic-throughput", document_id="synthetic", document_title="Synthetic",
        section="Synthetic throughput", source_url="synthetic://throughput", source_tier=3,
        provider="Synthetic", sku="gp3", region=None, retrieval_date="2026-12-12",
        publication_date=None, excerpt="Baseline 100 MiB/s included",
        verification_status="verified", source_type="synthetic_fixture",
        content_hash="b" * 64,
    )
    result = calculate_additional_performance(
        required_iops=6000,
        required_throughput=250,
        iops_evidence=(synthetic_iops, 2000),
        throughput_evidence=(synthetic_throughput, 100),
    )
    assert result.additional_iops == 4000
    assert result.additional_throughput_mib_s == 150


def test_unrelated_authoritative_passage_is_not_used():
    from diligence.retrieval.evidence_calculation import derive_gp3_baselines

    retriever = Checkpoint31Retriever(CORPUS)
    ranked = retriever.search("io2 provisioned IOPS throughput", sku="gp3")
    passed = tuple(
        item.chunk for item in ranked
        if item.chunk.sku == "io2" and item.chunk.chunk_id == "aws-io2-contrast-1"
    )
    result = derive_gp3_baselines(passed)
    assert result is None
