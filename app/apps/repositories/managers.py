from functools import reduce
from operator import or_

from django.db import models
from django.db.models import Count, Q

from apps.core.badges import Badge
from apps.repositories.enums import Visibility

BADGE_CONDITIONS = {
    Badge.OFFICIAL: Q(is_official=True),
    Badge.VERIFIED_PUBLISHER: Q(owner_user__verified_publisher=True) | Q(owner_org__verified_publisher=True),
    Badge.SPONSORED_OSS: Q(owner_user__sponsored_oss=True) | Q(owner_org__sponsored_oss=True),
}


class RepositoryQuerySet(models.QuerySet):
    def public(self):
        return self.filter(visibility=Visibility.PUBLIC)

    def official(self):
        return self.filter(is_official=True)

    def belonging_to(self, user):
        """Repositories of the user and of the organizations the user is a member of, whatever the access."""
        return self.filter(Q(owner_user=user) | Q(owner_org__in=user.memberships.values("organization")))

    def filtered(self, *, q="", owner=None, visibility=""):
        """`owner` is a username or an organization name, a filter that is left out changes nothing."""
        repos = self
        if q:
            repos = repos.filter(name__icontains=q)
        if owner:
            repos = repos.filter(Q(owner_user__username=owner) | Q(owner_org__name=owner))
        if visibility:
            repos = repos.filter(visibility=visibility)
        return repos

    def with_badge(self, *badges):
        return self.filter(reduce(or_, (BADGE_CONDITIONS[badge] for badge in badges), Q()))

    def with_star_count(self):
        return self.annotate(star_count=Count("stars", distinct=True))
