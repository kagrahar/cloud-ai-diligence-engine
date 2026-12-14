"""The five R3 role contracts: responsibility, permitted tools (least privilege) and state access.

The tool sets are the ones the runtime gateway enforces (M6Guardrails.role_tools); the reads/writes
name the AssessmentRun fields each agent consumes and produces. The implementations live in the
modules named in `implementation`.
"""

from __future__ import annotations

from dataclasses import dataclass

from diligence.safety.guardrails import M6Guardrails


@dataclass(frozen=True)
class RoleContract:
    name: str
    responsibility: str
    tools: frozenset[str]
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    implementation: str


def _tools(role: str) -> frozenset[str]:
    return M6Guardrails.role_tools[role]


ROLE_CONTRACTS: tuple[RoleContract, ...] = (
    RoleContract("supervisor",
                 "Parse requirements and open issues, plan evidence needs and tasks, delegate, enforce tool/time/"
                 "revision budgets, route targeted revisions and escalations, assemble the memo from state",
                 _tools("supervisor"), ("request", "evidence", "architecture", "financial", "reviews"),
                 ("plan", "memo", "status", "escalation_reasons", "revision_count"),
                 "diligence.agents.supervisor.Supervisor"),
    RoleContract("evidence_researcher",
                 "Retrieve evidence through the MCP server (Checkpoint 3.1 hybrid retrieval), validate applicability, "
                 "quarantine injected text, find missing parameters and source conflicts",
                 _tools("evidence_researcher"), ("request", "plan"), ("evidence",),
                 "diligence.agents.evidence_researcher.EvidenceResearcher"),
    RoleContract("architecture_specialist",
                 "Run the bounded Tree-of-Thought search on accepted evidence (optionally with model proposals), "
                 "record branch records through MCP, select one candidate per objective profile",
                 _tools("architecture_specialist"), ("request", "evidence"), ("architecture",),
                 "diligence.agents.architecture_specialist.ArchitectureSpecialist"),
    RoleContract("financial_analyst",
                 "Per selected candidate (parallel): capacity sizing check and 36/60-month TCO from the candidate's "
                 "configuration, the price snapshot and accepted evidence",
                 _tools("financial_analyst"), ("request", "evidence", "architecture"), ("financial",),
                 "diligence.agents.financial_analyst.FinancialAnalyst"),
    RoleContract("independent_reviewer",
                 "Independently recompute cost lines and totals, check capacity, constraints, residency, evidence "
                 "support, branch records and memo figures; approve the draft, request a targeted revision or escalate",
                 _tools("independent_reviewer"), ("request", "evidence", "architecture", "financial", "memo"),
                 ("reviews",), "diligence.agents.reviewer.IndependentReviewer"),
)
