"""Supervisor (R3): parse, plan, delegate, monitor budgets, coordinate results, assemble the memo.

The supervisor is the hub of the graph: after every specialist step control returns here and the
supervisor decides the next step from the shared state (what is missing, what the reviewer asked to
redo, which budgets remain). It never calls calculation or retrieval tools itself.

Escalation (the run stops for a person instead of producing a draft for approval) when any of:
- the workload declares missing inputs (missing_inputs);
- the workload requests a storage type the system holds no evidence or prices for (it is not
  silently replaced; gp3/io2 alternatives are still assessed and shown);
- a hard constraint is not machine-checkable (it needs human interpretation);
- a vendor-proposal sentence carries instruction-injection or review-bypass text (quarantined by the
  M6 guardrail, never used as a claim);
- critical evidence for the workload's own storage type is missing (baseline performance, limits);
- a source conflict has no authoritative value to resolve it;
- no selected candidate is viable (every candidate fails a hard constraint);
- the architecture search stopped on a budget before completing;
- the reviewer escalates, or findings persist after the revision cap (2).
"""

from __future__ import annotations

from diligence.agents.runtime import AgentRuntime, money
from diligence.agents.state import (
    AgentEvent,
    AssessmentRun,
    ExecutionPlan,
    MemoDraft,
    PlannedTask,
)
from diligence.safety.guardrails import M6Guardrails
from diligence.tools.constraints import evidence_requests, requirement_open_issues, uninterpretable_constraints

SUPPORTED_VOLUME_TYPES = ("gp3", "io2")  # evidence corpus and price snapshot coverage

AGENT = "supervisor"
QUOTE_LIMIT = 600


