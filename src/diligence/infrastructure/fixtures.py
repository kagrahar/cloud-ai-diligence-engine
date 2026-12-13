from datetime import date
from decimal import Decimal
from pathlib import Path

from diligence.domain.schemas import AssessmentState, MeasuredValue, Units, WorkloadRequirements


def _value(value: str, unit: Units) -> MeasuredValue:
    return MeasuredValue(value=Decimal(value), unit=unit)


def storage_workload() -> WorkloadRequirements:
    return WorkloadRequirements(
        workload_id="storage-aws-migration",
        allowed_regions=("us-east-1",),
        cpu_vcpu=_value("16", Units.VCPU),
        ram_gib=_value("64", Units.GIB),
        storage_type="gp3",
        storage_gib=_value("8192", Units.GIB),
        iops=_value("6000", Units.IOPS),
        throughput_mib_s=_value("250", Units.MIB_PER_SECOND),
        network_traffic_gib_per_month=_value("2000", Units.GIB),
        latency_ms=_value("20", Units.MS),
        availability_percent=_value("99.9", Units.PERCENT),
        rto_hours=_value("4", Units.HOURS),
        rpo_hours=_value("1", Units.HOURS),
        data_sovereignty=("US",),
        budget_usd=Decimal("1500.00"),
        currency=Units.USD,
        term_months=36,
        hard_constraints=("US data residency", "RTO <= 4 hours", "RPO <= 1 hour"),
        missing_inputs=("approved_evidence_snapshot",),
    )


def gpu_workload() -> WorkloadRequirements:
    return WorkloadRequirements(
        workload_id="gpu-inference",
        allowed_regions=("us-east-1", "us-west-2"),
        cpu_vcpu=_value("32", Units.VCPU),
        ram_gib=_value("128", Units.GIB),
        gpu_count=2,
        gpu_vram_gib=_value("48", Units.GIB),
        storage_gib=_value("2048", Units.GIB),
        iops=_value("20000", Units.IOPS),
        throughput_mib_s=_value("500", Units.MIB_PER_SECOND),
        latency_ms=_value("100", Units.MS),
        availability_percent=_value("99.9", Units.PERCENT),
        rto_hours=_value("2", Units.HOURS),
        rpo_hours=_value("1", Units.HOURS),
        data_sovereignty=("US",),
        budget_usd=Decimal("5000.00"),
        currency=Units.USD,
        term_months=36,
        hard_constraints=("GPU VRAM >= 48 GiB", "latency <= 100 ms"),
    )


def regional_dr_workload() -> WorkloadRequirements:
    return WorkloadRequirements(
        workload_id="regional-dr-conflict",
        allowed_regions=("us-east-1", "eu-west-1"),
        cpu_vcpu=_value("24", Units.VCPU),
        ram_gib=_value("96", Units.GIB),
        storage_gib=_value("4096", Units.GIB),
        iops=_value("10000", Units.IOPS),
        throughput_mib_s=_value("300", Units.MIB_PER_SECOND),
        latency_ms=_value("75", Units.MS),
        availability_percent=_value("99.99", Units.PERCENT),
        rto_hours=_value("1", Units.HOURS),
        rpo_hours=_value("1", Units.HOURS),
        data_sovereignty=("EU", "US"),
        currency=Units.USD,
        term_months=60,
        hard_constraints=("EU data residency", "US continuity control", "RPO <= 1 hour"),
        missing_inputs=("region conflict owner",),
    )


def workload_by_id(workload_id: str) -> WorkloadRequirements:
    workloads = {
        "storage": storage_workload(),
        "gpu": gpu_workload(),
        "regional-dr": regional_dr_workload(),
    }
    try:
        return workloads[workload_id]
    except KeyError as error:
        raise KeyError(f"Unknown workload fixture: {workload_id}") from error


def load_workload_file(path: str | Path) -> WorkloadRequirements:
    """Load a custom or unseen synthetic workload; validated by the domain schema."""
    return WorkloadRequirements.model_validate_json(Path(path).read_text(encoding="utf-8"))


def state_for_requirements(requirements: WorkloadRequirements, case_id: str | None = None) -> AssessmentState:
    return AssessmentState(
        case_id=case_id or f"case-{requirements.workload_id}",
        case_version="m1-v1",
        requirements=requirements,
        plan=("validate requirements",),
        status="draft",
        budget_counters={"tool_calls": 0, "model_tokens": 0},
    )


def initial_state(workload_id: str) -> AssessmentState:
    requirements = workload_by_id(workload_id)
    return AssessmentState(
        case_id=f"case-{requirements.workload_id}",
        case_version="m1-v1",
        requirements=requirements,
        plan=("validate requirements",),
        status="draft",
        budget_counters={"tool_calls": 0, "model_tokens": 0},
    )
