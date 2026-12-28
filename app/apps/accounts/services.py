import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.core.namespaces import is_name_taken, validate_namespace_name

logger = logging.getLogger(__name__)


def register_user(*, username, email, password, first_name="", last_name=""):
    """Creates a regular user. The password must already be checked by the Django validators, the form does it."""
    names = {"first_name": first_name, "last_name": last_name}
    user = _create_account(User.objects.create_user, username, email, password, **names)
    logger.info("User registered", extra={"user": user.username})
    return user


def create_admin(*, creator, username, email, password):
    """Creates an administrator who must change the password at the first login. The form checks the password."""
    admin = _create_account(User.objects.create_admin, username, email, password, allow_reserved=True)
    logger.info("Admin created", extra={"user": creator.username, "admin": admin.username})
    return admin


def update_profile(user, *, first_name, last_name, email, bio):
    """The values must already be checked by `ProfileForm`."""
    user.first_name, user.last_name, user.email, user.bio = first_name, last_name, email, bio
    try:
        with transaction.atomic():
            user.save(update_fields=["first_name", "last_name", "email", "bio"])
    except IntegrityError:
        # Somebody else took the email after the form checked it.
        try:
            validate_new_email(email, user=user)
        except ValidationError as error:
            raise ValidationError({"email": error}) from None
        raise
    logger.info("Profile updated", extra={"user": user.username})
    return user


def validate_new_username(username, allow_reserved=False):
    validate_namespace_name(username, allow_reserved=allow_reserved)
    if is_name_taken(username):
        raise ValidationError("This username is already taken.", code="name_taken")


def validate_new_email(email, user=None):
    """`user` is the account that is being edited, it may keep its own email."""
    others = User.objects.exclude(pk=user.pk) if user else User.objects.all()
    if others.filter(email=email.lower()).exists():
        raise ValidationError("An account with this email already exists.", code="email_taken")


def _create_account(create, username, email, password, *, allow_reserved=False, **fields):
    username, email = username.lower(), email.lower()
    _require_available(username, email, allow_reserved)
    try:
        with transaction.atomic():
            return create(username, email, password, **fields)
    except IntegrityError:
        # Somebody else took the username or the email after the check above, the second check tells which one.
        _require_available(username, email, allow_reserved)
        raise


def _require_available(username, email, allow_reserved):
    errors = {}
    checks = {
        "username": lambda: validate_new_username(username, allow_reserved=allow_reserved),
        "email": lambda: validate_new_email(email),
    }
    for field, check in checks.items():
        try:
            check()
        except ValidationError as error:
            errors[field] = error
    if errors:
        raise ValidationError(errors)
