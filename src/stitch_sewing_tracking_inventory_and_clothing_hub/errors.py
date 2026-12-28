"""Typed application errors used by the service and HTTP boundaries."""


class StitchError(Exception):
    """Base class for expected application errors."""


class ValidationError(StitchError, ValueError):
    """Raised when an input violates a business rule."""


class NotFoundError(StitchError, LookupError):
    """Raised when a requested domain object does not exist."""


class ConflictError(StitchError):
    """Raised when a state transition or unique constraint conflicts."""


class AuthenticationError(StitchError):
    """Raised when an API request has no valid credentials."""
