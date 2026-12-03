"""Domain-specific errors with user-facing messages."""


class ValidatorError(Exception):
    """Base exception for expected validation-pipeline failures."""


class ConfigurationError(ValidatorError):
    """Raised when the validation rules configuration is invalid."""


class InputDataError(ValidatorError):
    """Raised when an input file violates the documented data contract."""


class PersistenceError(ValidatorError):
    """Raised when run history cannot be safely read or written."""


class RunNotFoundError(ValidatorError):
    """Raised when a requested validation run does not exist."""


class ValidationResultNotFoundError(ValidatorError):
    """Raised when a requested persisted validation result does not exist."""


class ReviewNotRequiredError(ValidatorError):
    """Raised when a disposition targets a result without human review."""


class IdempotencyConflictError(ValidatorError):
    """Raised when an idempotency key is reused for a different request."""
