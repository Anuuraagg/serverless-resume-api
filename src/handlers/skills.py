"""AWS Lambda handler for GET /skills and GET /skills/{category}."""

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
    """Return skills grouped by category or a specific skill category."""

    def _action(svc: ResumeService, evt: dict[str, Any]) -> tuple[Any, str]:
        category = get_path_param(evt, "category") or get_query_param(evt, "category")
        skills_payload, source = svc.get_skills(category=category)
        if category:
            return skills_payload, source
        return {
            "categories": list(skills_payload.keys()),
            "skills": skills_payload,
        }, source

    return execute_handler(event=event, action=_action, service=service)
