"""Financial Analyst (R3): candidate-specific sizing check and multi-term TCO.

Runs once per selected candidate (parallel fan-out in the graph). For each candidate it calculates
the capacity lines and the 36/60-month (plus workload term) TCO from the candidate's own
configuration, the price snapshot and the accepted evidence, and records whether the result matches
the figures the search carried.
"""

from __future__ import annotations

from decimal import Decimal

from diligence.agents.evidence_researcher import accepted_chunks
from diligence.agents.runtime import AgentRuntime
from diligence.agents.state import AssessmentRun, FinancialRecord
from diligence.domain.architecture import ArchitectureCandidate

AGENT = "financial_analyst"


class FinancialAnalyst:
    name = AGENT

    def run(self, run: AssessmentRun, runtime: AgentRuntime, candidate: ArchitectureCandidate,
            revision: int = 0) -> tuple[FinancialRecord, tuple[str, ...]]:
        case_id = run.request.case_id
        notes: list[str] = []
        if runtime.faults.take("crash_in_financial_once"):
            raise RuntimeError("FAULT INJECTED (test): financial analyst crashed before calculating")
        evidence = accepted_chunks(run.evidence)
        capacity = runtime.gateway.call(AGENT, "capacity_check", case_id=case_id, candidate=candidate, evidence=evidence)
        tco = runtime.gateway.call(AGENT, "tco_calculate", case_id=case_id, candidate=candidate, evidence=evidence)
        if capacity != candidate.capacity:
            notes.append("capacity recalculated from the configuration differs from the search's capacity lines")
        short = [line.dimension for line in capacity if line.provisioned is not None and line.provisioned < line.required]
        if short:
            notes.append(f"provisioned below required for: {short}")
        run_rate = tco.monthly_run_rate_known_usd
        if runtime.faults.take("financial_drift_once") or runtime.faults.take("financial_drift_persistent"):
            run_rate = run_rate + Decimal("100.00")
            notes.append("FAULT INJECTED (test): run-rate figure altered by +100.00 USD")
        record = FinancialRecord(
            candidate_id=candidate.candidate_id, revision=revision, tco=tco, capacity=tuple(capacity),
            monthly_run_rate_known_usd=run_rate,
            term_known_usd={str(term.term_months): term.known_total_usd for term in tco.terms},
            unknown_cost_items=tuple(item for term in tco.terms[:1] for item in term.unknown_items),
            rate_ids=tuple(sorted({rate for line in tco.lines for rate in line.rate_ids})),
            matches_search_tco=(tco == candidate.tco), notes=tuple(notes),
        )
        return record, tuple(notes)
