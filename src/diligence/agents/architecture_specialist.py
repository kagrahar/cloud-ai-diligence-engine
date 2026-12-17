"""Architecture Specialist (R3): bounded Tree-of-Thought search over real configurations.

Runs the R2 search with only the evidence the Evidence Researcher accepted (so volume limits and
baselines come from validated passages), optionally asks the model for additional configurations
(R2 model-proposal step, checked by the same tools), records every evaluated node as a branch record
through the MCP server, and selects the best candidate per objective profile for comparison. When the
request carries a vendor proposal, the design it states is checked with the same deterministic tools
(vendor_design_check); quarantined sentences are excluded.
"""

from __future__ import annotations

import hashlib
import json

from diligence.agents.evidence_researcher import accepted_chunks
from diligence.agents.runtime import AgentRuntime
from diligence.agents.state import (
    ArchitectureFinding,
    AssessmentRun,
    VendorDesignFinding,
    VendorDesignReview,
)
from diligence.orchestration.tot import (
    PROFILES,
    candidate_profile_violation,
    material_key,
    pareto_analysis,
    rank_key,
)

AGENT = "architecture_specialist"


def branch_record_id(run: AssessmentRun, revision: int, candidate_id: str) -> str:
    return f"{run.request.case_version}:r{revision}:{candidate_id}"


def select_alternatives(candidates) -> tuple[list, list[str]]:
    """One meaningfully different alternative per objective profile (R6, OI-03).

    * A candidate that does not fit its profile label (e.g. a single-AZ design labelled
      balanced-resilience) is never selected for that profile.
    * The best non-infeasible candidate is preferred; when a profile has none, its best infeasible
      candidate is still shown, labelled infeasible, because it shows the cost or constraint trade-off
      (e.g. a multi-AZ design over budget).
    * A candidate whose configuration differs from one already shown only in provisioned headroom or
      snapshot interval is skipped in favour of the next one in that profile.
    """
    selected: list = []
    notes: list[str] = []
    shown: dict[tuple, str] = {}
    for profile in PROFILES:
        pool = [c for c in candidates if c.objective_profile == profile]
        if not pool:
            continue
        mislabelled = [c.candidate_id for c in pool if candidate_profile_violation(c)]
        pool = [c for c in pool if candidate_profile_violation(c) is None]
        if mislabelled:
            notes.append(f"{profile}: excluded {', '.join(mislabelled)} (configuration does not fit the profile)")
        ordered = sorted(pool, key=lambda c: (c.status == "infeasible", rank_key(c)))
        choice = next((c for c in ordered if material_key(c) not in shown), None)
        if choice is None:
            if ordered:
                notes.append(f"{profile}: no materially different alternative; best option "
                             f"{ordered[0].candidate_id} matches {shown[material_key(ordered[0])]}")
            else:
                notes.append(f"{profile}: no candidate fits the profile")
            continue
        if ordered and choice is not ordered[0]:
            notes.append(f"{profile}: {ordered[0].candidate_id} skipped as not materially different from "
                         f"{shown[material_key(ordered[0])]}; showing {choice.candidate_id}")
        shown[material_key(choice)] = choice.candidate_id
        selected.append(choice)
    return selected, notes


class ArchitectureSpecialist:
    name = AGENT

    def run(self, run: AssessmentRun, runtime: AgentRuntime, revision: int = 0) -> tuple[ArchitectureFinding, dict]:
        case_id = run.request.case_id
        evidence = accepted_chunks(run.evidence)
        result, context = runtime.gateway.call(AGENT, "tot_search", case_id=case_id, evidence=evidence)
        candidates = list(result.candidates)
        notes: dict = {"model_proposals": None}
        if runtime.model is not None:
            outcome = runtime.gateway.call(AGENT, "model_proposals", case_id=case_id, search=result, context=context)
            candidates.extend(outcome.evaluated)
            rounds = []
            for record in outcome.rounds:
                prompt = record.get("prompt", "")
                rounds.append({**{k: v for k, v in record.items() if k != "prompt"},
                               "prompt_chars": len(prompt),
                               "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()})
            notes["model_proposals"] = json.loads(json.dumps(
                {"status": outcome.status, "summary": outcome.summary, "comparison": outcome.comparison,
                 "rounds": rounds}, default=str))

        selected, selection_notes = select_alternatives(candidates)
        notes["selection"] = selection_notes
        # Ranking and Pareto over every evaluated candidate, search and model-proposed alike (R6, OI-03).
        eligible = [c for c in candidates if candidate_profile_violation(c) is None]
        front, _ = pareto_analysis(tuple(c for c in eligible if c.status != "infeasible"))
        ranking = tuple(c.candidate_id for c in sorted(selected, key=rank_key))

        record_ids = []
        for candidate in candidates:
            record = {
                "parent_id": candidate.parent_id, "profile": candidate.objective_profile, "depth": candidate.depth,
                "change": candidate.change_summary, "status": candidate.status,
                "weighted_score": str(candidate.weighted_score),
                "monthly_run_rate_known_usd": str(candidate.tco.monthly_run_rate_known_usd),
                "revision": revision,
            }
            record_id = branch_record_id(run, revision, candidate.candidate_id)
            runtime.gateway.call(AGENT, "branch_record_put", case_id=case_id, record_id=record_id, record=record)
            record_ids.append(record_id)

        vendor_review = None
        quarantined = run.plan.quarantined_vendor_claims if run.plan else {}
        proposal = " ".join(c.text for c in run.request.vendor_claims if c.claim_id not in quarantined)
        if proposal.strip():
            design, findings, basis = runtime.gateway.call(AGENT, "vendor_design_check", case_id=case_id,
                                                           proposal_text=proposal, evidence=evidence)
            if design.is_design:
                stated = design.stated()
                vendor_review = VendorDesignReview(
                    stated=stated,
                    findings=tuple(VendorDesignFinding(category=f.category, status=f.status, detail=f.detail)
                                   for f in findings),
                    cost_basis=basis,
                    not_stated=tuple(key for key in ("instance_type", "regions", "volume_type", "size_gib",
                                                     "provisioned_iops", "provisioned_throughput_mib_s",
                                                     "stated_monthly_cost_usd")
                                     if key not in stated),
                )

        by_id = {c.candidate_id: c for c in candidates}
        pareto_records = tuple({
            "candidate_id": cid, "objective_profile": by_id[cid].objective_profile, "origin": by_id[cid].origin,
            "status": by_id[cid].status, "displayed": cid in {c.candidate_id for c in selected},
            "configuration": json.loads(by_id[cid].model_dump_json(include={"region", "compute", "storage",
                                                                            "resilience"})),
            "monthly_run_rate_known_usd": str(by_id[cid].tco.monthly_run_rate_known_usd),
            "weighted_score": str(by_id[cid].weighted_score),
        } for cid in front if cid in by_id)
        finding = ArchitectureFinding(
            revision=revision, search_status=result.status, stop_reason=result.stop_reason,
            selected=tuple(selected), evaluated_count=len(candidates), pareto_front=front,
            pareto_records=pareto_records,
            ranking=ranking,
            profiles_without_feasible=tuple(
                profile for profile in PROFILES
                if not any(c.objective_profile == profile and c.status != "infeasible" for c in eligible)),
            open_issues=(*result.open_issues, *selection_notes),
            counters={key: float(value) for key, value in result.counters.items()},
            evidence_ids_used=tuple(sorted(c.chunk_id for c in evidence)), branch_record_ids=tuple(record_ids),
            vendor_design=vendor_review,
            model_proposals=notes["model_proposals"],
        )
        return finding, notes
