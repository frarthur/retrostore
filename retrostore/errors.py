"""Shared exception types."""

from __future__ import annotations


class JobCancelledError(Exception):
    """Raised inside a worker when the current job has been cancelled."""


class DownloadError(Exception):
    """Download/verification failure with a stable error code and French message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class IncompatibleIpaError(Exception):
    """The downloaded IPA cannot run on the target 32-bit iOS 9 device."""

    code = "incompatible_ipa"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
