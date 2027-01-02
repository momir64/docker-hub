from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.http import Http404

from apps.accounts.models import Role
from apps.core.namespaces import validate_namespace_format, validate_repository_name
from apps.repositories.access import can_push, can_view
from apps.repositories.lookups import get_repository

REPOSITORY = "repository"


@dataclass(frozen=True)
class Scope:
    """What a client asks for, one entry of the `access` claim."""

    type: str
    name: str
    actions: tuple[str, ...]

    def as_claim(self, actions=None):
        return {"type": self.type, "name": self.name, "actions": list(self.actions if actions is None else actions)}


def parse_scope(text):
    """`repository:alice/app:pull,push` as a `Scope`, None when it is malformed."""
    kind, _, rest = text.partition(":")
    name, _, actions = rest.rpartition(":")
    actions = tuple(dict.fromkeys(action for action in actions.split(",") if action))
    if not (kind and name and actions):
        return None
    return Scope(type=kind, name=name, actions=actions)


def split_name(name):
    """`alice/app` as ("alice", "app"), `nginx` as (None, "nginx"). None when no repository can have this name."""
    owner, slash, repository = name.rpartition("/")
    try:
        if slash:
            validate_namespace_format(owner)
        validate_repository_name(repository)
    except ValidationError:
        return None
    return owner or None, repository


def allowed_actions(user, scope):
    """The requested actions the user may do, in the requested order. Only `pull` and `push` are ever allowed."""
    parts = split_name(scope.name) if scope.type == REPOSITORY else None
    if parts is None:
        return []
    owner, name = parts
    try:
        repo = get_repository(owner=owner, name=name)
    except Http404:
        allowed = {"pull", "push"} if _creates_by_push(user, owner) else set()
    else:
        allowed = {action for action, check in (("pull", can_view), ("push", can_push)) if check(user, repo)}
    return [action for action in scope.actions if action in allowed]


def _creates_by_push(user, owner):
    """The first push creates a repository in the user's own namespace or in one of their organizations."""
    if owner is None or not user.is_authenticated or user.role != Role.USER:
        return False
    return owner == user.username or user.memberships.filter(organization__namespace=owner).exists()
