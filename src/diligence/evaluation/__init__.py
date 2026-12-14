"""R5 independent evaluation: inputs, three execution modes, label-isolated scoring and release gate."""

from .release import ReleaseDecision, evaluate_release

__all__ = ["ReleaseDecision", "evaluate_release"]
