"""
StateGuard — the reliability layer between AI agents and their MCP tools.

Quickstart::

    from stateguard import ContractGuard
    from pydantic import BaseModel

    class Weather(BaseModel):
        temperature: float
        humidity: int

    guard = ContractGuard.with_pydantic()
    result = guard.repair(Weather, {"temp_celsius": 31.5, "humidity": 80})
    # result.status -> RepairStatus.SUCCESS
    # result.repaired_output -> Weather(temperature=31.5, humidity=80)
"""

from typing import TYPE_CHECKING, Any

from stateguard.core.errors.results import (
    RepairAttempt,
    RepairResult,
    RepairStatus,
    ValidationResult,
)
from stateguard.core.errors.violations import (
    ContractViolation,
    ViolationSeverity,
    ViolationType,
)
from stateguard.core.models.config import GuardConfig, RepairConfig
from stateguard.guard import ContractGuard
from stateguard.logging.repair_history import RepairHistoryRecorder

if TYPE_CHECKING:
    from stateguard.in_code import guarded

__version__ = "0.6.0"

__all__ = [
    "__version__",
    # In front of an MCP server that your own code starts
    "guarded",
    # Guard
    "ContractGuard",
    # Results
    "RepairResult",
    "RepairStatus",
    "ValidationResult",
    "RepairAttempt",
    # Violations
    "ContractViolation",
    "ViolationType",
    "ViolationSeverity",
    # Config
    "GuardConfig",
    "RepairConfig",
    # Local repair history (optional)
    "RepairHistoryRecorder",
]


def __getattr__(name: str) -> Any:
    # Only when asked for: it needs what the relay, which starts with every server, does not.
    if name == "guarded":
        from stateguard.in_code import guarded  # noqa: PLC0415

        return guarded
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
