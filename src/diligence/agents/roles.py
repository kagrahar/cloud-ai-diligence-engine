from dataclasses import dataclass


@dataclass(frozen=True)
class AgentRole:
    name: str
    responsibility: str


@dataclass(frozen=True)
class Supervisor:
    name: str = "supervisor"
    responsibility: str = "Parse, plan, delegate, budget, assemble memo, and route escalation"


@dataclass(frozen=True)
class EvidenceResearcher:
    name: str = "evidence_researcher"
    responsibility: str = "Retrieve evidence and detect applicability or conflicts"


@dataclass(frozen=True)
class ArchitectureSpecialist:
    name: str = "architecture_specialist"
    responsibility: str = "Generate and evaluate structured architecture candidates"


@dataclass(frozen=True)
class FinancialAnalyst:
    name: str = "financial_analyst"
    responsibility: str = "Run typed sizing and TCO tools without invented inputs"


@dataclass(frozen=True)
class IndependentReviewer:
    name: str = "independent_reviewer"
    responsibility: str = "Critique evidence, constraints, calculations, and memo"
