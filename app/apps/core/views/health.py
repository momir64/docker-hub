from django.db import connection
from django.http import HttpResponse, HttpResponseServerError


def health(request):
    try:
        connection.ensure_connection()
    except Exception:
        return HttpResponseServerError("database unavailable", content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")
