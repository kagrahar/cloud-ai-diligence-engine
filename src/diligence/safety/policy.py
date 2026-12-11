from dataclasses import dataclass


@dataclass(frozen=True)
class ToolPolicy:
    approved_read_tools: frozenset[str] = frozenset({"evidence_lookup", "case_read"})
    approved_write_tools: frozenset[str] = frozenset()


class PolicyViolation(Exception):
    pass


def authorize_tool(tool_name: str, operation: str, policy: ToolPolicy | None = None) -> None:
    policy = policy or ToolPolicy()
    if operation == "read" and tool_name in policy.approved_read_tools:
        return
    if operation == "write" and tool_name in policy.approved_write_tools:
        return
    raise PolicyViolation(
        f"Tool '{tool_name}' is not approved for '{operation}' operations in M1"
    )
