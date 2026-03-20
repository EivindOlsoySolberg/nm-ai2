from typing import Any, Dict, Optional


class TripletexAgentError(RuntimeError):
    """Base class for domain-specific agent failures."""


class AttachmentProcessingError(TripletexAgentError):
    """Raised when an attachment cannot be decoded or parsed safely."""


class LlmPlanningError(TripletexAgentError):
    """Raised when the LLM interpreter returns invalid or unusable output."""


class PlanValidationError(TripletexAgentError):
    """Raised when a generated execution plan is inconsistent or unsupported."""


class ExecutionStepError(TripletexAgentError):
    """Raised when a single execution step fails in a non-retryable way."""

    def __init__(self, step_id: str, message: str) -> None:
        super().__init__(message)
        self.step_id = step_id


class TripletexApiError(TripletexAgentError):
    """Structured Tripletex API failure."""

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        details: Optional[Dict[str, Any]] = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.details = details or {}
        self.retryable = retryable
