import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import Role, User
from apps.core.namespaces import RESERVED_NAMES, is_name_taken
from apps.repositories.models import Repository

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
    return owner.username if isinstance(owner, User) else owner.name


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
