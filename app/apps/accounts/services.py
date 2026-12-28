import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.core.namespaces import is_name_taken, validate_namespace_name

logger = logging.getLogger(__name__)


def register_user(*, username, email, password, first_name="", last_name=""):
    """Creates a regular user. The password must already be checked by the Django validators, the form does it."""
    username, email = username.lower(), email.lower()
    _require_available(username, email)
    try:
        with transaction.atomic():
            user = User.objects.create_user(username, email, password, first_name=first_name, last_name=last_name)
    except IntegrityError:
        # Somebody else took the username or the email after the check above, the second check tells which one.
        _require_available(username, email)
        raise
    logger.info("User registered", extra={"user": user.username})
    return user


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


def validate_new_username(username):
    validate_namespace_name(username)
    if is_name_taken(username):
        raise ValidationError("This username is already taken.", code="name_taken")


def validate_new_email(email, user=None):
    """`user` is the account that is being edited, it may keep its own email."""
    others = User.objects.exclude(pk=user.pk) if user else User.objects.all()
    if others.filter(email=email.lower()).exists():
        raise ValidationError("An account with this email already exists.", code="email_taken")


def _require_available(username, email):
    errors = {}
    for field, validate, value in (("username", validate_new_username, username), ("email", validate_new_email, email)):
        try:
            validate(value)
        except ValidationError as error:
            errors[field] = error
    if errors:
        raise ValidationError(errors)
