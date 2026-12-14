"""R2 rate card and candidate TCO, checked against hand-computed references.

Every expected number below is worked out by hand from the SYNTHETIC test snapshot in
r2_helpers.py (not by calling the implementation), so the tests check the arithmetic and the
accounting boundaries independently.
"""

from decimal import Decimal
import json
from pathlib import Path

import pytest

from diligence.orchestration.tot import ConfigSpec, SearchContext, evaluate_spec
from diligence.tools.architecture_tco import CostAssumptions
from diligence.tools.pricing import RateCard, tiered_cost
from r2_helpers import SYNTHETIC_LABEL, evidence, synthetic_rate_card, synthetic_snapshot, workload

D = Decimal


def _candidate(spec: ConfigSpec, assumptions: CostAssumptions | None = None, **workload_overrides):
    context = SearchContext(workload(**workload_overrides), synthetic_rate_card(), evidence(),
                            assumptions or CostAssumptions())
    candidate = evaluate_spec(spec, context, "test-1", None, 1)
    assert candidate is not None
    return candidate


def _lines(candidate, category):
    return [line for line in candidate.tco.lines if line.category == category]


BASE = ConfigSpec("cost", "us-east-1", "m6i.4xlarge", snapshot_interval_hours=D("1"))


def test_rate_card_rejects_unlabeled_or_unknown_basis():
    snapshot = synthetic_snapshot()
    with pytest.raises(ValueError):
        RateCard(dict(snapshot, basis="guess"))
    with pytest.raises(ValueError):
        RateCard(dict(snapshot, label="test prices"))  # synthetic but not labeled SYNTHETIC
    assert RateCard(snapshot).label == SYNTHETIC_LABEL


def test_rate_card_reads_units_and_skips_multi_az_and_multipath_rows():
    card = synthetic_rate_card()
    assert card.ebs_storage_rate("us-east-1", "gp3").price_usd == D("0.10")  # not the 9.99 MULTI_AZ_1 row
    assert card.ebs_storage_rate("eu-west-1", "gp3").price_usd == D("0.11")  # regional usage prefix "EU-"
    assert card.gp3_throughput_rate("us-east-1").price_usd == D("0.05")  # 51.20 per GiBps-month / 1024
    assert card.inter_region_rate("us-east-1", "eu-west-1").price_usd == D("0.02")  # not the 0.99 multipath row
    assert card.compute_rate("us-east-1", "r6i.4xlarge", "reserved_3yr_no_upfront") is None  # absent -> None
    tiers = card.io2_iops_tiers("us-east-1")
    assert [(t.begin_range, t.end_range, t.price_usd) for t in tiers] == [
        (D("0"), D("32000"), D("0.10")), (D("32000"), D("64000"), D("0.07")), (D("64000"), None, D("0.05"))]
    g6e = next(s for s in card.instance_specs("us-east-1") if s.instance_type == "g6e.12xlarge")
    assert g6e.gpu_memory_gib_per_gpu == D("48")  # 192 GB total / 4 GPUs
    m6i = next(s for s in card.instance_specs("us-east-1") if s.instance_type == "m6i.4xlarge")
    assert m6i.ebs_bandwidth_burst_only is True


def test_tiered_costs_match_hand_calculation():
    card = synthetic_rate_card()
    # 32000 x 0.10 + 32000 x 0.07 + 6000 x 0.05
    assert tiered_cost(D("70000"), card.io2_iops_tiers("us-east-1")) == D("5740.00")
    # 10240 x 0.10 + 40960 x 0.08 + 8800 x 0.06
    assert tiered_cost(D("60000"), card.internet_egress_tiers("us-east-1")) == D("4828.80")


