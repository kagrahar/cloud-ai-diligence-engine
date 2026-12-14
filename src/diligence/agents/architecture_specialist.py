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
from diligence.orchestration.tot import PROFILES, rank_key

AGENT = "architecture_specialist"


def branch_record_id(run: AssessmentRun, revision: int, candidate_id: str) -> str:
    return f"{run.request.case_version}:r{revision}:{candidate_id}"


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

        selected = []
        for profile in PROFILES:
            pool = [c for c in candidates if c.objective_profile == profile]
            if not pool:
                continue
            viable = [c for c in pool if c.status != "infeasible"]
            # The best non-infeasible candidate; if none, the best infeasible one is kept for comparison
            # and is labelled infeasible (never recommended).
            selected.append(sorted(viable or pool, key=rank_key)[0])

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

        finding = ArchitectureFinding(
            revision=revision, search_status=result.status, stop_reason=result.stop_reason,
            selected=tuple(selected), evaluated_count=len(candidates), pareto_front=result.pareto_front,
            ranking=tuple(c.candidate_id for c in result.ranking),
            profiles_without_feasible=result.profiles_without_feasible, open_issues=result.open_issues,
            counters={key: float(value) for key, value in result.counters.items()},
            evidence_ids_used=tuple(sorted(c.chunk_id for c in evidence)), branch_record_ids=tuple(record_ids),
            vendor_design=vendor_review,
            model_proposals=notes["model_proposals"],
        )
        return finding, notes
