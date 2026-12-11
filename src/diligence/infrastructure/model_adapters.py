class ScriptedModelAdapter:
    """Deterministic offline model adapter for M1 smoke tests."""

    def complete(self, prompt: str) -> str:
        if "workload" in prompt.lower():
            return "SCRIPTED: workload parsed; evidence and calculation tools are not invoked in M1."
        return "SCRIPTED: no autonomous action requested."
