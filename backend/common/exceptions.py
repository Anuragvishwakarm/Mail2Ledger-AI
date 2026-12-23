"""
One error shape for the whole API:

    {"error": {"code": "...", "message": "...", "details": {...}}}

The frontend can rely on this for every 4xx/5xx returned by DRF.
"""

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def _first_message(detail):
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict) and detail:
        return _first_message(next(iter(detail.values())))
    return str(detail)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        message = _first_message(exc.detail)
        details = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
    else:
        detail = getattr(exc, "detail", response.data)
        code = getattr(detail, "code", None) or getattr(exc, "default_code", "error")
        message = str(detail) if not isinstance(detail, (dict, list)) else _first_message(detail)
        details = {}
        if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
            details = {"retry_after_seconds": int(exc.wait)}

    if response.status_code == status.HTTP_404_NOT_FOUND:
        code, message = "not_found", "Not found."

    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response


def error_response(code, message, http_status, details=None):
    return Response({"error": {"code": code, "message": message, "details": details or {}}}, status=http_status)
