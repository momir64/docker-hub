import logging
import time

from django import db
from django.conf import settings

from apps.core.json_logging import current_user

logger = logging.getLogger(__name__)

HEALTH_PATH = "/health/"


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.perf_counter()
        token = current_user.set("-")
        try:
            response = self.get_response(request)
            if response.status_code >= 500 or not _is_skipped(request.path):
                _log_request(request, response, time.perf_counter() - started)
            return response
        finally:
            current_user.reset(token)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not _is_skipped(request.path):
            current_user.set(_username(request))


def _is_skipped(path):
    return path == HEALTH_PATH or path.startswith((settings.STATIC_URL, settings.MEDIA_URL))


def _log_request(request, response, seconds):
    status = response.status_code
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    fields = {
        "method": request.method,
        "path": request.path,
        "status": status,
        "duration_ms": round(seconds * 1000),
        "user": _username(request),
        "client_ip": _client_ip(request),
    }
    logger.log(level, "%s %r %s", request.method, request.path, status, extra=fields)


def _username(request):
    try:
        return request.user.get_username() or "-"
    except (AttributeError, db.Error):
        return "-"


def _client_ip(request):
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return request.headers.get("X-Real-IP") or forwarded or request.META.get("REMOTE_ADDR", "")
