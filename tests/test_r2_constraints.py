"""R2 evidence-derived limits, sizing and hard-constraint evaluation."""

from dataclasses import replace
from decimal import Decimal

from diligence.domain.schemas import MeasuredValue, Units
from diligence.orchestration.tot import ConfigSpec, SearchContext, evaluate_spec
from diligence.tools.architecture_sizing import instance_count_for, layout_storage
from diligence.tools.constraints import jurisdiction, required_jurisdictions
from diligence.tools.volume_limits import derive_volume_limits
from r2_helpers import evidence, synthetic_rate_card, workload

D = Decimal


def _evaluate(spec, **overrides):
    context = SearchContext(workload(**overrides), synthetic_rate_card(), evidence())
    return evaluate_spec(spec, context, "c-1", None, 1)


def _result(candidate, name_fragment):
    return next(c for c in candidate.constraints if name_fragment in c.constraint)


def test_gp3_limits_come_from_authoritative_passages_only():
    limits = derive_volume_limits(evidence(), "gp3")
    assert (limits.max_iops.value, limits.max_iops.evidence_id) == (D("80000"), "aws-gp3-iops-1")
    assert limits.max_throughput_mib_s.value == D("2000")
    assert limits.iops_per_gib.value == D("500")
    assert limits.throughput_mib_s_per_iops.value == D("0.25")
    assert (limits.min_size_gib.value, limits.max_size_gib.value) == (D("1"), D("65536"))  # 1 GiB .. 64 TiB
    assert limits.baseline_iops.value == D("3000")
    assert "vendor-gp3-untrue-1" not in limits.evidence_ids()


def test_missing_passage_leaves_limit_unknown_instead_of_assumed():
    chunks = tuple(chunk for chunk in evidence() if chunk.chunk_id != "aws-gp3-limits-1")
    limits = derive_volume_limits(chunks, "gp3")
    assert limits.max_size_gib is None and limits.min_size_gib is None
    candidate = SearchContext(workload(), synthetic_rate_card(), chunks)
    result = evaluate_spec(ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1")),
                           candidate, "c-1", None, 1)
    assert _result(result, "volume size <= maximum").status == "unknown"


def test_io2_limits_not_in_corpus_are_unknown():
    limits = derive_volume_limits(evidence(), "io2")
    assert limits.max_iops.value == D("256000")
    assert limits.iops_per_gib is None and limits.max_size_gib is None
    candidate = _evaluate(ConfigSpec("performance", "us-east-1", "c6i.8xlarge", volume_type="io2",
                                     snapshot_interval_hours=D("1")))
    assert _result(candidate, "io2 IOPS <= IOPS-per-GiB").status == "unknown"
    assert candidate.status != "feasible"


def test_large_volume_is_striped_within_evidenced_limits():
    limits = derive_volume_limits(evidence(), "gp3")
    req = workload(storage_gib=MeasuredValue(value=D("100000"), unit=Units.GIB),
                   iops=MeasuredValue(value=D("120000"), unit=Units.IOPS))
    layout = layout_storage("gp3", req, limits)
    # size needs 2 volumes (64 TiB max), IOPS needs 2 volumes (80,000 max)
    assert layout.config.volume_count == 2
    assert layout.config.size_gib_per_volume == 50000
    assert layout.config.provisioned_iops_per_volume == 60000


def test_throughput_ratio_raises_iops_when_needed():
    limits = derive_volume_limits(evidence(), "gp3")
    req = workload(iops=MeasuredValue(value=D("3000"), unit=Units.IOPS),
                   throughput_mib_s=MeasuredValue(value=D("1000"), unit=Units.MIB_PER_SECOND))
    layout = layout_storage("gp3", req, limits)
    assert layout.config.provisioned_iops_per_volume == 4000  # 1000 MiB/s / 0.25 MiB/s per IOPS


