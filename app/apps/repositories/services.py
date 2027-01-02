import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import Role, User
from apps.core.namespaces import RESERVED_NAMES, is_name_taken
from apps.registry.client import get_registry_client
from apps.registry.exceptions import RegistryError, RegistryNotFound
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository, Star

logger = logging.getLogger(__name__)


def create_repository(*, owner, name, description, visibility, creator):
    """`owner` is a User, an Organization, or None for an official repository, which only admins create."""
    _require_may_create_for(owner, creator)
    repo = Repository(
        name=name,
        description=description,
        visibility=visibility,
        owner_user=owner if isinstance(owner, User) else None,
        owner_org=None if owner is None or isinstance(owner, User) else owner,
        is_official=owner is None,
        created_by=creator,
    )
    repo.clean_fields()
    _require_free_name(repo)
    try:
        with transaction.atomic():
            repo.save()
    except IntegrityError as error:
        # Somebody else took the name after the check above.
        raise _name_taken() from error
    logger.info(
        "Repository created",
        extra={"repo": repo.registry_path, "visibility": repo.visibility, "owner": _owner_name(owner)},
    )
    return repo


def update_repository(repo, *, description, visibility):
    repo.description = description
    repo.visibility = visibility
    repo.clean_fields()
    repo.save(update_fields=["description", "visibility", "updated_at"])
    logger.info("Repository updated", extra={"repo": repo.registry_path, "visibility": repo.visibility})
    return repo


def delete_repository(repo):
    """Delete every image of the repository from the registry, then the row with its tags, stars and team permissions.

    The registry goes first: when it fails, its `RegistryError` is raised and no row is changed. Manifests that were
    deleted before the failure stay deleted. This is intended, the next attempt continues with the ones that are left.
    """
    path = repo.registry_path
    try:
        manifests = _delete_images(path)
    except RegistryError:
        logger.exception("Repository deletion failed", extra={"repo": path})
        raise
    repo.delete()
    logger.info("Repository deleted", extra={"repo": path, "manifests": manifests})


def delete_tag(tag):
    """Delete only this tag, other tags of the same image stay.

    The registry goes first: when it fails, its `RegistryError` is raised and no row is changed.
    """
    repo = tag.repository
    extra = {"repo": repo.registry_path, "tag": tag.name, "digest": tag.digest}
    try:
        get_registry_client().delete_tag(repo.registry_path, tag.name)
    except RegistryError:
        logger.exception("Tag deletion failed", extra=extra)
        raise
    with transaction.atomic():
        tag.delete()
        repo.save(update_fields=["updated_at"])
    logger.info("Tag deleted", extra=extra)


def can_star(user, repo):
    """Only regular users star, and only public repositories that belong neither to them nor to their organizations."""
    return (
        user.is_authenticated
        and user.role == Role.USER
        and repo.visibility == Visibility.PUBLIC
        and not Repository.objects.belonging_to(user).filter(pk=repo.pk).exists()
    )


def toggle_star(user, repo):
    """Return True when the repository is starred now, False when the star was removed.

    The rules are checked only for a new star, an existing one can always be removed.
    """
    extra = {"user": user.username, "repo": repo.registry_path}
    deleted, _ = Star.objects.filter(user=user, repository=repo).delete()
    if deleted:
        logger.info("Repository unstarred", extra=extra)
        return False
    if not can_star(user, repo):
        logger.warning("Repository star denied", extra=extra)
        raise PermissionDenied
    Star.objects.get_or_create(user=user, repository=repo)
    logger.info("Repository starred", extra=extra)
    return True


def remove_organization_stars(user, organization):
    """Remove the stars a new member gave to the repositories of the organization before joining it."""
    deleted, _ = Star.objects.filter(user=user, repository__owner_org=organization).delete()
    if deleted:
        logger.info(
            "Stars of a new member removed",
            extra={"user": user.username, "org": organization.namespace, "stars": deleted},
        )


def _delete_images(path):
    """Return the number of deleted manifests. The registry is asked for the tags, the database may be behind it."""
    client = get_registry_client()
    digests = set()
    for tag in client.list_tags(path):
        try:
            digests.add(client.get_tag_info(path, tag).digest)
        except RegistryNotFound:
            # Somebody deleted the tag after it was listed.
            continue
    for digest in sorted(digests):
        client.delete_manifest(path, digest)
    return len(digests)


def _require_may_create_for(owner, creator):
    if owner is None:
        allowed = creator.is_admin
    elif creator.role != Role.USER:
        allowed = False
    elif isinstance(owner, User):
        allowed = owner == creator
    else:
        allowed = owner.memberships.filter(user=creator).exists()
    if not allowed:
        logger.warning(
            "Repository creation denied",
            extra={"user": creator.username, "owner": _owner_name(owner)},
        )
        raise PermissionDenied


def _owner_name(owner):
    if owner is None:
        return "official"
    return owner.username if isinstance(owner, User) else owner.namespace


def _require_free_name(repo):
    if repo.is_official:
        if repo.name in RESERVED_NAMES:
            raise ValidationError({"name": ValidationError("This name is reserved.", code="reserved_name")})
        taken = is_name_taken(repo.name)
    else:
        taken = Repository.objects.filter(
            owner_user=repo.owner_user, owner_org=repo.owner_org, name=repo.name
        ).exists()
    if taken:
        raise _name_taken()


def _name_taken():
    return ValidationError({"name": ValidationError("This name is already taken.", code="name_taken")})
