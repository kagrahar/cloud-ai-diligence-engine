"""Entry point that wires the R2 search to the price snapshot and evidence corpus on disk."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

from diligence.domain.architecture import ArchitectureCandidate
from diligence.domain.schemas import WorkloadRequirements
from diligence.orchestration.tot import SearchContext, SearchLimits, SearchResult, TreeOfThoughtSearch
from diligence.retrieval.checkpoint31 import load_evidence_chunks
from diligence.tools.architecture_tco import CostAssumptions
from diligence.tools.constraints import evidence_requests
from diligence.tools.pricing import RateCard

DEFAULT_PRICING = "data/pricing/aws-public-price-snapshot.json"
DEFAULT_CORPUS = "data/evidence/checkpoint31/aws-gp3-evidence.json"


def load_rate_card(path: str | Path = DEFAULT_PRICING) -> RateCard:
    return RateCard(json.loads(Path(path).read_text(encoding="utf-8")))


def run_architecture_search(requirements: WorkloadRequirements, *, pricing_path: str | Path = DEFAULT_PRICING,
                            corpus_path: str | Path = DEFAULT_CORPUS,
                            assumptions: CostAssumptions | None = None,
                            limits: SearchLimits | None = None) -> tuple[SearchResult, SearchContext]:
    context = SearchContext(
        requirements=requirements,
        rate_card=load_rate_card(pricing_path),
        evidence=tuple(load_evidence_chunks(corpus_path)),
        assumptions=assumptions or CostAssumptions(),
    )
    return TreeOfThoughtSearch(context, limits).run(), context


def candidate_summary(candidate: ArchitectureCandidate) -> dict:
    tco = candidate.tco
    return {
        "candidate_id": candidate.candidate_id,
        "profile": candidate.objective_profile,
        "status": candidate.status,
        "weighted_score": str(candidate.weighted_score),
        "scores": {key: str(value) for key, value in candidate.scores.items()},
        "configuration": (f"{candidate.region} {candidate.compute.instance_count} x "
                          f"{candidate.compute.spec.instance_type} ({candidate.compute.purchase_option}); "
                          f"{candidate.storage.volume_count} x {candidate.storage.volume_type} "
                          f"{candidate.storage.size_gib_per_volume} GiB / {candidate.storage.provisioned_iops_per_volume} IOPS"
                          + (f" / {candidate.storage.provisioned_throughput_mib_s_per_volume} MiB/s"
                             if candidate.storage.provisioned_throughput_mib_s_per_volume is not None else "")
                          + f"; {candidate.resilience.pattern}"
                          + (f" -> {candidate.resilience.dr_region}" if candidate.resilience.dr_region else "")),
        "monthly_run_rate_known_usd": str(tco.monthly_run_rate_known_usd),
        "month_one_cash_known_usd": str(tco.month_one_cash_known_usd),
        "upfront_commitment_usd": str(tco.upfront_commitment_usd),
        "commitment_dependency": candidate.commitment_dependency,
        "run_rate_unknown_items": list(tco.run_rate_unknown_items),
        "tco_known_usd": {str(term.term_months): str(term.known_total_usd) for term in tco.terms},
        "tco_amortized_known_usd": {str(term.term_months): str(term.amortized_known_total_usd) for term in tco.terms},
        "committed_beyond_term_usd": {str(term.term_months): str(term.committed_beyond_term_usd) for term in tco.terms},
        "unknown_cost_items": list(tco.terms[0].unknown_items) if tco.terms else [],
        "pricing_bases": list(tco.pricing_bases),
        "failed_constraints": [c.constraint for c in candidate.constraints if c.status == "fail"],
        "unknown_constraints": [c.constraint for c in candidate.constraints if c.status == "unknown"],
        "evidence_requests": list(evidence_requests(candidate.constraints)),
        "evidence_ids": list(candidate.evidence_ids),
    }


def search_report(result: SearchResult) -> dict:
    return {
        "status": result.status,
        "stop_reason": result.stop_reason,
        "counters": result.counters,
        "tco_reference_usd": None if result.tco_reference_usd is None else str(result.tco_reference_usd),
        "best_by_profile": {profile: (None if c is None else candidate_summary(c))
                            for profile, c in result.best_by_profile.items()},
        "profiles_without_feasible": list(result.profiles_without_feasible),
        "open_issues": list(result.open_issues),
        "ranking": [c.candidate_id for c in result.ranking],
        "pareto_front": list(result.pareto_front),
        "dominated_by": {key: list(value) for key, value in result.dominated_by.items()},
        "single_path_baseline": result.baseline,
        "trace": list(result.trace),
        "candidates": [c.model_dump(mode="json") for c in result.candidates],
    }


def parse_percent(value: str | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value) / 100
