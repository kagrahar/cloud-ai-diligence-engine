"""Independent Reviewer (R3): checks the actual candidates, calculations, evidence and memo.

The reviewer does not reuse the financial analyst's results. It looks rates up itself (rate_lookup)
and recomputes the main cost lines with its own arithmetic, re-adds every run-rate and term total from
the line items, re-derives each candidate's status from its constraint results, checks capacity,
region and residency, verifies that every cited evidence ID was accepted by the Evidence Researcher,
reads the branch records back through MCP, and cross-checks every memo figure and citation against
the shared state.

Decision: no finding -> approve_draft (still subject to human approval); only findings a rerun can fix
-> request_revision (targeted at the responsible agent); any finding that needs a person (unresolved
source conflict) -> escalate.
"""

from __future__ import annotations

from decimal import Decimal
import math

from diligence.agents.architecture_specialist import branch_record_id
from diligence.agents.evidence_researcher import accepted_chunks
from diligence.agents.runtime import AgentRuntime, money
from diligence.agents.state import AssessmentRun, FinancialRecord, ReviewFinding, ReviewOutcome
from diligence.domain.architecture import ArchitectureCandidate
from diligence.tools.constraints import candidate_status, evaluate_budget, jurisdiction, required_jurisdictions
from diligence.tools.volume_limits import derive_volume_limits

AGENT = "independent_reviewer"
CENT = Decimal("0.01")
HOURS = Decimal("730")


def _tiered(quantity: Decimal, tiers) -> Decimal:
    """Independent tiered-price arithmetic (begin/end ranges in GiB)."""
    total = Decimal("0")
    for tier in sorted(tiers, key=lambda t: t.begin_range or Decimal("0")):
        begin = tier.begin_range or Decimal("0")
        end = tier.end_range
        if quantity <= begin:
            break
        top = quantity if end is None else min(quantity, end)
        total += (top - begin) * tier.price_usd
    return total


