"""Errors and exit codes shared by the ds.py modules.

Exit codes: 0 ok, 2 API or network error, 3 missing API key, 64 bad usage.
"""

from __future__ import annotations

EXIT_OK, EXIT_API, EXIT_KEY, EXIT_USAGE = 0, 2, 3, 64


class CliError(Exception):
    """Base class: carries the exit code and the exact stderr line."""

    exit_code = EXIT_API

    def message(self) -> str:
        """The single line printed to stderr."""
        return f"error: {self}"


class ApiError(CliError):
    """API or network failure; the server's own wording is kept."""

    exit_code = EXIT_API

    def __init__(
        self,
        message: str,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        # Seconds the server asked us to wait, from a delta-seconds Retry-After.
        self.retry_after = retry_after


class UsageError(CliError):
    """Bad arguments or an unusable local file."""

    exit_code = EXIT_USAGE


class MissingKeyError(CliError):
    """DEEPSEEK_API_KEY is unset; printed bare, without the `error:` prefix."""

    exit_code = EXIT_KEY

    def message(self) -> str:
        return str(self)