def test_single_az_on_demand_monthly_lines_and_terms():
    candidate = _candidate(BASE)
    tco = candidate.tco
    monthly = {line.description.split(":")[0] if ":" in line.description else line.description: line.monthly_usd
               for line in tco.lines if line.status == "calculated"}
    assert _lines(candidate, "compute")[0].monthly_usd == D("730.00")  # 1 x 1.00 x 730
    assert _lines(candidate, "storage")[0].monthly_usd == D("819.20")  # 8192 x 0.10
    perf = sorted(line.monthly_usd for line in _lines(candidate, "storage_performance"))
    assert perf == [D("6.25"), D("30.00")]  # (250-125) x 0.05 ; (6000-3000) x 0.01
    assert _lines(candidate, "backup")[0].monthly_usd == D("409.60")  # 8192 x 0.05
    assert _lines(candidate, "network")[0].monthly_usd == D("200.00")  # 2000 x 0.10
    assert monthly  # every calculated line carries a monthly amount
    # 730 + 819.20 + 30 + 6.25 + 409.60 + 200
    assert tco.monthly_run_rate_known_usd == D("2195.05")
    assert tco.term(36).known_total_usd == D("79021.80")
    assert tco.term(60).known_total_usd == D("131703.00")


def test_unknown_costs_are_listed_not_zeroed():
    candidate = _candidate(BASE)
    unknown = {line.description: line.reason_unknown for line in candidate.tco.lines if line.status == "unknown"}
    assert "incremental snapshot storage" in unknown  # no change rate supplied
    assert "operations, monitoring and support labour" in unknown
    assert "migration effort and cut-over" in unknown
    assert all(reason for reason in unknown.values())
    assert candidate.tco.run_rate_unknown_items == ("incremental snapshot storage",)
    assert set(candidate.tco.term(36).unknown_items) == set(unknown)
    assert not candidate.tco.complete

    no_egress = _candidate(BASE, network_traffic_gib_per_month=None)
    assert "internet egress" in no_egress.tco.run_rate_unknown_items


def test_change_rate_makes_incremental_backup_calculable():
    candidate = _candidate(BASE, CostAssumptions(daily_change_fraction=D("0.01")))
    incremental = next(l for l in candidate.tco.lines if l.description.startswith("incremental snapshot"))
    assert incremental.monthly_usd == D("28.67")  # 8192 x 0.01 x 7 days x 0.05 = 28.672
    assert candidate.tco.run_rate_unknown_items == ()


def test_reserved_all_upfront_and_no_upfront_commitments():
    all_upfront = _candidate(ConfigSpec("cost", "us-east-1", "m6i.4xlarge", purchase_option="reserved_3yr_all_upfront",
                                        snapshot_interval_hours=D("1")))
    # recurring without compute: 819.20 + 30 + 6.25 + 409.60 + 200 = 1465.05 ; upfront 9000 / 36 = 250
    assert all_upfront.tco.monthly_run_rate_known_usd == D("1715.05")
    assert all_upfront.tco.term(36).known_total_usd == D("61741.80")  # 9000 + 1465.05 x 36
    assert all_upfront.tco.term(60).known_total_usd == D("105903.00")  # 2 x 9000 + 1465.05 x 60
    assert all_upfront.tco.term(60).committed_beyond_term_usd == D("0.00")

    no_upfront = _candidate(ConfigSpec("cost", "us-east-1", "m6i.4xlarge", purchase_option="reserved_3yr_no_upfront",
                                       snapshot_interval_hours=D("1")))
    assert no_upfront.tco.term(60).known_total_usd == D("109803.00")  # (365 + 1465.05) x 60
    assert no_upfront.tco.term(60).committed_beyond_term_usd == D("4380.00")  # 365 x 12 months after the term
    assert no_upfront.tco.term(36).committed_beyond_term_usd == D("0.00")


def test_storage_growth_compounds_yearly_and_raises_billed_size():
    candidate = _candidate(BASE, CostAssumptions(annual_storage_growth=D("0.10")))
    term = candidate.tco.term(36)
    # storage: 12 x 819.20 + 12 x (9011.2 x 0.10) + 12 x (9912.32 x 0.10)
    assert term.by_category_usd["storage"] == D("32538.62")
    # snapshots: 12 x 409.60 + 12 x 450.56 + 12 x 495.616
    assert term.by_category_usd["backup"] == D("16269.31")


