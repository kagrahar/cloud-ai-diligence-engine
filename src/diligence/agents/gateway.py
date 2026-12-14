"""Mandatory runtime guardrails in front of every R3 tool execution.

No agent calls a tool directly: each call goes through ToolGateway.call(), which runs these checks
before the tool executes and records the outcome (allowed or denied) in the audit log:

1. the tool is registered (no ad-hoc tools; no shell, REPL, network or provisioning tools exist);
2. the calling role is allowed to use it (least privilege, M6Guardrails.role_tools);
3. write operations are in the explicitly approved write policy (ToolPolicy.approved_write_tools);
4. arguments validate against the tool's typed schema (extra fields rejected);
5. a case_id argument matches the case the gateway is bound to (case isolation);
6. text arguments carry no instruction-injection pattern (M6Guardrails.validate_document);
7. the run's tool-call and time budgets are not exhausted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time
from typing import Any, Callable, Literal

from pydantic import BaseModel, ValidationError

from diligence.agents.state import AssessmentBudgets, ToolCallRecord
from diligence.safety.guardrails import M6Guardrails
from diligence.safety.policy import ToolPolicy

Operation = Literal["read", "write", "compute"]


class GuardrailViolation(PermissionError):
    """A tool call was denied before execution."""


class BudgetExhausted(RuntimeError):
    """The run's tool-call or time budget is used up."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    operation: Operation
    arguments: type[BaseModel]
    func: Callable[[BaseModel], Any]
    description: str = ""


@dataclass
class ToolGateway:
    case_id: str
    budgets: AssessmentBudgets
    write_policy: ToolPolicy
    guardrails: M6Guardrails = field(default_factory=M6Guardrails)
    clock: Callable[[], float] = time.monotonic
    started: float | None = None
    _tools: dict[str, ToolSpec] = field(default_factory=dict)
    _records: list[ToolCallRecord] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    prior_calls: int = 0

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"tool {spec.name} already registered")
        self._tools[spec.name] = spec

    @property
    def records(self) -> tuple[ToolCallRecord, ...]:
        with self._lock:
            return tuple(self._records)

    def records_since(self, seq: int) -> tuple[ToolCallRecord, ...]:
        with self._lock:
            return tuple(record for record in self._records if record.seq > seq)

    @property
    def calls_used(self) -> int:
        with self._lock:
            return self.prior_calls + sum(1 for record in self._records if record.allowed)

    def _record(self, agent: str, tool: str, operation: str, allowed: bool, reason: str,
                arguments: dict[str, Any], duration_ms: int = 0) -> ToolCallRecord:
        shown = {key: self.guardrails.redact(str(value))[:200] for key, value in arguments.items()}
        with self._lock:
            record = ToolCallRecord(seq=self.prior_calls + len(self._records) + 1, agent=agent, tool=tool,
                                    operation=operation, allowed=allowed, reason=reason, arguments=shown,
                                    duration_ms=duration_ms)
            self._records.append(record)
        return record

    def _deny(self, agent: str, tool: str, operation: str, reason: str, arguments: dict[str, Any]):
        self._record(agent, tool, operation, False, reason, arguments)
        raise GuardrailViolation(f"{agent} -> {tool}: {reason}")

    def call(self, agent: str, tool: str, **arguments: Any) -> Any:
        if self.started is None:
            self.started = self.clock()
        spec = self._tools.get(tool)
        if spec is None:
            self._deny(agent, tool, "compute", "tool is not registered", arguments)
        if not self.guardrails.authorize_role_tool(agent, tool):
            self._deny(agent, tool, spec.operation, f"role {agent} is not authorized for {tool}", arguments)
        if spec.operation == "write" and tool not in self.write_policy.approved_write_tools:
            self._deny(agent, tool, spec.operation, "write tool is not in the approved write policy", arguments)
        try:
            parsed = spec.arguments(**arguments)
        except ValidationError as error:
            self._deny(agent, tool, spec.operation, f"invalid arguments: {error.errors()[0]['msg']}", arguments)
        requested_case = arguments.get("case_id")
        if requested_case is not None and requested_case != self.case_id:
            self._deny(agent, tool, spec.operation, "cross-case access is forbidden", arguments)
        for key, value in arguments.items():
            if isinstance(value, str) and self.guardrails.validate_document(value).status == "block":
                self._deny(agent, tool, spec.operation, f"argument {key} contains an instruction-injection pattern",
                           arguments)
        if self.calls_used >= self.budgets.max_tool_calls:
            self._record(agent, tool, spec.operation, False, "tool-call budget exhausted", arguments)
            raise BudgetExhausted("tool-call budget exhausted")
        if self.clock() - self.started > self.budgets.max_seconds:
            self._record(agent, tool, spec.operation, False, "time budget exhausted", arguments)
            raise BudgetExhausted("time budget exhausted")
        began = time.monotonic()
        result = spec.func(parsed)
        self._record(agent, tool, spec.operation, True, "allowed", arguments,
                     int((time.monotonic() - began) * 1000))
        return result
