"""Domain exceptions for filemanager."""


class FileManagerError(Exception):
    """Base exception mapped to an HTTP error status."""

    status_code = 400


class InvalidPathError(FileManagerError):
    """Raised when a path or entry name is malformed or escapes the root."""

    status_code = 400


class PermissionDeniedError(FileManagerError):
    """Raised when an operation is forbidden (e.g. read-only mode)."""

    status_code = 403


class EntryNotFoundError(FileManagerError):
    """Raised when a requested file or directory does not exist."""

    status_code = 404


class EntryConflictError(FileManagerError):
    """Raised when a target file or directory already exists."""

    status_code = 409


class FileTooLargeError(FileManagerError):
    """Raised when a file or archive exceeds configured size/count limits."""

    status_code = 413


class TransferError(FileManagerError):
    """Raised when a transfer cannot complete or recover."""

    status_code = 500

    def __init__(self, message, *, completed=False):
        super().__init__(message)
        self.completed = completed


class UnsupportedOperationError(FileManagerError):
    """Raised when an action is invalid for the target entry type or format."""

    status_code = 400
