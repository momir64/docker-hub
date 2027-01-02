import base64
import logging

from django.contrib.auth import authenticate
from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from apps.registry.scopes import allowed_actions, parse_scope
from apps.registry.tokens import TOKEN_LIFETIME, sign_token

logger = logging.getLogger(__name__)

WRONG_CREDENTIALS = "Wrong username, email or password."
PASSWORD_CHANGE_REQUIRED = "Sign in to the website and change your password first."
UNSUPPORTED_GRANT = "Only the password grant is supported."
MAX_LOGGED_LENGTH = 254


class TokenDenied(Exception):
    """The message is the reason the Docker CLI prints."""


@method_decorator([csrf_exempt, never_cache, sensitive_post_parameters("password")], name="dispatch")
class TokenView(View):
    """Tells the registry what the Docker client may do. The session of a browser plays no role here."""

    http_method_names = ["get", "post"]

    @sensitive_variables()
    def get(self, request):
        header = request.headers.get("Authorization")
        if header is None:
            return self.issue(AnonymousUser(), request.GET)
        return self.answer(_basic_credentials(header), request.GET)

    @sensitive_variables()
    def post(self, request):
        """The OAuth2 password grant, used by Docker with the containerd image store."""
        if request.POST.get("grant_type") != "password":
            return JsonResponse({"error": "unsupported_grant_type", "details": UNSUPPORTED_GRANT}, status=400)
        credentials = request.POST.get("username", ""), request.POST.get("password", "")
        return self.answer(credentials, request.POST)

    @sensitive_variables()
    def answer(self, credentials, params):
        try:
            user = self.authenticate(*(credentials or ("", "")))
        except TokenDenied as error:
            return JsonResponse({"details": str(error)}, status=401)
        return self.issue(user, params)

    @sensitive_variables()
    def authenticate(self, username, password):
        # PostgreSQL refuses a NUL character in a query.
        user = None if "\0" in username else authenticate(self.request, username=username, password=password)
        if user is None:
            reason = WRONG_CREDENTIALS
        elif user.must_change_password:
            reason, username = PASSWORD_CHANGE_REQUIRED, user.username
        else:
            return user
        logger.warning("Registry token denied", extra={"user": username[:MAX_LOGGED_LENGTH], "reason": reason})
        raise TokenDenied(reason)

    def issue(self, user, params):
        issued_at = timezone.now()
        username = user.get_username()
        access = [_grant(user, scope) for scope in _requested_scopes(params)]
        token = sign_token(username, access)
        for claim in access:
            if claim["actions"]:
                logger.info("Registry token issued", extra=_log_fields(username, claim["name"], claim["actions"]))
        if not access:
            logger.info("Registry token issued", extra={"user": username})
        return JsonResponse(
            {
                "token": token,
                "access_token": token,
                "expires_in": TOKEN_LIFETIME,
                "issued_at": issued_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        )


def _requested_scopes(params):
    """GET repeats the parameter, POST separates the scopes by spaces. Malformed ones are ignored."""
    texts = [text for value in params.getlist("scope") for text in value.split()]
    return [scope for scope in map(parse_scope, texts) if scope]


def _grant(user, scope):
    actions = allowed_actions(user, scope)
    denied = [action for action in scope.actions if action not in actions]
    if denied:
        logger.warning("Registry access denied", extra=_log_fields(user.get_username(), scope.name, denied))
    return scope.as_claim(actions)


def _log_fields(username, repo, actions):
    """Repository and actions come from the client and can have any length."""
    return {
        "user": username,
        "repo": repo[:MAX_LOGGED_LENGTH],
        "actions": ",".join(actions)[:MAX_LOGGED_LENGTH],
    }


def _basic_credentials(header):
    """(username, password), None when the header is not valid Basic authentication."""
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        username, colon, password = base64.b64decode(value.strip(), validate=True).decode().partition(":")
    except ValueError:
        return None
    return (username, password) if colon else None
