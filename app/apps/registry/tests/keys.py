import tempfile

from django.conf import settings
from django.test import override_settings

from apps.registry.keys import create_missing_keys, load_private_key


class TemporaryKeysMixin:
    """For test cases that sign tokens: the class gets its own key pair."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        create_missing_keys(directory.name, settings.REGISTRY_TOKEN_ISSUER)
        cls.public_key = load_private_key(directory.name).public_key()
        cls.enterClassContext(override_settings(REGISTRY_KEY_DIR=directory.name))
        super().setUpClass()
