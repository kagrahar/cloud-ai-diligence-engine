from diligence.retrieval.claim_conflicts import compare_vendor_claim, extract_claim_parameters


def test_synthetic_vendor_conflict_is_structured():
    discrepancies = compare_vendor_claim(
        "All 6,000 IOPS and 250 MiB/s are included in baseline gp3 storage.",
        vendor_evidence_id="synthetic-vendor-gp3",
        vendor_source_url="synthetic://vendor/gp3",
        authoritative_iops=3000,
        authoritative_throughput_mib_s=125,
        authoritative_evidence_id="aws-gp3-iops-1",
        authoritative_source_url="https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html",
    )

    assert len(discrepancies) == 2
    assert discrepancies[0].parameter == "baseline_iops"
    assert discrepancies[0].vendor_value == 6000
    assert discrepancies[0].authoritative_value == 3000


def test_synthetic_agreeing_claim_is_not_a_contradiction():
    discrepancies = compare_vendor_claim(
        "The vendor confirms 3000 IOPS and 125 MiB/s gp3 baseline performance.",
        vendor_evidence_id="synthetic-vendor-agree",
        vendor_source_url="synthetic://vendor/gp3-agree",
        authoritative_iops=3000,
        authoritative_throughput_mib_s=125,
        authoritative_evidence_id="aws-gp3-iops-1",
        authoritative_source_url="https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html",
    )

    assert discrepancies == ()


def test_tier3_claim_is_not_automatically_a_conflict():
    parameters = extract_claim_parameters("Vendor states 3000 IOPS and 125 MiB/s.")
    assert parameters.iops == 3000
    assert parameters.throughput_mib_s == 125
