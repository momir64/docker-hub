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

    def with_badge(self, *badges):
        return self.filter(reduce(or_, (BADGE_CONDITIONS[badge] for badge in badges), Q()))

    def with_star_count(self):
        return self.annotate(star_count=Count("stars", distinct=True))