def quote(text: str, limit: int = QUOTE_LIMIT) -> str:
    """The evidence text, whole when it fits; otherwise cut at a sentence or word boundary, never mid-number."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[:limit]
    cut = max(head.rfind(". "), head.rfind("; "))
    if cut < limit // 2:
        cut = head.rfind(" ")
    return head[:cut + 1].rstrip() + " [...]"


def add_event(run: AssessmentRun, agent: str, stage: str, action: str, detail: str) -> AssessmentRun:
    event = AgentEvent(seq=len(run.events) + 1, agent=agent, stage=stage, action=action, detail=detail[:600])
    return run.model_copy(update={"events": run.events + (event,)})


class Supervisor:
    name = AGENT

    # -- planning -------------------------------------------------------------------------------
    def plan(self, run: AssessmentRun) -> ExecutionPlan:
        requirements = run.request.requirements
        primary = requirements.storage_type if requirements.storage_type in SUPPORTED_VOLUME_TYPES else "gp3"
        unsupported = []
        if requirements.storage_type and requirements.storage_type not in SUPPORTED_VOLUME_TYPES:
            unsupported.append(f"requested storage type {requirements.storage_type} has no evidence or prices in "
                               f"this system; only {list(SUPPORTED_VOLUME_TYPES)} alternatives were assessed")
        guardrails = M6Guardrails()
        quarantined = {}
        for claim in run.request.vendor_claims:
            decision = guardrails.screen_untrusted_sentence(claim.text)
            if decision.status == "block":
                quarantined[claim.claim_id] = decision.reason
        volume_types = (primary,) if primary == "io2" else (primary, "io2")
        needs = []
        if primary == "gp3":
            needs.append("baseline_performance:gp3")
        needs.extend(f"volume_limits:{volume}" for volume in volume_types)
        needs.append("availability")
        needs.append("recovery_time")
        if requirements.latency_ms is not None:
            needs.append("latency")
        if requirements.gpu_count:
            needs.append("gpu_memory")
        tasks = [PlannedTask(task_id=f"t{i}", agent="evidence_researcher", action=f"retrieve evidence for {need}",
                             reason="required by the workload's storage, availability, recovery or performance terms")
                 for i, need in enumerate(needs, start=1)]
        tasks += [
            PlannedTask(task_id=f"t{len(tasks) + 1}", agent="architecture_specialist",
                        action="bounded Tree-of-Thought search over priced configurations",
                        reason="three objective profiles: cost, performance, balanced-resilience"),
            PlannedTask(task_id=f"t{len(tasks) + 2}", agent="financial_analyst",
                        action="capacity and 36/60-month TCO per selected candidate (parallel)",
                        reason="candidate-specific financial figures for comparison"),
            PlannedTask(task_id=f"t{len(tasks) + 3}", agent="supervisor", action="assemble draft memo from state",
                        reason="every figure and citation taken from the shared state"),
            PlannedTask(task_id=f"t{len(tasks) + 4}", agent="independent_reviewer",
                        action="independent review of candidates, calculations, evidence and memo",
                        reason=f"at most {run.request.budgets.max_revisions} targeted revisions, then escalate"),
        ]
        return ExecutionPlan(tasks=tuple(tasks), volume_types=volume_types, evidence_needs=tuple(needs),
                             critical_missing_inputs=requirements.missing_inputs,
                             requirement_open_issues=requirement_open_issues(requirements),
                             unsupported_requirements=tuple(unsupported),
                             uninterpretable_constraints=uninterpretable_constraints(requirements),
                             quarantined_vendor_claims=quarantined)

    def critical_needs(self, run: AssessmentRun) -> tuple[str, ...]:
        primary = run.plan.volume_types[0]
        return tuple(need for need in run.plan.evidence_needs
                     if need in {f"baseline_performance:{primary}", f"volume_limits:{primary}"})

    # -- routing --------------------------------------------------------------------------------
    def missing_financial(self, run: AssessmentRun) -> tuple[str, ...]:
        done = {record.candidate_id for record in run.financial}
        return tuple(c.candidate_id for c in run.architecture.selected if c.candidate_id not in done)

    def escalation_reasons(self, run: AssessmentRun) -> tuple[str, ...]:
        reasons = [f"missing input declared by the workload: {item}" for item in run.plan.critical_missing_inputs]
        reasons += [f"guardrail quarantined vendor proposal sentence {claim_id}: {reason}"
                    for claim_id, reason in sorted(run.plan.quarantined_vendor_claims.items())]
        reasons += [f"unsupported requirement: {item}" for item in run.plan.unsupported_requirements]
        reasons += [f"hard constraint is not machine-checkable and needs human interpretation: {text!r}"
                    for text in run.plan.uninterpretable_constraints]
        missing = {m.parameter for m in run.evidence.missing_parameters}
        reasons += [f"critical evidence missing: {need}" for need in self.critical_needs(run) if need in missing]
        reasons += [f"unresolved source conflict {c.conflict_id}: {c.parameter} claimed by {c.claim_source}"
                    for c in run.evidence.conflicts if c.resolution.startswith("unresolved")]
        reasons += [f"vendor technical claim cannot be verified as stated: {c.claim_source} {c.resource} "
                    f"{c.property} = {c.claimed_value} {c.unit} ({c.reason})" for c in run.evidence.unresolved_claims]
        if not any(c.status != "infeasible" for c in run.architecture.selected):
            reasons.append("no explored configuration satisfies the hard constraints")
        if run.architecture.search_status == "budget_exhausted":
            reasons.append(f"architecture search stopped early: {run.architecture.stop_reason}")
        return tuple(dict.fromkeys(reasons))

    def apply_revision(self, run: AssessmentRun) -> AssessmentRun:
        """Clear exactly the outputs the reviewer's fixable findings point at, so they are recomputed."""
        findings = [f for f in run.reviews[-1].findings if f.fixable_by_revision]
        targets = {f.target for f in findings}
        update: dict = {"revision_count": run.revision_count + 1, "memo": None}
        if "evidence" in targets:
            update.update(evidence=None, architecture=None, financial=())
            rerun = ("evidence", "architecture", "financial", "memo")
        elif "architecture" in targets:
            update.update(architecture=None, financial=())
            rerun = ("architecture", "financial", "memo")
        elif "financial" in targets:
            affected = {cid for f in findings if f.target == "financial" for cid in f.candidate_ids}
            keep = tuple(r for r in run.financial if affected and r.candidate_id not in affected)
            update.update(financial=keep)
            rerun = tuple(f"financial:{cid}" for cid in sorted(affected)) or ("financial",)
            rerun += ("memo",)
        else:
            rerun = ("memo",)
        update["pending_rerun"] = rerun
        return run.model_copy(update=update)

    # -- memo -----------------------------------------------------------------------------------
    def assemble_memo(self, run: AssessmentRun, runtime: AgentRuntime) -> MemoDraft:
        request = run.request
        requirements = request.requirements
        evidence = run.evidence
        architecture = run.architecture
        records = {record.candidate_id: record for record in run.financial}
        passages = {p.evidence_id: p for p in evidence.passages if p.evidence_id in evidence.accepted_evidence_ids}
        viable = [c for c in architecture.selected if c.status != "infeasible"]
        leading = viable[0] if viable else None
        label = f"DRAFT - machine-generated, not approved (case {request.case_id} {request.case_version})"
        figures: dict[str, str] = {"leading_candidate": leading.candidate_id if leading else ""}
        lines = [f"# Due diligence memo - {requirements.workload_id}", "", f"**{label}**", "",
                 f"Pricing: {runtime.rate_card.label}.", "",
                 "## Requirements", "",
                 "Provenance: user-provided workload requirements (not evidence).", "",
                 f"- Regions allowed: {', '.join(requirements.allowed_regions)}; residency: "
                 f"{', '.join(requirements.data_sovereignty) or 'none stated'}",
                 f"- Compute: {requirements.cpu_vcpu.value} vCPU, {requirements.ram_gib.value} GiB RAM"
                 + (f", {requirements.gpu_count} GPU x {requirements.gpu_vram_gib.value} GiB" if requirements.gpu_count else ""),
                 f"- Storage: {requirements.storage_gib.value} GiB {requirements.storage_type or '(type not stated)'}, "
                 f"{requirements.iops.value} IOPS, {requirements.throughput_mib_s.value} MiB/s",
                 f"- Availability {requirements.availability_percent.value}%, RTO {requirements.rto_hours.value} h, "
                 f"RPO {requirements.rpo_hours.value} h; budget "
                 f"{requirements.budget_usd if requirements.budget_usd is not None else 'not stated'} USD; "
                 f"term {requirements.term_months} months",
                 f"- Hard constraints: {', '.join(requirements.hard_constraints) or 'none'}", "",
                 "## Evidence", ""]
        for evidence_id, passage in sorted(passages.items()):
            lines.append(f"- [{evidence_id}] {quote(passage.excerpt)} ({passage.source_url}, Tier {passage.source_tier}, "
                         f"retrieved {passage.retrieval_date})")
        quoted: dict[str, None] = {}
        lines += ["", "## Source conflicts", ""]
        if not evidence.conflicts:
            lines.append("- None detected.")
        for conflict in evidence.conflicts:
            authority = (f"authoritative value {conflict.authoritative_value} {conflict.unit} "
                         f"[{conflict.authoritative_evidence_id}]" if conflict.authoritative_value is not None
                         else "no authoritative value available")
            attribution = ""
            if conflict.claim_source.startswith("evidence:"):
                quoted_id = conflict.claim_source.split(":", 1)[1]
                quoted.setdefault(quoted_id, None)
                attribution = f" [quoted:{quoted_id}]"
            lines.append(f"- {conflict.conflict_id}: {conflict.claim_source} claims {conflict.parameter} = "
                         f"{conflict.claimed_value} {conflict.unit}{attribution}; {authority}; "
                         f"resolution: {conflict.resolution}")
        for item in evidence.out_of_scope_claims:
            lines.append(f"- Not checked: {item}")
        for claim in evidence.unresolved_claims:
            lines.append(f"- Needs review: {claim.claim_source} states {claim.resource} {claim.property} = "
                         f"{claim.claimed_value} {claim.unit} ({claim.claim_kind}); {claim.reason}")
        vendor = architecture.vendor_design
        if vendor is not None:
            lines += ["", "## Vendor proposal design review", "",
                      "Stated design: " + ("; ".join(f"{k} {v}" for k, v in vendor.stated.items()) or "none"),
                      f"Not stated: {', '.join(vendor.not_stated) or 'nothing'}", "",
                      "Provenance: stated values come from the vendor proposal (untrusted input); checks and cost "
                      "bounds are calculated by the vendor-design tool against the price snapshot.", ""]
            if "stated_terms" in vendor.cost_basis:
                lines.append(f"- Stated financial terms (vendor-stated, not verified): {vendor.cost_basis['stated_terms']}")
            if "monthly_lower_bound_usd" in vendor.cost_basis:
                lines.append(f"- Cost lower bound: {vendor.cost_basis['monthly_lower_bound_usd']} USD/month "
                             f"({vendor.cost_basis['components']}; excludes {vendor.cost_basis['excluded']})")
            if not vendor.findings:
                lines.append("- No stated element fails a check (unstated elements are not assumed).")
            for item in vendor.findings:
                lines.append(f"- {item.status.upper()} [{item.category}]: {item.detail}")
        lines += ["", "## Architecture candidates", "",
                  "Provenance: costs are calculated by the TCO tool from price-snapshot rows (calculation "
                  "provenance, not documentary citations); each cost line and its rate ids are in the calculation "
                  "record named in the last column.", "",
                  "| Candidate | Profile | Status | Configuration | Known run-rate USD/month | Known TCO by term (USD) | Unknown cost items | Calculation record |",
                  "|---|---|---|---|---|---|---|---|"]
        for candidate in architecture.selected:
            record = records.get(candidate.candidate_id)
            run_rate = money(record.monthly_run_rate_known_usd) if record else "not calculated"
            terms = ", ".join(f"{k} mo: {money(v)}" for k, v in sorted(record.term_known_usd.items(), key=lambda i: int(i[0]))) if record else "-"
            figures[f"{candidate.candidate_id}.monthly_run_rate_known_usd"] = run_rate
            for months, value in (record.term_known_usd.items() if record else ()):
                figures[f"{candidate.candidate_id}.tco_{months}_known_usd"] = money(value)
            config = (f"{candidate.region} {candidate.compute.instance_count} x {candidate.compute.spec.instance_type} "
                      f"({candidate.compute.purchase_option}); {candidate.storage.volume_count} x "
                      f"{candidate.storage.volume_type} {candidate.storage.size_gib_per_volume} GiB; "
                      f"{candidate.resilience.pattern}")
            unknown = len(record.unknown_cost_items) if record else "-"
            origin = " (model-proposed, tool-checked)" if candidate.origin == "model_proposal" else ""
            calc = f"tco:{candidate.candidate_id}" if record else "none (not calculated)"
            lines.append(f"| {candidate.candidate_id}{origin} | {candidate.objective_profile} | {candidate.status} | {config} | "
                         f"{run_rate} | {terms} | {unknown} | {calc} |")
        lines += ["", f"Leading candidate for human review: {leading.candidate_id if leading else 'none (no viable candidate)'}.",
                  f"Pareto front: {', '.join(architecture.pareto_front) or 'empty'}.", ""]
        for candidate in architecture.selected:
            failed = [c.constraint for c in candidate.constraints if c.status == "fail"]
            if failed:
                lines.append(f"- {candidate.candidate_id} fails: {', '.join(failed)}")
            if candidate.commitment_dependency:
                lines.append(f"- {candidate.candidate_id}: {candidate.commitment_dependency}")
        lines += ["", "## Open issues and evidence still needed", ""]
        for issue in (*run.plan.requirement_open_issues, *architecture.open_issues):
            lines.append(f"- {issue}")
        for item in run.plan.critical_missing_inputs:
            lines.append(f"- missing input declared by the workload: {item}")
        for item in run.plan.unsupported_requirements:
            lines.append(f"- unsupported requirement: {item}")
        for text in run.plan.uninterpretable_constraints:
            lines.append(f"- hard constraint needs human interpretation: {text}")
        for claim_id, reason in sorted(run.plan.quarantined_vendor_claims.items()):
            lines.append(f"- vendor proposal sentence {claim_id} quarantined by the guardrail: {reason}")
        for missing in evidence.missing_parameters:
            lines.append(f"- evidence missing: {missing.parameter} (for {missing.needed_for}; {missing.resolution})")
        if leading is not None:
            for request_item in evidence_requests(leading.constraints):
                lines.append(f"- {leading.candidate_id} unverified: {request_item['constraint']} -> "
                             f"{request_item['resolution']}")
        lines += ["", "## Review and approval", "",
                  "- Independent review: pending at memo assembly; see the review record.",
                  "- Human decision: none. This memo is not a vendor, budget or design approval."]
        if quoted:
            by_id = {p.evidence_id: p for p in evidence.passages}
            lines += ["", "## Quoted sources (not relied on)", ""]
            for quoted_id in quoted:
                passage = by_id.get(quoted_id)
                where = (f"{passage.source_url}, Tier {passage.source_tier}, {passage.verification_status}"
                         if passage is not None else "source metadata unavailable")
                lines.append(f"- [quoted:{quoted_id}] ({where}): attributed in the conflict lines above; "
                             "not a documentary citation")
        cited = tuple(sorted(passages))
        return MemoDraft(revision=run.revision_count, status_label=label, markdown="\n".join(lines),
                         cited_evidence_ids=cited, candidate_ids=tuple(c.candidate_id for c in architecture.selected),
                         figures=figures, quoted_evidence_ids=tuple(quoted))
