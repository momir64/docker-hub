"""Who may do what with a repository. Every other module asks here instead of comparing owners itself.

| Actor                                       | Public repo          | Private repo         |
|---------------------------------------------|----------------------|----------------------|
| Anonymous                                   | READ                 | NONE                 |
| Regular user, personal repo of someone else | READ                 | NONE                 |
| Owner of a personal repo                    | ADMIN                | ADMIN                |
| Organization owner                          | ADMIN                | ADMIN                |
| Organization member without a grant         | READ                 | NONE                 |
| Team grant READ / WRITE / ADMIN             | READ / WRITE / ADMIN | READ / WRITE / ADMIN |
| Creator of an org repo, still a member      | ADMIN                | ADMIN                |
| Non-member of the organization              | READ                 | NONE                 |
| Admin or super admin, official repo         | ADMIN                | ADMIN                |
| Admin or super admin, any other repo        | READ                 | NONE                 |
| Anyone else, official repo                  | READ                 | NONE                 |

The highest grant of the user's teams wins. READ is view and pull, WRITE adds push and deleting tags,
ADMIN adds editing the settings and deleting the repository.
"""

import logging

from django.core.exceptions import PermissionDenied
from django.db.models import Max, Q
from django.http import Http404

from apps.organizations.models import Membership
from apps.repositories.enums import AccessLevel, Visibility
from apps.repositories.models import Repository, TeamRepositoryPermission

logger = logging.getLogger(__name__)

# True gives every organization member READ on every repository of the organization.
ORG_MEMBERS_READ_ALL = False


def get_access(user, repo):
    """Load `repo` with select_related("owner_org") to avoid an extra query."""
    base = AccessLevel.READ if repo.visibility == Visibility.PUBLIC else AccessLevel.NONE
    if not user.is_authenticated:
        return base
    if user.is_admin:
        return AccessLevel.ADMIN if repo.is_official else base
    if repo.is_official:
        return base
    if repo.owner_user_id:
        return AccessLevel.ADMIN if repo.owner_user_id == user.pk else base
    return max(base, _organization_access(user, repo))


def visible_to(user):
    """Exactly the repositories for which `get_access` is at least READ."""
    visible = Q(visibility=Visibility.PUBLIC)
    if user.is_authenticated:
        if user.is_admin:
            visible |= Q(is_official=True)
        else:
            visible |= Q(owner_user=user) | Q(owner_org__owner=user) | _visible_to_member(user)
    return Repository.objects.filter(visible).distinct()


def can_view(user, repo):
    return get_access(user, repo) >= AccessLevel.READ


def can_push(user, repo):
    return get_access(user, repo) >= AccessLevel.WRITE


def can_manage(user, repo):
    return get_access(user, repo) == AccessLevel.ADMIN


def require_access(user, repo, level):
    """Return the access of the user when it is at least `level`.

    Raise 404 when the user may not know the repository exists, 403 when they see it but need a higher level.
    """
    access = get_access(user, repo)
    if access >= level:
        return access
    logger.warning(
        "Access denied",
        extra={"user": user.get_username(), "repo": repo.registry_path, "required_access": AccessLevel(level).name},
    )
    if access == AccessLevel.NONE:
        raise Http404
    raise PermissionDenied


def _organization_access(user, repo):
    if repo.owner_org.owner_id == user.pk:
        return AccessLevel.ADMIN
    if not Membership.objects.filter(user=user, organization_id=repo.owner_org_id).exists():
        return AccessLevel.NONE
    if repo.created_by_id == user.pk:
        return AccessLevel.ADMIN
    grants = TeamRepositoryPermission.objects.filter(repository=repo, team__memberships__user=user)
    highest = AccessLevel(grants.aggregate(highest=Max("access"))["highest"] or AccessLevel.NONE)
    return max(highest, AccessLevel.READ) if ORG_MEMBERS_READ_ALL else highest


def _visible_to_member(user):
    # Subqueries instead of joins, so a user in several teams does not multiply the rows.
    member = Q(owner_org__in=Membership.objects.filter(user=user).values("organization"))
    if ORG_MEMBERS_READ_ALL:
        return member
    granted = TeamRepositoryPermission.objects.filter(team__memberships__user=user).values("repository")
    return member & (Q(created_by=user) | Q(pk__in=granted))
