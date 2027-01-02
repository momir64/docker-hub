import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.registry.keys import create_missing_keys

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Create the token signing key and its certificate in REGISTRY_KEY_DIR, if they are missing."

    def handle(self, *args, **options):
        directory = settings.REGISTRY_KEY_DIR
        try:
            created = create_missing_keys(directory, settings.REGISTRY_TOKEN_ISSUER)
        except OSError as error:
            raise CommandError(f"Cannot write the registry keys to {directory}: {error.strerror}") from error

        if not created:
            self.stdout.write("Registry keys already exist, nothing to do.")
            return
        logger.info("Registry keys created")
        self.stdout.write(f"Registry keys created in {directory}")
