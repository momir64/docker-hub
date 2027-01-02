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

# The first one is the default. The last field makes the order complete, so pages never repeat a tag.
TAG_ORDERS = {
    "newest": ("-pushed_at", "-pk"),
    "oldest": ("pushed_at", "pk"),
    "name": ("name",),
    "size": ("-size_bytes", "name"),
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
        """`owner` is a username or the namespace of an organization, a filter that is left out changes nothing."""
        repos = self
        if q:
            repos = repos.filter(name__icontains=q)
        if owner:
            repos = repos.filter(Q(owner_user__username=owner) | Q(owner_org__namespace=owner))
        if visibility:
            repos = repos.filter(visibility=visibility)
        return repos

    def with_badge(self, *badges):
        return self.filter(reduce(or_, (BADGE_CONDITIONS[badge] for badge in badges), Q()))

    def starred_by(self, user):
        # A subquery instead of a join, so with_star_count still counts the stars of everybody.
        return self.filter(pk__in=user.stars.values("repository"))

    def with_star_count(self):
        return self.annotate(star_count=Count("stars", distinct=True))


class TagQuerySet(models.QuerySet):
    def filtered(self, *, q=""):
        return self.filter(name__icontains=q) if q else self

    def sorted_by(self, sort="newest"):
        """`sort` is a key of TAG_ORDERS."""
        return self.order_by(*TAG_ORDERS[sort])
