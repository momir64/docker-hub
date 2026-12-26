from django.shortcuts import redirect
from django.urls import Resolver404, resolve

ALLOWED_WHILE_FORCED = {
    "url_names": frozenset({
        "accounts:password_change",
        "accounts:logout",
        "core:health",
        "registry:token",
        "registry:events",
    }),
    "path_prefixes": ("/static/", "/media/"),
}


def is_allowed(path):
    if path.startswith(ALLOWED_WHILE_FORCED["path_prefixes"]):
        return True
    try:
        return resolve(path).view_name in ALLOWED_WHILE_FORCED["url_names"]
    except Resolver404:
        return False


class ForcePasswordChangeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not is_allowed(request.path_info) and getattr(request.user, "must_change_password", False):
            return redirect("accounts:password_change")
        return self.get_response(request)
