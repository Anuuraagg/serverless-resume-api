"""HTTP response and API Gateway Lambda proxy event helpers."""

from __future__ import annotations

import json
from typing import Any

DEFAULT_CORS_HEADERS: dict[str, str] = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
    "Cache-Control": "no-store",
}


def api_response(
    status_code: int,
    body: dict[str, Any] | list[Any],
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a standard Amazon API Gateway Lambda proxy integration response."""
    headers = dict(DEFAULT_CORS_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(body),
    }


def error_response(status_code: int, error: str, message: str) -> dict[str, Any]:
    """Build a standardized JSON error response for API Gateway."""
    return api_response(
        status_code=status_code,
        body={
            "error": error,
            "message": message,
        },
    )


def get_query_param(event: dict[str, Any] | None, name: str) -> str | None:
    """Safely extract a query string parameter from an API Gateway proxy event."""
    if not isinstance(event, dict):
        return None
    params = event.get("queryStringParameters")
    if not isinstance(params, dict):
        return None
    value = params.get(name)
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def get_path_param(event: dict[str, Any] | None, name: str) -> str | None:
    """Safely extract a path parameter from an API Gateway proxy event."""
    if not isinstance(event, dict):
        return None
    params = event.get("pathParameters")
    if not isinstance(params, dict):
        return None
    value = params.get(name)
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None
