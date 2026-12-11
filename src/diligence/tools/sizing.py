from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING


@dataclass(frozen=True)
class GP3CapacitySizing:
    baseline_iops: Decimal
    required_iops: Decimal
    additional_iops: Decimal
    baseline_throughput_mib_s: Decimal
    required_throughput_mib_s: Decimal
    additional_throughput_mib_s: Decimal


def _ceil(value: Decimal) -> Decimal:
    return value.to_integral_value(rounding=ROUND_CEILING)


def gp3_capacity_sizing(
    required_iops: int | Decimal,
    required_mib_s: int | Decimal,
    baseline_iops: int | Decimal = 3000,
    baseline_throughput_mib_s: int | Decimal = 125,
) -> GP3CapacitySizing:
    required_iops_decimal = Decimal(str(required_iops))
    required_throughput = Decimal(str(required_mib_s))
    baseline_iops_decimal = Decimal(str(baseline_iops))
    baseline_throughput = Decimal(str(baseline_throughput_mib_s))

    if required_iops_decimal < 0 or required_throughput < 0:
        raise ValueError("Storage requirements must be non-negative")

    additional_iops = _ceil(max(Decimal("0"), required_iops_decimal - baseline_iops_decimal))
    additional_throughput = _ceil(
        max(Decimal("0"), required_throughput - baseline_throughput)
    )
    return GP3CapacitySizing(
        baseline_iops=baseline_iops_decimal,
        required_iops=required_iops_decimal,
        additional_iops=additional_iops,
        baseline_throughput_mib_s=baseline_throughput,
        required_throughput_mib_s=required_throughput,
        additional_throughput_mib_s=additional_throughput,
    )
