import re

from django.apps import apps
from django.core.exceptions import ValidationError

RESERVED_NAMES = frozenset({"library", "admin", "administrator", "official", "root", "superadmin"})
NAMESPACE_PATTERN = re.compile(r"[a-z0-9]{4,30}")
REPOSITORY_PATTERN = re.compile(r"[a-z0-9]+([._-][a-z0-9]+)*")


def validate_namespace_format(value):
    if not NAMESPACE_PATTERN.fullmatch(value):
        raise ValidationError("Use 4 to 30 lowercase letters and digits.", code="invalid_name")


def validate_namespace_name(value, allow_reserved=False):
    validate_namespace_format(value)
    if not allow_reserved and value in RESERVED_NAMES:
        raise ValidationError("This name is reserved.", code="reserved_name")


def validate_repository_name(value):
    if not (2 <= len(value) <= 100 and REPOSITORY_PATTERN.fullmatch(value)):
        raise ValidationError(
            "Use 2 to 100 lowercase letters and digits, optionally separated by a dot, underscore or hyphen.",
            code="invalid_repository_name",
        )


def is_name_taken(name):
    name = name.lower()
    return (
        apps.get_model("accounts", "User").objects.filter(username=name).exists()
        or apps.get_model("organizations", "Organization").objects.filter(namespace=name).exists()
        or apps.get_model("repositories", "Repository").objects.filter(is_official=True, name=name).exists()
    )
