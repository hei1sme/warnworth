"""Score early warnings by what they are worth: exposure covered, notice given, interruptions caused."""

from .compare import compare
from .core import Rules, Score, find_events, issue, protected, risk, score, trigger_for_budget

__version__ = "0.1.0"
__all__ = ["Rules", "Score", "compare", "find_events", "issue", "protected", "risk", "score", "trigger_for_budget"]
