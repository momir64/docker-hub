"""Who may open the pages of an organization.

| Actor                          | Pages for members | Pages for the owner |
|--------------------------------|-------------------|---------------------|
| Anonymous                      | login             | login               |
| Owner                          | yes               | yes                 |
| Member                         | yes               | 403                 |
| Anybody else, admins included  | 404               | 404                 |
"""

import logging

from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.organizations.models import Organization

logger = logging.getLogger(__name__)


def require_member(user, organization, action):
    """Raises 404, somebody outside may not know that the organization exists."""
    if not organization.memberships.filter(user=user).exists():
        _log_denied(user, organization, action)
        raise Http404


def require_owner(user, organization, action):
    """Raises 404 for somebody outside and 403 for a member who is not the owner."""
    require_member(user, organization, action)
    if organization.owner_id != user.pk:
        _log_denied(user, organization, action)
        raise PermissionDenied


def _log_denied(user, organization, action):
    logger.warning(
        "Denied action", extra={"user": user.username, "org": organization.namespace, "action": action}
    )


class OrganizationMemberMixin(AccessMixin):
    """Loads the organization of the URL into `self.organization` and checks the user. Must be the first base class."""

    require_access = staticmethod(require_member)

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.organization = get_object_or_404(Organization, namespace=kwargs["namespace"])
        self.require_access(request.user, self.organization, action=request.resolver_match.url_name)
        return super().dispatch(request, *args, **kwargs)


class OrganizationOwnerMixin(OrganizationMemberMixin):
    require_access = staticmethod(require_owner)
