"""The baseline extractor must derive values from passage text and authority, not from
chunk IDs or expected values (regression test for an answer-key pin)."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path

from diligence.retrieval.checkpoint31 import EvidenceChunk
from diligence.retrieval.evidence_calculation import (
    derive_gp3_baselines,
    gp3_baseline_conflicts,
    missing_gp3_baseline_parameters,
)


CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


def _chunks():
    """Load corpus passages directly (no embedding model needed)."""
    raw = json.loads(Path(CORPUS).read_text(encoding="utf-8"))
    return {
        item["chunk_id"]: EvidenceChunk(
            **{key: item.get(key) for key in (
                "chunk_id", "document_id", "document_title", "section", "source_url", "source_tier",
                "provider", "sku", "region", "retrieval_date", "publication_date", "excerpt",
                "verification_status", "source_type")},
            content_hash=hashlib.sha256(item["excerpt"].encode()).hexdigest(),
        )
        for item in raw
    }


def test_renamed_authoritative_passage_still_yields_baseline():
    chunks = _chunks()
    renamed = (replace(chunks["aws-gp3-iops-1"], chunk_id="renamed-a"),
               replace(chunks["aws-gp3-throughput-1"], chunk_id="renamed-b"))
    result = derive_gp3_baselines(renamed)
    assert result is not None
    assert (result.iops.value, result.iops.evidence_id) == (3000, "renamed-a")
    assert (result.throughput.value, result.throughput.evidence_id) == (125, "renamed-b")


def test_different_stated_value_changes_result():
    chunks = _chunks()
    changed = replace(chunks["aws-gp3-iops-1"], excerpt=chunks["aws-gp3-iops-1"].excerpt.replace("3,000", "4,000"))
    result = derive_gp3_baselines((changed, chunks["aws-gp3-throughput-1"]))
    assert result.iops.value == 4000


def test_non_authoritative_passages_never_establish_baselines():
    chunks = _chunks()
    vendor = chunks["vendor-gp3-untrue-1"]
    unverified = replace(chunks["aws-gp3-iops-1"], verification_status="pending")
    tier2 = replace(chunks["aws-gp3-throughput-1"], source_tier=2)
    assert derive_gp3_baselines((vendor, unverified, tier2)) is None
    assert missing_gp3_baseline_parameters((vendor, unverified, tier2)) == ["baseline_iops", "baseline_throughput"]


def test_maximum_limits_are_not_mistaken_for_baselines():
    chunks = _chunks()
    io2_like = replace(chunks["aws-io2-contrast-1"], sku="gp3")  # no baseline/included language
    assert derive_gp3_baselines((io2_like,)) is None


def test_conflicting_authoritative_values_are_reported():
    chunks = _chunks()
    disagreeing = replace(chunks["aws-gp3-migration-cost-1"],
                          excerpt=chunks["aws-gp3-migration-cost-1"].excerpt.replace("3,000", "4,000"))
    conflicts = gp3_baseline_conflicts((chunks["aws-gp3-iops-1"], disagreeing))
    assert set(conflicts) == {"baseline_iops"}
    assert set(conflicts["baseline_iops"]) == {3000, 4000}
    assert gp3_baseline_conflicts((chunks["aws-gp3-iops-1"], chunks["aws-gp3-migration-cost-1"])) == {}
