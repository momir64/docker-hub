import logging
import os
import secrets
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, User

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


class Command(BaseCommand):
    help = "Create the only super admin and write its generated password to SUPER_ADMIN_PASSWORD_FILE."

    def handle(self, *args, **options):
        if User.objects.filter(role=Role.SUPER_ADMIN).exists():
            self.stdout.write("Super admin already exists, nothing to do.")
            return

        username = settings.SUPER_ADMIN_USERNAME.lower()
        email = settings.SUPER_ADMIN_EMAIL.lower()
        if User.objects.filter(username=username).exists():
            raise CommandError(f"Username '{username}' is already taken by another account, set SUPER_ADMIN_USERNAME.")
        if User.objects.filter(email=email).exists():
            raise CommandError(f"Email '{email}' is already taken by another account, set SUPER_ADMIN_EMAIL.")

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