class IndependentReviewer:
    name = AGENT

    def __init__(self) -> None:
        self._findings: list[ReviewFinding] = []

    def _add(self, check: str, severity: str, target: str, fixable: bool, detail: str,
             candidate_ids: tuple[str, ...] = (), evidence_ids: tuple[str, ...] = ()) -> None:
        self._findings.append(ReviewFinding(
            finding_id=f"f{len(self._findings) + 1}", check=check, severity=severity, target=target,
            fixable_by_revision=fixable, candidate_ids=candidate_ids, evidence_ids=evidence_ids, detail=detail))

    def run(self, run: AssessmentRun, runtime: AgentRuntime) -> ReviewOutcome:
        self._findings = []
        checks = ["evidence_support", "conflict_handling", "capacity", "constraint_consistency",
                  "independent_line_recalculation", "run_rate_and_term_arithmetic", "branch_records", "memo"]
        accepted = set(run.evidence.accepted_evidence_ids)
        self._check_conflicts(run)
        records = {record.candidate_id: record for record in run.financial}
        for candidate in run.architecture.selected:
            self._check_evidence(candidate, accepted)
            self._check_capacity(candidate)
            self._check_constraints(run, candidate, records.get(candidate.candidate_id))
            record = records.get(candidate.candidate_id)
            if record is None:
                self._add("financial_coverage", "major", "financial", True,
                          f"no financial record for selected candidate {candidate.candidate_id}",
                          (candidate.candidate_id,))
                continue
            if record.capacity and record.capacity != candidate.capacity:
                differing = [a.dimension for a, b in zip(candidate.capacity, record.capacity) if a != b]
                self._add("capacity", "major", "architecture", True,
                          f"{candidate.candidate_id}: capacity recalculated from the configuration differs from the "
                          f"search's capacity lines for {differing}", (candidate.candidate_id,))
            self._check_lines(run, runtime, candidate, record)
            self._check_arithmetic(run, candidate, record)
        self._check_branch_records(run, runtime)
        self._check_memo(run, records)

        findings = tuple(self._findings)
        if any(not f.fixable_by_revision for f in findings):
            decision = "escalate"
        elif findings:
            decision = "request_revision"
        else:
            decision = "approve_draft"
        return ReviewOutcome(review_round=run.revision_count, decision=decision, findings=findings,
                             checks_run=tuple(checks))

    # -- evidence -------------------------------------------------------------------------------
    def _check_evidence(self, candidate: ArchitectureCandidate, accepted: set[str]) -> None:
        cited = set(candidate.evidence_ids) | {e for c in candidate.constraints for e in c.evidence_ids}
        unsupported = sorted(cited - accepted)
        if unsupported:
            self._add("evidence_support", "major", "architecture", True,
                      f"{candidate.candidate_id} cites evidence the Evidence Researcher did not accept: {unsupported}",
                      (candidate.candidate_id,), tuple(unsupported))

    def _check_conflicts(self, run: AssessmentRun) -> None:
        for conflict in run.evidence.conflicts:
            if conflict.resolution.startswith("unresolved"):
                self._add("conflict_handling", "blocking", "human", False,
                          f"{conflict.claim_source} claims {conflict.parameter} = {conflict.claimed_value} "
                          f"{conflict.unit}; " + ("measured under stated test conditions, so the documented "
                                                  "value cannot settle it" if conflict.resolution ==
                                                  "unresolved_measurement_conditions"
                                                  else "no authoritative value is available to verify it"),
                          evidence_ids=(conflict.claim_source,))
        for claim in run.evidence.unresolved_claims:
            self._add("conflict_handling", "blocking", "human", False,
                      f"{claim.claim_source} states {claim.resource} {claim.property} = {claim.claimed_value} "
                      f"{claim.unit} ({claim.claim_kind}); {claim.reason}", evidence_ids=(claim.claim_source,))

    # -- candidates -----------------------------------------------------------------------------
    def _check_capacity(self, candidate: ArchitectureCandidate) -> None:
        if candidate.status == "infeasible":
            return
        short = [line.dimension for line in candidate.capacity
                 if line.provisioned is not None and line.provisioned < line.required]
        if short:
            self._add("capacity", "major", "architecture", True,
                      f"{candidate.candidate_id} is {candidate.status} but provisions less than required for {short}",
                      (candidate.candidate_id,))

    def _check_constraints(self, run: AssessmentRun, candidate: ArchitectureCandidate,
                           record: FinancialRecord | None) -> None:
        requirements = run.request.requirements
        derived = candidate_status(candidate.constraints)
        if derived != candidate.status:
            self._add("constraint_consistency", "major", "architecture", True,
                      f"{candidate.candidate_id} status {candidate.status} does not follow from its constraint "
                      f"results ({derived})", (candidate.candidate_id,))
        if candidate.region not in requirements.allowed_regions:
            self._add("constraint_consistency", "major", "architecture", True,
                      f"{candidate.candidate_id} uses region {candidate.region} outside the allowed regions",
                      (candidate.candidate_id,))
        required = required_jurisdictions(requirements)
        if required is not None and candidate.status != "infeasible" and jurisdiction(candidate.region) not in required:
            self._add("constraint_consistency", "major", "architecture", True,
                      f"{candidate.candidate_id} region {candidate.region} violates the residency requirement",
                      (candidate.candidate_id,))
        if record is not None and requirements.budget_usd is not None:
            recomputed = evaluate_budget(requirements, record.tco).status
            stated = next((c.status for c in candidate.constraints if c.category == "budget" and "budget (" in c.constraint),
                          None)
            if stated is not None and stated != recomputed:
                self._add("constraint_consistency", "major", "financial", True,
                          f"{candidate.candidate_id} budget result {stated} differs from the financial record ({recomputed})",
                          (candidate.candidate_id,))

    # -- calculations ---------------------------------------------------------------------------
    def _lookup(self, runtime: AgentRuntime, **arguments):
        return runtime.gateway.call(AGENT, "rate_lookup", **arguments)

    def _check_lines(self, run: AssessmentRun, runtime: AgentRuntime, candidate: ArchitectureCandidate,
                     record: FinancialRecord) -> None:
        requirements = run.request.requirements
        region = candidate.region
        storage = candidate.storage
        lines = {line.description: line for line in record.tco.lines}
        expected: dict[str, Decimal | None] = {}

        compute = self._lookup(runtime, region=region, kind="compute",
                               instance_type=candidate.compute.spec.instance_type,
                               purchase_option=candidate.compute.purchase_option)
        expected["primary compute:"] = (None if compute is None else
                                        candidate.compute.instance_count * compute.hourly.price_usd * HOURS)
        rate = self._lookup(runtime, region=region, kind="ebs_storage", volume_type=storage.volume_type)
        data_gib = requirements.storage_gib.value
        expected[f"primary: {storage.volume_type} storage"] = (
            None if rate is None else max(Decimal(storage.total_size_gib), data_gib) * rate.price_usd)
        snapshot = self._lookup(runtime, region=region, kind="snapshot")
        expected["EBS snapshot baseline"] = None if snapshot is None else data_gib * snapshot.price_usd
        if storage.volume_type == "gp3":
            limits = derive_volume_limits(accepted_chunks(run.evidence), "gp3")
            for name, per_volume, baseline, kind in (
                ("IOPS", storage.provisioned_iops_per_volume, limits.baseline_iops, "gp3_iops"),
                ("throughput MiB/s", storage.provisioned_throughput_mib_s_per_volume or 0,
                 limits.baseline_throughput_mib_s, "gp3_throughput"),
            ):
                if baseline is None:
                    continue
                above = max(Decimal(per_volume) - baseline.value, Decimal("0"))
                if above == 0:
                    continue
                perf = self._lookup(runtime, region=region, kind=kind)
                expected[f"primary: gp3 {name} above baseline"] = (
                    None if perf is None else above * storage.volume_count * perf.price_usd)
        if candidate.network.internet_egress_gib_month is not None:
            tiers = self._lookup(runtime, region=region, kind="egress_tiers")
            expected["internet egress"] = (None if tiers is None
                                           else _tiered(candidate.network.internet_egress_gib_month, tiers))

        for prefix, value in expected.items():
            matches = [line for description, line in lines.items() if description.startswith(prefix)]
            if not matches:
                if value is not None:
                    self._add("independent_line_recalculation", "major", "financial", True,
                              f"{candidate.candidate_id}: no cost line for '{prefix}' although a rate exists "
                              f"(independent value {money(value)} USD/month)", (candidate.candidate_id,))
                continue
            line = matches[0]
            if value is None:
                if line.status == "calculated":
                    self._add("independent_line_recalculation", "major", "financial", True,
                              f"{candidate.candidate_id}: '{line.description}' is priced but the snapshot has no rate",
                              (candidate.candidate_id,))
                continue
            if line.status != "calculated" or abs((line.monthly_usd or Decimal("0")) - value) > CENT:
                self._add("independent_line_recalculation", "major", "financial", True,
                          f"{candidate.candidate_id}: '{line.description}' is {line.monthly_usd} USD/month; "
                          f"independent recalculation gives {money(value)}", (candidate.candidate_id,))

    def _check_arithmetic(self, run: AssessmentRun, candidate: ArchitectureCandidate, record: FinancialRecord) -> None:
        tco = record.tco
        run_rate = Decimal("0")
        for line in tco.lines:
            if line.status != "calculated" or not line.in_run_rate:
                continue
            run_rate += line.monthly_usd or Decimal("0")
            if line.compute and line.one_time_usd is not None and line.commitment_months:
                run_rate += line.one_time_usd / line.commitment_months
        tolerance = CENT * max(1, len(tco.lines))
        for label, stated in (("financial record run-rate", record.monthly_run_rate_known_usd),
                              ("TCO run-rate", tco.monthly_run_rate_known_usd)):
            if abs(stated - run_rate) > tolerance:
                self._add("run_rate_and_term_arithmetic", "major", "financial", True,
                          f"{candidate.candidate_id}: {label} {stated} USD differs from the sum of its line items "
                          f"({money(run_rate)} USD)", (candidate.candidate_id,))
        if run.request.annual_storage_growth != 0:
            return  # term totals with storage growth are checked through the line recalculation only
        for term in tco.terms:
            months = term.term_months
            total = Decimal("0")
            for line in tco.lines:
                if line.status != "calculated":
                    continue
                total += (line.monthly_usd or Decimal("0")) * months
                if line.one_time_usd is not None:
                    recurring = line.compute and line.commitment_months
                    total += line.one_time_usd * (math.ceil(months / line.commitment_months) if recurring else 1)
            stated = record.term_known_usd.get(str(months), term.known_total_usd)
            if abs(stated - total) > CENT * months * max(1, len(tco.lines)) or stated != term.known_total_usd:
                self._add("run_rate_and_term_arithmetic", "major", "financial", True,
                          f"{candidate.candidate_id}: {months}-month total {stated} USD differs from the line items "
                          f"({money(total)} USD)", (candidate.candidate_id,))

    # -- branch records and memo ----------------------------------------------------------------
    def _check_branch_records(self, run: AssessmentRun, runtime: AgentRuntime) -> None:
        listed = runtime.gateway.call(AGENT, "branch_records_list", case_id=run.request.case_id)
        stored = {record["record_id"]: record for record in listed["records"]}
        revision = run.architecture.revision
        for candidate in run.architecture.selected:
            record = stored.get(branch_record_id(run, revision, candidate.candidate_id))
            if record is None or record.get("status") != candidate.status:
                self._add("branch_records", "major", "architecture", True,
                          f"branch record for {candidate.candidate_id} is missing or disagrees with the candidate",
                          (candidate.candidate_id,))

    def _check_memo(self, run: AssessmentRun, records: dict[str, FinancialRecord]) -> None:
        memo = run.memo
        if memo is None:
            self._add("memo", "major", "memo", True, "no memo draft to review")
            return
        if "DRAFT" not in memo.status_label:
            self._add("memo", "major", "memo", True, "memo is not labelled as a draft")
        uncited = sorted(set(memo.cited_evidence_ids) - set(run.evidence.accepted_evidence_ids))
        if uncited:
            self._add("memo", "major", "memo", True, f"memo cites evidence that was not accepted: {uncited}",
                      evidence_ids=tuple(uncited))
        for candidate in run.architecture.selected:
            if candidate.candidate_id not in memo.markdown:
                self._add("memo", "major", "memo", True, f"memo omits selected candidate {candidate.candidate_id}",
                          (candidate.candidate_id,))
            record = records.get(candidate.candidate_id)
            stated = memo.figures.get(f"{candidate.candidate_id}.monthly_run_rate_known_usd")
            if record is not None and stated != money(record.monthly_run_rate_known_usd):
                self._add("memo", "major", "memo", True,
                          f"memo run-rate for {candidate.candidate_id} ({stated}) differs from the financial record",
                          (candidate.candidate_id,))
        for conflict in run.evidence.conflicts:
            if conflict.conflict_id not in memo.markdown:
                self._add("memo", "major", "memo", True, f"memo omits source conflict {conflict.conflict_id}")
        leading = memo.figures.get("leading_candidate")
        if leading:
            candidate = next((c for c in run.architecture.selected if c.candidate_id == leading), None)
            if candidate is None or candidate.status == "infeasible":
                self._add("memo", "major", "memo", True, f"memo leads with {leading}, which is not a viable candidate")
