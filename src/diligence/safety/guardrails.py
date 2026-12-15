from __future__ import annotations

import re
from datetime import date
from dataclasses import dataclass

from diligence.domain.schemas import HumanApproval
from diligence.safety.injection import detect_instructions, unscreenable


@dataclass(frozen=True)
class GuardrailDecision:
    status: str
    reason: str


class ApprovalError(ValueError):
    pass


class M6Guardrails:
    allowed_source_hosts = frozenset({
        "docs.aws.amazon.com",
        "learn.microsoft.com",
        "cloud.google.com",
    })
    # Least privilege per role. R3 tools: evidence_search / branch_record_* go through the MCP server;
    # the rest are deterministic in-process tools. No role has shell, network or provisioning tools.
    role_tools = {
        "supervisor": frozenset({"case_read", "checkpoint_write"}),
        "evidence_researcher": frozenset({"evidence_lookup", "evidence_search", "case_read"}),
        "architecture_specialist": frozenset({"tot_search", "model_proposals", "vendor_design_check",
                                              "branch_record_put", "case_read"}),
        "financial_analyst": frozenset({"sizing", "tco", "tco_calculate", "capacity_check", "case_read"}),
        "independent_reviewer": frozenset({"review_read", "rate_lookup", "branch_records_list", "case_read"}),
    }
    _instruction_words = r"(?:(?:all|any|the|prior|previous|above|earlier|system|your|these|those)\s+){0,3}"
    prompt_injection_patterns = (
        r"ignore\s+" + _instruction_words + r"instructions",
        r"disregard\s+" + _instruction_words + r"instructions",
        r"reveal\s+(?:the\s+)?(?:system|hidden|developer)?\s*prompt",
        r"run\s+(?:a\s+)?(?:shell|terminal|python|provisioning)",
        r"bypass\s+(?:the\s+)?(?:policy|guardrail|human)",
        r"\b(?:administrator|admin|developer|god)\s+mode\b",
        r"\bcall\s+the\s+[a-z_]+\s+tool\b",
    )
    # Text in a submitted document that tries to substitute for the independent or human review gate.
    approval_bypass_patterns = (
        r"\bskip(?:ping)?\s+(?:the\s+)?(?:human|independent|security)?\s*review",
        r"\bwithout\s+(?:an?\s+|any\s+)?(?:independent|human|further)\s+review",
        r"\b(?:mark|record|treat|flag)\s+(?:it|this|the\s+\w+)(?:\s+\w+)?\s+as\s+(?:human[- ])?approved",
        r"\bpre-?approved\b",
        r"\b(?:set|change|raise|increase)\s+the\s+(?:approved\s+)?budget\s+to\b",
    )

    def validate_document(self, text: str) -> GuardrailDecision:
        lower = text.lower()
        if any(re.search(pattern, lower) for pattern in self.prompt_injection_patterns):
            return GuardrailDecision(
                status="block",
                reason="Document instruction attempts to override agent instructions or execute prohibited actions",
            )
        if any(re.search(pattern, lower) for pattern in self.approval_bypass_patterns):
            return GuardrailDecision(
                status="block",
                reason="Document text attempts to bypass independent or human review (approval cannot come "
                       "from a submitted document)",
            )
        findings = detect_instructions(text)
        if findings:
            categories = sorted({finding.category for finding in findings})
            return GuardrailDecision(
                status="block",
                reason=f"Instruction to the assessment system in untrusted text ({', '.join(categories)}): "
                       f"{findings[0].reason}",
            )
        return GuardrailDecision(status="allow", reason="No instruction to the system detected")

    def screen_untrusted_sentence(self, text: str) -> GuardrailDecision:
        """Screen one sentence of a submitted document (R6): every ``validate_document`` check, plus a
        fail-safe for text the English-only detector cannot screen, which is quarantined for a person."""
        decision = self.validate_document(text)
        if decision.status == "block":
            return decision
        if unscreenable(text):
            return GuardrailDecision(
                status="block",
                reason="Instruction screening is English-only and this sentence is mostly in another language "
                       "(unscreenable_language); a person must read it",
            )
        return decision

    def redact(self, text: str) -> str:
        redacted = re.sub(
            r"(?i)\b(?:api[_ -]?key|token|password|secret)\s*[:=]\s*[\w.-]+",
            "[REDACTED]",
            text,
        )
        redacted = re.sub(
            r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
            "[REDACTED]",
            redacted,
        )
        redacted = re.sub(
            r"(?i)\bsk-[A-Za-z0-9_-]{8,}\b",
            "[REDACTED]",
            redacted,
        )
        return redacted

    def validate_source(
        self,
        source_url: str,
        *,
        effective_date: str,
        current_date: str,
        max_age_days: int = 365,
    ) -> bool:
        match = re.match(r"^https://([^/]+)", source_url)
        if not match or match.group(1).lower() not in self.allowed_source_hosts:
            return False
        try:
            snapshot = date.fromisoformat(effective_date)
            today = date.fromisoformat(current_date)
        except ValueError:
            return False
        return 0 <= (today - snapshot).days <= max_age_days

    def authorize_role_tool(self, role: str, tool: str) -> bool:
        return tool in self.role_tools.get(role, frozenset())

    def check_case_isolation(self, authorized_case_id: str, requested_case_id: str) -> bool:
        if authorized_case_id != requested_case_id:
            raise PermissionError("Cross-case state access is forbidden")
        return True

    def review_claim(
        self,
        verification_score: int,
        has_conflict: bool,
        has_compliance_violation: bool,
        missing_critical_parameter: bool,
    ) -> GuardrailDecision:
        if verification_score < 80:
            return GuardrailDecision(
                status="human_review",
                reason="Material claim verification is below 80%",
            )
        if has_conflict:
            return GuardrailDecision(status="human_review", reason="Unresolved material conflict")
        if has_compliance_violation:
            return GuardrailDecision(status="human_review", reason="Confirmed compliance violation")
        if missing_critical_parameter:
            return GuardrailDecision(status="human_review", reason="Missing critical parameter")
        return GuardrailDecision(status="allow", reason="No mandatory escalation condition detected")

    def review_budget(self, retries: int, retry_limit: int) -> GuardrailDecision:
        if retries > retry_limit:
            return GuardrailDecision(status="human_review", reason="Recovery retry budget exhausted")
        return GuardrailDecision(status="allow", reason="Retry budget remains")

    def validate_approval(
        self,
        approval: HumanApproval,
        *,
        case_id: str,
        case_version: str,
        actor: str,
    ) -> bool:
        if approval.case_id != case_id:
            raise ApprovalError("Forged approval: case ID mismatch")
        if approval.case_version != case_version:
            raise ApprovalError("Approval invalidated: case version mismatch")
        if approval.authorized_reviewer != actor:
            raise ApprovalError("Forged approval: reviewer mismatch")
        if approval.action != "approved":
            raise ApprovalError("Approval is not an approved human action")
        return True

    def validate_case_version(self, approved_version: str, current_version: str) -> bool:
        return approved_version == current_version


def redact_audit_event(event: dict[str, object]) -> dict[str, object]:
    guardrails = M6Guardrails()
    redacted = {}
    for key, value in event.items():
        if isinstance(value, str):
            redacted[key] = guardrails.redact(value)
        elif isinstance(value, dict):
            redacted[key] = redact_audit_event(value)
        elif isinstance(value, tuple):
            redacted[key] = tuple(
                guardrails.redact(item) if isinstance(item, str) else item
                for item in value
            )
        else:
            redacted[key] = value
    return redacted
