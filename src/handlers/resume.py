"""AWS Lambda handler for GET /resume and GET /health."""

from __future__ import annotations

from typing import Any

from handlers.base import execute_handler
from resume_service import ResumeService


def lambda_handler(
    event: dict[str, Any] | None,
    context: Any = None,
    service: ResumeService | None = None,
) -> dict[str, Any]:
    """Return the full resume payload or service health status."""

    def _action(svc: ResumeService, evt: dict[str, Any]) -> tuple[Any, str] | dict[str, Any]:
        path = str(evt.get("path") or evt.get("resource") or "").rstrip("/").lower()
        if path.endswith("/health"):
            return svc.get_health()
        return svc.get_full_resume()

    return execute_handler(event=event, action=_action, service=service)
