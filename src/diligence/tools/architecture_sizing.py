"""Deterministic sizing of a candidate configuration: instance selection, EBS layout, capacity lines."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math

from diligence.domain.architecture import CapacityLine, InstanceSpec, StorageConfig
from diligence.domain.schemas import WorkloadRequirements
from diligence.tools.pricing import HOURS_PER_MONTH, RateCard
from diligence.tools.volume_limits import VolumeLimits

MBPS_TO_MIB_S = Decimal(1_000_000) / Decimal(8) / Decimal(1_048_576)


@dataclass(frozen=True)
class InstanceChoice:
    spec: InstanceSpec
    count: int
    on_demand_monthly_usd: Decimal

    @property
    def family(self) -> str:
        return self.spec.instance_type.split(".")[0]

    @property
    def sustained_ebs_mib_s(self) -> Decimal | None:
        if self.spec.ebs_bandwidth_mbps is None or self.spec.ebs_bandwidth_burst_only:
            return None
        return self.spec.ebs_bandwidth_mbps * MBPS_TO_MIB_S * self.count


def effective_gpu_memory(requirements: WorkloadRequirements) -> tuple[str, Decimal] | None:
    """(scope applied, GiB each GPU must hold) for a GPU workload.

    per_gpu (default and fallback): every GPU holds gpu_vram_gib. aggregate is applied only when the
    workload states it and confirms the model can be split across GPUs; then each of the gpu_count
    GPUs holds gpu_vram_gib / gpu_count.
    """
    if not requirements.gpu_count:
        return None
    vram = requirements.gpu_vram_gib.value
    if requirements.gpu_memory_scope == "aggregate" and requirements.gpu_model_sharding_supported is True:
        return "aggregate", vram / requirements.gpu_count
    return "per_gpu", vram


def instance_count_for(spec: InstanceSpec, requirements: WorkloadRequirements) -> int | None:
    """Instances of this type needed for the workload, or None if the type cannot host it.

    GPU memory follows effective_gpu_memory(). Non-GPU workloads never select GPU instances.
    """
    needs_gpu = bool(requirements.gpu_count)
    if needs_gpu != (spec.gpu_count > 0):
        return None
    counts = [
        math.ceil(requirements.cpu_vcpu.value / spec.vcpu),
        math.ceil(requirements.ram_gib.value / spec.memory_gib),
    ]
    if needs_gpu:
        _scope, per_gpu = effective_gpu_memory(requirements)
        if spec.gpu_memory_gib_per_gpu is None or spec.gpu_memory_gib_per_gpu < per_gpu:
            return None
        counts.append(math.ceil(Decimal(requirements.gpu_count) / spec.gpu_count))
    return max(1, *counts)


def eligible_instances(rate_card: RateCard, region: str, requirements: WorkloadRequirements,
                       max_instances: int = 1) -> tuple[InstanceChoice, ...]:
    """Instance types (from the price list) that can host the workload, cheapest on-demand first."""
    choices = []
    for spec in rate_card.instance_specs(region):
        count = instance_count_for(spec, requirements)
        if count is None or count > max_instances:
            continue
        rate = rate_card.compute_rate(region, spec.instance_type, "on_demand")
        if rate is None:
            continue
        choices.append(InstanceChoice(spec, count, rate.hourly.price_usd * HOURS_PER_MONTH * count))
    return tuple(sorted(choices, key=lambda choice: (choice.on_demand_monthly_usd, choice.spec.instance_type)))


@dataclass(frozen=True)
class StorageLayout:
    config: StorageConfig
    notes: tuple[str, ...]
    per_volume_throughput_capacity_mib_s: Decimal | None


def layout_storage(volume_type: str, requirements: WorkloadRequirements, limits: VolumeLimits,
                   headroom: Decimal = Decimal("1")) -> StorageLayout:
    """Split the requirement across the fewest volumes allowed by the evidence-derived limits."""
    size = requirements.storage_gib.value
    iops = Decimal(math.ceil(requirements.iops.value * headroom))
    throughput = Decimal(math.ceil(requirements.throughput_mib_s.value * headroom))
    notes: list[str] = []

    divisors = [1]
    if limits.max_size_gib:
        divisors.append(math.ceil(size / limits.max_size_gib.value))
    if limits.max_iops:
        divisors.append(math.ceil(iops / limits.max_iops.value))
    if limits.max_throughput_mib_s:
        divisors.append(math.ceil(throughput / limits.max_throughput_mib_s.value))
    count = max(divisors)
    if count > 1:
        notes.append(f"striped across {count} volumes to stay within evidence-derived per-volume limits")

    per_size = math.ceil(size / count)
    per_iops = math.ceil(iops / count)
    if volume_type == "gp3":
        per_tp = math.ceil(throughput / count)
        if limits.baseline_iops and per_iops < limits.baseline_iops.value:
            per_iops = int(limits.baseline_iops.value)
        if limits.baseline_throughput_mib_s and per_tp < limits.baseline_throughput_mib_s.value:
            per_tp = int(limits.baseline_throughput_mib_s.value)
        if limits.throughput_mib_s_per_iops and per_tp > per_iops * limits.throughput_mib_s_per_iops.value:
            per_iops = math.ceil(per_tp / limits.throughput_mib_s_per_iops.value)
            notes.append("IOPS raised so throughput stays within the evidence-derived MiB/s-per-IOPS ratio")
        if limits.iops_per_gib and per_iops > per_size * limits.iops_per_gib.value:
            per_size = math.ceil(per_iops / limits.iops_per_gib.value)
            notes.append("volume size raised so IOPS stays within the evidence-derived IOPS-per-GiB ratio")
        config = StorageConfig(volume_type="gp3", volume_count=count, size_gib_per_volume=per_size,
                               provisioned_iops_per_volume=per_iops,
                               provisioned_throughput_mib_s_per_volume=per_tp)
        return StorageLayout(config, tuple(notes), Decimal(per_tp))

    # io2: throughput is not provisioned separately; the corpus only states the maximum and the
    # IOPS level at which it is reached. Below that level, throughput capacity is unknown.
    capacity = None
    if limits.max_throughput_mib_s and limits.max_throughput_at_iops and per_iops >= limits.max_throughput_at_iops.value:
        capacity = limits.max_throughput_mib_s.value
    else:
        notes.append("io2 throughput below the evidenced maximum-throughput IOPS level is not evidenced")
    config = StorageConfig(volume_type="io2", volume_count=count, size_gib_per_volume=per_size,
                           provisioned_iops_per_volume=per_iops)
    return StorageLayout(config, tuple(notes), capacity)


def throughput_capacity_per_volume(storage: StorageConfig, limits: VolumeLimits) -> Decimal | None:
    """Per-volume throughput capacity of an existing configuration (same rules as layout_storage)."""
    if storage.volume_type == "gp3":
        value = storage.provisioned_throughput_mib_s_per_volume
        return None if value is None else Decimal(value)
    if (limits.max_throughput_mib_s and limits.max_throughput_at_iops
            and storage.provisioned_iops_per_volume >= limits.max_throughput_at_iops.value):
        return limits.max_throughput_mib_s.value
    return None


def capacity_lines(requirements: WorkloadRequirements, instance: InstanceSpec, instance_count: int,
                   layout: StorageLayout) -> tuple[CapacityLine, ...]:
    storage = layout.config
    lines = [
        CapacityLine(dimension="vcpu", unit="vCPU", required=requirements.cpu_vcpu.value,
                     provisioned=Decimal(instance.vcpu * instance_count)),
        CapacityLine(dimension="memory", unit="GiB", required=requirements.ram_gib.value,
                     provisioned=instance.memory_gib * instance_count),
    ]
    if requirements.gpu_count:
        lines.append(CapacityLine(dimension="gpu_count", unit="GPU", required=Decimal(requirements.gpu_count),
                                  provisioned=Decimal(instance.gpu_count * instance_count)))
        _scope, per_gpu = effective_gpu_memory(requirements)
        lines.append(CapacityLine(dimension="gpu_memory_per_gpu", unit="GiB", required=per_gpu,
                                  provisioned=instance.gpu_memory_gib_per_gpu))
    volume_tp = (None if layout.per_volume_throughput_capacity_mib_s is None
                 else layout.per_volume_throughput_capacity_mib_s * storage.volume_count)
    instance_ebs = None
    if instance.ebs_bandwidth_mbps is not None and not instance.ebs_bandwidth_burst_only:
        instance_ebs = (instance.ebs_bandwidth_mbps * MBPS_TO_MIB_S).quantize(Decimal("0.01"))
    lines.extend([
        CapacityLine(dimension="storage", unit="GiB", required=requirements.storage_gib.value,
                     provisioned=Decimal(storage.total_size_gib)),
        CapacityLine(dimension="volume_iops", unit="IOPS", required=requirements.iops.value,
                     provisioned=Decimal(storage.total_iops)),
        CapacityLine(dimension="volume_throughput", unit="MiB/s", required=requirements.throughput_mib_s.value,
                     provisioned=volume_tp),
        CapacityLine(dimension="instance_ebs_throughput", unit="MiB/s", required=requirements.throughput_mib_s.value,
                     provisioned=instance_ebs),
    ])
    return tuple(lines)
