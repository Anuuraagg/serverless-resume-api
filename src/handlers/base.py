"""Shared execution wrapper for Lambda handlers."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from http_utils import api_response, error_response
from resume_service import ResumeDataError, ResumeNotFoundError, ResumeService, build_default_service

logger = logging.getLogger(__name__)


def execute_handler(
    event: dict[str, Any] | None,
    action: Callable[[ResumeService, dict[str, Any]], tuple[Any, str] | dict[str, Any]],
    service: ResumeService | None = None,
) -> dict[str, Any]:
    """Execute a resume handler action with consistent error mapping and response headers."""
    resolved_event = event if isinstance(event, dict) else {}
    resolved_service = service or build_default_service()

    try:
        result = action(resolved_service, resolved_event)
    except ResumeNotFoundError as exc:
        return error_response(404, "NotFound", str(exc))
    except (ResumeDataError, ValueError) as exc:
        logger.exception("Resume data error while handling request")
        return error_response(500, "ResumeDataError", str(exc))
    except Exception as exc:  # pragma: no cover - defensive safeguard
        logger.exception("Unhandled error in Lambda handler")
        return error_response(500, "InternalServerError", f"Unexpected error: {exc}")

    if isinstance(result, tuple) and len(result) == 2:
        payload, source = result
        return api_response(
            200,
            payload,
            extra_headers={"X-Resume-Source": source},
        )

    return api_response(200, result)
