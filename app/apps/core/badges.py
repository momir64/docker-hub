from django.db import models


class Badge(models.TextChoices):
    OFFICIAL = "OFFICIAL", "Docker Official Image"
    VERIFIED_PUBLISHER = "VERIFIED_PUBLISHER", "Verified Publisher"
    SPONSORED_OSS = "SPONSORED_OSS", "Sponsored OSS"


def badges_for(obj):
    if getattr(obj, "is_official", False):
        return [Badge.OFFICIAL]
    publisher = (obj.owner_user or obj.owner_org) if hasattr(obj, "owner_user") else obj
    flags = (
        (publisher.verified_publisher, Badge.VERIFIED_PUBLISHER),
        (publisher.sponsored_oss, Badge.SPONSORED_OSS),
    )
    return [badge for enabled, badge in flags if enabled]
