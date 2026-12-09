"""Custom exceptions used throughout EcoTrack."""


class EcoTrackError(Exception):
    """Base exception for all EcoTrack-specific errors."""


class InvalidInputError(EcoTrackError, ValueError):
    """Raised when user-provided activity data is invalid."""


class FactorNotFoundError(EcoTrackError):
    """Raised when an emission factor cannot be found."""


class DatabaseError(EcoTrackError):
    """Wrap low-level sqlite3 failures in an EcoTrack-specific exception."""
