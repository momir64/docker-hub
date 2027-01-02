import logging
import os
import secrets
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, User
from apps.accounts.services import validate_new_email, validate_new_username

logger = logging.getLogger(__name__)


def write_password_file(path, password):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".superadmin-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(password)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def validate_username(username):
    try:
        validate_new_username(username, allow_reserved=True)
    except ValidationError as error:
        raise CommandError(f"SUPER_ADMIN_USERNAME '{username}' cannot be used: {' '.join(error.messages)}") from error


def validate_email(email):
    try:
        User._meta.get_field("email").clean(email, None)
        validate_new_email(email)
    except ValidationError as error:
        raise CommandError(f"SUPER_ADMIN_EMAIL '{email}' cannot be used: {' '.join(error.messages)}") from error


class Command(BaseCommand):
    help = "Create the only super admin and write its generated password to SUPER_ADMIN_PASSWORD_FILE."

    def handle(self, *args, **options):
        if User.objects.filter(role=Role.SUPER_ADMIN).exists():
            self.stdout.write("Super admin already exists, nothing to do.")
            return

        username = settings.SUPER_ADMIN_USERNAME.lower()
        email = settings.SUPER_ADMIN_EMAIL.lower()
        validate_username(username)
        validate_email(email)

        path = Path(settings.SUPER_ADMIN_PASSWORD_FILE)
        password = secrets.token_urlsafe(24)
        try:
            with transaction.atomic():
                User.objects.create_super_admin(username, email, password)
                write_password_file(path, password)
        except OSError as error:
            raise CommandError(f"Cannot write the password file {path}: {error.strerror}") from error

        logger.info("Super admin created")
        self.stdout.write(f"Super admin '{username}' created, the password is in {path}")
