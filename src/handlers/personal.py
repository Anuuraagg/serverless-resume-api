"""AWS Lambda handler for GET /personal."""

from __future__ import annotations

from typing import Any

from handlers.base import execute_handler
from resume_service import ResumeService


def lambda_handler(
    event: dict[str, Any] | None,
    context: Any = None,
    service: ResumeService | None = None,
) -> dict[str, Any]:
    """Return personal profile information from the resume dataset."""
    return execute_handler(
        event=event,
        action=lambda svc, _evt: svc.get_personal(),
        service=service,
    )
