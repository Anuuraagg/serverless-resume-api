"""AWS Lambda handler for GET /education and GET /education/{id}."""

from __future__ import annotations

from typing import Any

from handlers.base import execute_handler
from http_utils import get_path_param, get_query_param
from resume_service import ResumeService


def lambda_handler(
    event: dict[str, Any] | None,
    context: Any = None,
    service: ResumeService | None = None,
) -> dict[str, Any]:
    """Return education history records, optionally filtered by id or institution."""

    def _action(svc: ResumeService, evt: dict[str, Any]) -> tuple[Any, str]:
        item_id = get_path_param(evt, "id")
        institution = get_query_param(evt, "institution")
        items, source = svc.get_education(institution=institution, item_id=item_id)
        if item_id:
            return items, source
        return {"count": len(items), "education": items}, source

    return execute_handler(event=event, action=_action, service=service)
