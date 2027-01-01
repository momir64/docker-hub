import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from PIL import Image

from apps.accounts.models import Role
from apps.core.namespaces import is_name_taken, validate_namespace_name
from apps.organizations.models import Organization, TeamMembership
from apps.organizations.permissions import require_owner

logger = logging.getLogger(__name__)

# Pillow format and the extension of the stored file.
IMAGE_EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
MAX_IMAGE_SIZE = 2 * 1024 * 1024


def create_organization(*, owner, namespace, name, description="", image=None):
    """Creates the organization, `owner` becomes its first member. `image` is an uploaded file."""
    if owner.role != Role.USER:
        logger.warning("Organization creation denied", extra={"user": owner.username})
        raise PermissionDenied
    organization = Organization(owner=owner, namespace=namespace.lower(), name=name, description=description)
    # Whether the namespace is free is checked below, it is shared with users and official repositories.
    organization.full_clean(validate_unique=False)
    _check("namespace", validate_new_namespace, organization.namespace)
    extension = _check("image", validate_image, image) if image else None
    try:
        with transaction.atomic():
            organization = Organization.objects.create_with_owner(
                owner=owner, namespace=organization.namespace, name=name, description=description
            )
            # After the insert, so a namespace that is refused by the database leaves no file behind.
            if image:
                organization.image.save(f"image.{extension}", image)
    except IntegrityError:
        # Somebody else took the namespace after the check above.
        _check("namespace", validate_new_namespace, organization.namespace)
        raise
    logger.info("Organization created", extra={"user": owner.username, "org": organization.namespace})
    return organization


def update_organization(organization, *, name, description, image=None, remove_image=False):
    """A new `image` replaces the current one. The namespace never changes."""
    organization.name = name
    organization.description = description
    organization.full_clean(validate_unique=False)
    extension = _check("image", validate_image, image) if image else None
    storage, old_image = organization.image.storage, organization.image.name
    changed = ["name", "description"]
    with transaction.atomic():
        if image:
            organization.image.save(f"image.{extension}", image, save=False)
            changed.append("image")
        elif remove_image:
            organization.image = ""
            changed.append("image")
        organization.save(update_fields=changed)
        if old_image and "image" in changed:
            # Only after the commit, a rollback still needs the file. A failed deletion is logged and stops nothing.
            transaction.on_commit(lambda: storage.delete(old_image), robust=True)
    logger.info("Organization updated", extra={"org": organization.namespace})
    return organization


def add_member(organization, user, *, actor):
    """Only the owner adds members, and only regular users can be added."""
    require_owner(actor, organization, action="member_add")
    if user.role != Role.USER:
        raise ValidationError("Only regular users can be members of an organization.", code="not_regular_user")
    # Also safe when the same user is added twice at the same moment, the second request finds the first row.
    membership, created = organization.memberships.get_or_create(user=user)
    if not created:
        raise ValidationError(f"{user.username} is already a member.", code="already_member")
    logger.info(
        "Member added",
        extra={"org": organization.namespace, "target_user": user.username, "actor": actor.username},
    )
    return membership

# After merge with str-01
'''    with transaction.atomic():
        # Also safe when the same user is added twice at the same moment, the second request finds the first row.
        membership, created = organization.memberships.get_or_create(user=user)
        if not created:
            raise ValidationError(f"{user.username} is already a member.", code="already_member")
        # A member may not star the repositories of their own organization.
        remove_organization_stars(user, organization)
'''


def remove_member(organization, user, *, actor):
    """Removes the user from the teams of the organization too. Repositories they created stay."""
    require_owner(actor, organization, action="member_remove")
    if user.pk == organization.owner_id:
        raise ValidationError("The owner cannot be removed.", code="owner_membership")
    with transaction.atomic():
        deleted, _ = organization.memberships.filter(user=user).delete()
        if not deleted:
            raise ValidationError(f"{user.username} is not a member.", code="not_member")
        TeamMembership.objects.filter(user=user, team__organization=organization).delete()
    logger.info(
        "Member removed",
        extra={"org": organization.namespace, "target_user": user.username, "actor": actor.username},
    )


def validate_new_namespace(namespace):
    validate_namespace_name(namespace)
    if is_name_taken(namespace):
        raise ValidationError("This namespace is already taken.", code="name_taken")


def validate_image(image):
    """Returns the extension for the stored file. It follows from the content, the name of the upload is not trusted."""
    if image.size > MAX_IMAGE_SIZE:
        raise ValidationError("The logo can have at most 2 MB.", code="image_too_large")
    try:
        image.seek(0)
        picture = Image.open(image, formats=tuple(IMAGE_EXTENSIONS))
        picture.verify()
    except Exception as error:
        # Pillow raises many different exceptions for a broken file, Django catches them the same way.
        raise ValidationError("Upload a valid PNG, JPG or WebP file.", code="invalid_image") from error
    finally:
        image.seek(0)
    # MPO is a JPEG with more pictures behind the main one, for example a portrait photo of a phone.
    return IMAGE_EXTENSIONS["JPEG" if picture.format == "MPO" else picture.format]


def _check(field, validate, value):
    """Runs the validator and names the field in its error, so a form shows it in the right place."""
    try:
        return validate(value)
    except ValidationError as error:
        raise ValidationError({field: error}) from error