def test_gpu_vram_is_checked_per_gpu():
    card = synthetic_rate_card()
    req = workload(gpu_count=2, gpu_vram_gib=MeasuredValue(value=D("48"), unit=Units.GIB),
                   cpu_vcpu=MeasuredValue(value=D("32"), unit=Units.VCPU),
                   ram_gib=MeasuredValue(value=D("128"), unit=Units.GIB))
    specs = {spec.instance_type: spec for spec in card.instance_specs("us-east-1")}
    assert instance_count_for(specs["g6e.12xlarge"], req) == 1
    assert instance_count_for(specs["g5.12xlarge"], req) is None  # 24 GiB per GPU
    assert instance_count_for(specs["m6i.4xlarge"], req) is None  # non-GPU instance
    assert instance_count_for(specs["g6e.12xlarge"], workload()) is None  # GPU never chosen for non-GPU work


def test_residency_and_region_checks():
    assert jurisdiction("eu-west-1") == "EU" and jurisdiction("ap-south-1") is None
    assert required_jurisdictions(workload(hard_constraints=("EU data residency",), data_sovereignty=("EU", "US"))) \
        == frozenset({"EU"})
    spec = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1"))
    us = _evaluate(spec, allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=(),
                   hard_constraints=("EU data residency",))
    assert _result(us, "EU data residency").status == "fail"
    assert us.status == "infeasible"
    eu = _evaluate(replace(spec, region="eu-west-1"), allowed_regions=("us-east-1", "eu-west-1"),
                   data_sovereignty=(), hard_constraints=("EU data residency",))
    assert _result(eu, "EU data residency").status == "pass"
    cross = _evaluate(replace(spec, region="eu-west-1", pattern="multi_az_cross_region_backup", dr_region="us-east-1"),
                      allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=(),
                      hard_constraints=("EU data residency",))
    assert _result(cross, "EU data residency").status == "fail"  # snapshot copies leave the EU
    outside = _evaluate(spec, allowed_regions=("eu-west-1",), data_sovereignty=(), hard_constraints=("RPO <= 1 hour",))
    assert _result(outside, "region us-east-1 in allowed regions").status == "fail"


def test_unverifiable_constraints_are_unknown_never_pass():
    candidate = _evaluate(ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1")),
                          hard_constraints=("US data residency", "US continuity control", "latency <= 20 ms",
                                            "RPO <= 1 hour"))
    assert _result(candidate, "US continuity control").status == "unknown"
    assert _result(candidate, "latency <= 20 ms").status == "unknown"
    assert _result(candidate, "availability").status == "unknown"
    assert _result(candidate, "RTO").status == "unknown"
    assert _result(candidate, "RPO <= 1 hour").status == "pass"  # snapshot interval 1 h is a design property
    assert _result(candidate, "instance_ebs_throughput").status == "unknown"  # 'Up to' bandwidth only
    assert candidate.scores == {}  # unscored until the search fixes the TCO reference


def test_rpo_fails_when_snapshot_interval_exceeds_requirement():
    candidate = _evaluate(ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("4")))
    assert _result(candidate, "RPO <= 1 hour").status == "fail"


def test_budget_pass_fail_and_unknown():
    spec = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1"))
    over = _evaluate(spec)  # known run-rate 2195.05 > 1500
    assert _result(over, "monthly budget").status == "fail"
    unknown = _evaluate(spec, budget_usd=D("5000"))  # under budget, but incremental snapshots unknown
    assert _result(unknown, "monthly budget").status == "unknown"
    context = SearchContext(workload(budget_usd=D("5000")), synthetic_rate_card(), evidence())
    from diligence.tools.architecture_tco import CostAssumptions
    context.assumptions = CostAssumptions(daily_change_fraction=D("0.01"))
    known = evaluate_spec(spec, context, "c-1", None, 1)
    assert _result(known, "monthly budget").status == "pass"
    no_budget = _evaluate(spec, budget_usd=None)
    assert not any("budget" in c.constraint for c in no_budget.constraints)


def test_status_comes_from_constraints_only():
    spec = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1"))
    first = SearchContext(workload(budget_usd=D("5000")), synthetic_rate_card(), evidence())
    a = evaluate_spec(spec, first, "cost-1", None, 1)
    b = evaluate_spec(spec, first, "cost-1.3.3", "cost-1.3", 3)
    assert a.status == b.status == "conditional"
    assert a.tco == b.tco and a.constraints == b.constraints
