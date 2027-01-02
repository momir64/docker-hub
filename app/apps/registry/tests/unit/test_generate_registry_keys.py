import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from cryptography import x509
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from apps.registry import keys


class GenerateRegistryKeysTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name) / "nested" / "registry_keys"
        overrides = override_settings(REGISTRY_KEY_DIR=str(self.directory), REGISTRY_TOKEN_ISSUER="test-issuer")
        overrides.enable()
        self.addCleanup(overrides.disable)

    def run_command(self):
        stdout = StringIO()
        call_command("generate_registry_keys", stdout=stdout)
        return stdout.getvalue()

    def test_creates_the_files_for_the_configured_issuer(self):
        with self.assertLogs("apps.registry", level="INFO") as logs:
            output = self.run_command()
        self.assertIn("Registry keys created", output)
        self.assertEqual([record.getMessage() for record in logs.records], ["Registry keys created"])
        self.assertNotIn("PRIVATE KEY", output + "".join(logs.output))
        certificate = x509.load_pem_x509_certificate((self.directory / "auth.crt").read_bytes())
        self.assertEqual(certificate.issuer.rfc4514_string(), "CN=test-issuer")
        self.assertTrue((self.directory / "auth.key").is_file())

    def test_second_run_changes_nothing(self):
        self.run_command()
        before = {path.name: path.read_bytes() for path in self.directory.iterdir()}
        with self.assertNoLogs("apps.registry", level="INFO"):
            self.assertIn("already exist", self.run_command())
        self.assertEqual({path.name: path.read_bytes() for path in self.directory.iterdir()}, before)

    def test_unwritable_folder_is_an_error(self):
        with mock.patch.object(keys.os, "replace", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaisesMessage(CommandError, "Cannot write the registry keys"):
                self.run_command()
