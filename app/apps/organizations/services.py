import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from PIL import Image

from apps.accounts.models import Role
from apps.core.namespaces import is_name_taken, validate_namespace_name
from apps.organizations.models import Organization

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


def validate_new_namespace(namespace):
    validate_namespace_name(namespace)
    if is_name_taken(namespace):
        raise ValidationError("This namespace is already taken.", code="name_taken")


def validate_image(image):
    """Returns the extension for the stored file. It follows from the content, the name of the upload is not trusted."""
    if image.size > MAX_IMAGE_SIZE:
        raise ValidationError("The image can have at most 2 MB.", code="image_too_large")
    try:
        image.seek(0)
        picture = Image.open(image, formats=tuple(IMAGE_EXTENSIONS))
        picture.verify()
    except Exception as error:
        # Pillow raises many different exceptions for a broken file, Django catches them the same way.
        raise ValidationError("Upload a valid PNG, JPG or WebP image.", code="invalid_image") from error
    finally:
        image.seek(0)
    return IMAGE_EXTENSIONS[picture.format]


def _check(field, validate, value):
    """Runs the validator and names the field in its error, so a form shows it in the right place."""
    try:
        return validate(value)
    except ValidationError as error:
        raise ValidationError({field: error}) from error