def test_multi_az_duplicates_resources_and_prices_replication_when_change_rate_known():
    spec = ConfigSpec("balanced-resilience", "us-east-1", "m6i.4xlarge", pattern="multi_az",
                      snapshot_interval_hours=D("1"))
    unknown = _candidate(spec)
    assert "cross-AZ replication transfer (charged in and out)" in unknown.tco.run_rate_unknown_items
    known = _candidate(spec, CostAssumptions(daily_change_fraction=D("0.01")))
    dr = {line.description: line.monthly_usd for line in _lines(known, "dr")}
    assert dr["second-AZ standby compute: 1 x m6i.4xlarge (on_demand) in us-east-1"] == D("730.00")
    assert dr["second-AZ replica: gp3 storage 1 x 8192 GiB in us-east-1"] == D("819.20")
    # 8192 x 0.01 x 30 days x 2 directions x 0.01
    assert dr["cross-AZ replication transfer (charged in and out)"] == D("49.15")


def test_cross_region_warm_standby_uses_dr_region_rates():
    spec = ConfigSpec("balanced-resilience", "us-east-1", "m6i.4xlarge", pattern="cross_region_warm_standby",
                      dr_region="eu-west-1", standby_fraction=D("0.5"), snapshot_interval_hours=D("1"))
    candidate = _candidate(spec, allowed_regions=("us-east-1", "eu-west-1"), data_sovereignty=(),
                           hard_constraints=("RPO <= 1 hour",))
    dr = {line.description: line for line in _lines(candidate, "dr")}
    assert dr["warm-standby compute: 1 x m6i.4xlarge (on_demand) in eu-west-1"].monthly_usd == D("803.00")  # 1.10 x 730
    assert dr["warm-standby replica in eu-west-1: gp3 storage 1 x 8192 GiB in eu-west-1"].monthly_usd == D("901.12")
    seed = dr["initial full copy us-east-1 -> eu-west-1 (one-time)"]
    assert seed.one_time_usd == D("163.84") and seed.in_run_rate is False  # 8192 x 0.02


def test_io2_layout_and_tiered_iops_cost():
    candidate = _candidate(ConfigSpec("performance", "us-east-1", "c6i.8xlarge", volume_type="io2",
                                      snapshot_interval_hours=D("1")))
    assert candidate.storage.volume_type == "io2"
    perf = _lines(candidate, "storage_performance")
    assert perf[0].monthly_usd == D("600.00")  # 6000 IOPS x 0.10 (first tier)
    assert _lines(candidate, "storage")[0].monthly_usd == D("1638.40")  # 8192 x 0.20


def test_every_calculated_line_cites_rates_from_the_snapshot():
    candidate = _candidate(BASE)
    snapshot_skus = {row["SKU"] for region in synthetic_snapshot()["regions"].values()
                     for rows in region["ec2"]["rows"].values() for row in rows}
    snapshot_skus |= {row["SKU"] for region in synthetic_snapshot()["regions"].values()
                      for row in region["data_transfer"]["rows"]}
    for line in candidate.tco.lines:
        if line.status == "calculated" and line.category != "licensing":
            assert line.rate_ids, line.description
            for rate_id in line.rate_ids:
                assert rate_id.split(":")[2] in snapshot_skus
    assert candidate.tco.pricing_bases == ("synthetic",)
    assert any("SYNTHETIC" in note for note in candidate.pricing_assumptions)


VERIFIED = Path("data/pricing/aws-public-price-snapshot.json")


@pytest.mark.skipif(not VERIFIED.exists(), reason="verified public price snapshot not present")
def test_verified_snapshot_is_labeled_and_used_with_its_basis():
    snapshot = json.loads(VERIFIED.read_text(encoding="utf-8"))
    assert snapshot["basis"] == "verified_public"
    assert "not a quote" in snapshot["label"]
    card = RateCard(snapshot)
    region = card.regions()[0]
    assert card.ebs_storage_rate(region, "gp3").source_url.startswith("https://pricing.us-east-1.amazonaws.com/")
    for section in snapshot["regions"].values():
        assert len(section["ec2"]["sha256"]) == 64
