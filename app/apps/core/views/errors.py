from django.http import HttpResponseServerError
from django.shortcuts import render
from django.template.loader import render_to_string


def handler403(request, exception):
    return render(request, "common/errors/403.html", status=403)


def csrf_failure(request, reason=""):
    return render(request, "common/errors/403.html", status=403)


def handler404(request, exception):
    return render(request, "common/errors/404.html", status=404)


def handler500(request):
    # Rendered without the request: the user, the session and the messages need the database, which may be down
    return HttpResponseServerError(render_to_string("common/errors/500.html"))
