from decimal import Decimal

import pytest
from pydantic import ValidationError

from diligence.domain.schemas import CostLineItem, Units
from diligence.infrastructure.fixtures import (
    gpu_workload,
    regional_dr_workload,
    storage_workload,
)
from diligence.infrastructure.sqlite_store import SQLiteStore
from diligence.safety.policy import PolicyViolation, authorize_tool


def test_three_m1_synthetic_workloads_are_available():
    workloads = (storage_workload(), gpu_workload(), regional_dr_workload())
    assert {workload.workload_id for workload in workloads} == {
        "storage-aws-migration",
        "gpu-inference",
        "regional-dr-conflict",
    }


def test_storage_fixture_contract_values():
    workload = storage_workload()
    assert workload.iops.value == Decimal("6000")
    assert workload.throughput_mib_s.value == Decimal("250")


def test_invalid_units_are_rejected():
    workload = storage_workload()
    bad_data = workload.model_dump()
    bad_data["iops"] = {"value": "6000", "unit": "ms"}
    from diligence.domain.schemas import WorkloadRequirements

    with pytest.raises(ValidationError):
        WorkloadRequirements.model_validate(bad_data)


def test_negative_cost_rate_is_rejected():
    with pytest.raises(ValidationError):
        CostLineItem(
            category="storage",
            amount=Decimal("-0.08"),
            currency=Units.USD,
            billing_period="monthly",
            region="us-east-1",
            effective_date="2026-01-01",
            rate_source="synthetic fixture",
        )


def test_missing_hard_constraints_are_rejected():
    from diligence.domain.schemas import WorkloadRequirements

    data = storage_workload().model_dump()
    data["hard_constraints"] = []
    with pytest.raises(ValidationError):
        WorkloadRequirements.model_validate(data)


def test_unapproved_write_tool_is_rejected():
    with pytest.raises(PolicyViolation):
        authorize_tool("shell", "write")


def test_sqlite_state_round_trip(tmp_path):
    from diligence.infrastructure.fixtures import initial_state

    store = SQLiteStore(tmp_path / "diligence.sqlite3")
    state = initial_state("storage")
    store.save_state(state)
    loaded = store.load_state(state.case_id)
    assert loaded == state


def test_evidence_store_round_trip(tmp_path):
    from datetime import date

    from diligence.domain.schemas import EvidenceRecord, EvidenceTier, VerificationStatus

    store = SQLiteStore(tmp_path / "diligence.sqlite3")
    evidence = EvidenceRecord(
        evidence_id="ev-synthetic-1",
        source_url="synthetic://m1",
        title="Synthetic storage evidence",
        section="Fixture",
        excerpt="Synthetic fixture only; no external evidence claim.",
        tier=EvidenceTier.TIER_3,
        provider="Synthetic",
        sku="N/A",
        region="us-east-1",
        publication_date=date(2026, 1, 1),
        retrieval_date=date(2026, 1, 1),
        version="1",
        benchmark_conditions={"synthetic": True},
        content_hash="sha256-synthetic",
        verification_status=VerificationStatus.PENDING,
    )
    store.save_evidence(evidence)
    assert store.get_evidence(evidence.evidence_id) == evidence
