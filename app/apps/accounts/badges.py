import logging

from apps.accounts.models import Role, User
from apps.core.badges import Badge
from apps.core.cache import bump_version
from apps.organizations.models import Organization

logger = logging.getLogger(__name__)

# The official badge is not here, it belongs to repositories.
BADGE_FIELDS = {
    Badge.VERIFIED_PUBLISHER: "verified_publisher",
    Badge.SPONSORED_OSS: "sponsored_oss",
}


def set_badge(target, badge, enabled, actor):
    """Switches a badge of a regular user or an organization. Nothing is logged when the badge is already like that."""
    if isinstance(target, User) and target.role == Role.USER:
        name = target.username
    elif isinstance(target, Organization):
        name = target.namespace
    else:
        raise ValueError("Only regular users and organizations have badges")
    if badge not in BADGE_FIELDS:
        raise ValueError("This badge cannot be switched")

    field = BADGE_FIELDS[badge]
    if getattr(target, field) == enabled:
        return
    setattr(target, field, enabled)
    target.save(update_fields=[field])
    logger.info(
        "Badge changed",
        extra={"target": name, "badge": str(badge), "enabled": enabled, "actor": actor.username},
    )
    bump_version("explore")
