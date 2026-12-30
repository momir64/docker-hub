"""Who may open the pages of an organization.

| Actor                          | Organization page | Pages for members | Pages for the owner |
|--------------------------------|-------------------|-------------------|---------------------|
| Anonymous                      | yes               | login             | login               |
| Owner                          | yes               | yes               | yes                 |
| Member                         | yes               | yes               | 403                 |
| Anybody else, admins included  | yes               | 403               | 403                 |
"""

import logging

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from apps.organizations.models import Organization

logger = logging.getLogger(__name__)


def is_member(user, organization):
    return user.is_authenticated and organization.memberships.filter(user=user).exists()


def require_member(user, organization, action):
    """Raises 403 and not 404, the organization itself is public."""
    if not is_member(user, organization):
        _log_denied(user, organization, action)
        raise PermissionDenied


def require_owner(user, organization, action):
    if organization.owner_id != user.pk:
        _log_denied(user, organization, action)
        raise PermissionDenied


def _log_denied(user, organization, action):
    logger.warning(
        "Denied action", extra={"user": user.username, "org": organization.namespace, "action": action}
    )


class OrganizationMixin:
    """Loads the organization of the URL into `self.organization`, for everyone. Must be the first base class."""

    require_access = None

    def dispatch(self, request, *args, **kwargs):
        self.organization = get_object_or_404(Organization, namespace=kwargs["namespace"])
        if self.require_access:
            self.require_access(request.user, self.organization, action=request.resolver_match.url_name)
        return super().dispatch(request, *args, **kwargs)


class OrganizationMemberMixin(LoginRequiredMixin, OrganizationMixin):
    require_access = staticmethod(require_member)


class OrganizationOwnerMixin(OrganizationMemberMixin):
    require_access = staticmethod(require_owner)
