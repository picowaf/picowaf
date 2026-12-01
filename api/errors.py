"""Greske HTTP sloja."""

from __future__ import annotations

from typing import Any, Optional


class ApiError(Exception):
    """Greska koja se vraca klijentu kao JSON `{"error": ...}`."""

    def __init__(self, status: int, message: str, details: Optional[Any] = None):
        self.status = status
        self.message = message
        self.details = details
        super().__init__(message)
