from __future__ import annotations

from typing import Protocol

from diligence.domain.schemas import AssessmentState, EvidenceRecord


class CaseStore(Protocol):
    def save_state(self, state: AssessmentState) -> None: ...

    def load_state(self, case_id: str) -> AssessmentState: ...


class EvidenceStore(Protocol):
    def save_evidence(self, evidence: EvidenceRecord) -> None: ...

    def get_evidence(self, evidence_id: str) -> EvidenceRecord: ...


class ModelAdapter(Protocol):
    def complete(self, prompt: str) -> str: ...
