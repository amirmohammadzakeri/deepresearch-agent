"""Typed engine errors mapped to the SRS exit codes (PLAN §18.7)."""
from __future__ import annotations


class EngineError(Exception):
    exit_code = 1
    code = "INTERNAL_FAILURE"

    def __init__(self, message: str, details: dict | None = None, remediation: str = ""):
        super().__init__(message)
        self.details = details or {}
        self.remediation = remediation


class UsageError(EngineError):
    exit_code, code = 2, "USAGE_OR_CONFIG_ERROR"


class ConflictError(EngineError):
    exit_code, code = 3, "PRECONDITION_OR_STATE_CONFLICT"


class BlockedError(EngineError):
    exit_code, code = 4, "BLOCKED_AWAITING_HUMAN_ACTION"


class BudgetExhaustedError(EngineError):
    exit_code, code = 5, "BUDGET_OR_CAP_REACHED"


class ProviderError(EngineError):
    exit_code, code = 6, "PROVIDER_NETWORK_OR_QUOTA_FAILURE"


class ExportRefusedError(EngineError):
    exit_code, code = 7, "EXPORT_REFUSED"
