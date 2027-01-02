import logging
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import Organization
from apps.registry.client import get_registry_client
from apps.registry.exceptions import RegistryError, RegistryNotFound
from apps.registry.scopes import split_name
from apps.repositories.enums import Visibility
from apps.repositories.lookups import get_repository
from apps.repositories.models import Repository
from apps.repositories.services import create_repository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncResult:
    added: int = 0
    updated: int = 0
    removed: int = 0

    @property
    def changed(self):
        return bool(self.added or self.updated or self.removed)


def sync_repository(repo, *, event_time=None):
    """Make the tag rows of the repository equal to the tags in the registry.

    `event_time` becomes `pushed_at` of new and changed tags, the default is now. When the registry fails, its
    `RegistryError` is raised and no row is changed.
    """
    path = repo.registry_path
    try:
        with transaction.atomic():
            # Locked before the registry is read, so a slower sync cannot write an older list over a newer one.
            # `no_key` lets others add rows that point to the repository, such as stars, in the meantime.
            locked = Repository.objects.select_for_update(no_key=True).filter(pk=repo.pk).first()
            if locked is None:
                # Deleted after the caller read it.
                return SyncResult()
            result = _update_tags(locked, _read_tags(path), event_time or timezone.now())
            if result.changed:
                locked.save(update_fields=["updated_at"])
    except RegistryError:
        logger.exception("Sync failed", extra={"repo": path})
        raise
    logger.info(
        "Sync finished",
        extra={"repo": path, "added": result.added, "updated": result.updated, "removed": result.removed},
    )
    return result


def find_repository(path):
    """The repository with this registry path, or None."""
    parts = split_name(path)
    if parts is None:
        return None
    owner, name = parts
    try:
        return get_repository(owner=owner, name=name)
    except Http404:
        return None


def create_pushed_repository(path, username):
    """Create the repository somebody pushed to (A5). None when the user may not, or when its tags are gone again."""
    owner_name, name = split_name(path) or (None, None)
    creator = User.objects.filter(username=username).first()
    # An official repository is never created by a push.
    if owner_name is None or creator is None:
        return None
    owner = (
        User.objects.filter(username=owner_name).first() or Organization.objects.filter(namespace=owner_name).first()
    )
    # A late event must not bring a deleted repository back.
    if owner is None or not get_registry_client().list_tags(path):
        return None
    try:
        return create_repository(
            owner=owner, name=name, description="", visibility=Visibility.PUBLIC, creator=creator
        )
    except PermissionDenied:
        return None
    except ValidationError:
        # Another request may have created it in the meantime.
        return find_repository(path)


def _read_tags(path):
    client = get_registry_client()
    tags = {}
    for name in client.list_tags(path):
        try:
            tags[name] = client.get_tag_info(path, name)
        except RegistryNotFound:
            # Deleted after it was listed.
            continue
    return tags


def _update_tags(repo, tags, pushed_at):
    rows = {row.name: row for row in repo.tags.all()}
    added = updated = 0
    for name, info in tags.items():
        row = rows.get(name)
        values = {"digest": info.digest, "size_bytes": info.size_bytes, "media_type": info.media_type}
        if row and all(getattr(row, field) == value for field, value in values.items()):
            continue
        if row is None or row.digest != info.digest:
            values["pushed_at"] = pushed_at
        _, created = repo.tags.update_or_create(name=name, defaults=values)
        added += created
        updated += not created
    gone = rows.keys() - tags.keys()
    if gone:
        repo.tags.filter(name__in=gone).delete()
    return SyncResult(added=added, updated=updated, removed=len(gone))
