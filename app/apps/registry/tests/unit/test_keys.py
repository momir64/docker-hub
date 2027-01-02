import base64
import datetime as dt
import tempfile
from pathlib import Path
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import SimpleTestCase

from apps.registry import keys

# The example key of RFC 7638, section 3.1
RFC_MODULUS = (
    "0vx7agoebGcQSuuPiLJXZptN9nndrQmbXEps2aiAFbWhM78LhWx4cbbfAAtVT86zwu1RK7aPFFxuhDR1L6tSoc_BJECPebWKRXjBZCiFV4n3oknjhM"
    "stn64tZ_2W-5JsGY4Hc5n9yBXArwl93lqt7_RN5w6Cf0h4QyQ5v-65YGjQR0_FDW2QvzqY368QQMicAtaSqzs8KJZgnYb9c7d0zgdAZHzu6qMQvRL5"
    "hajrn1n91CbOpbISD08qNLyrdkt-bFTWhAI4vMQFh6WeZu0fM4lFd2NcRwr3XPksINHaQ-G_xBniIqbw0Ls1jF44-csFCur-kEgU8awapJzKnqDKgw"
)
RFC_THUMBPRINT = "NzbLsXh8uDCcd-6MNwXF4W_7noWXFZAfHkxZsRGC9Xs"


class KidTests(SimpleTestCase):
    def test_known_key(self):
        modulus = int.from_bytes(base64.urlsafe_b64decode(RFC_MODULUS + "=="), "big")
        key = rsa.RSAPublicNumbers(e=65537, n=modulus).public_key()
        self.assertEqual(keys.kid_from_public_key(key), RFC_THUMBPRINT)

    def test_format(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
        self.assertRegex(keys.kid_from_public_key(key), r"\A[A-Za-z0-9_-]{43}\Z")


class CreateMissingKeysTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name) / "registry_keys"
        self.key_path = self.directory / "auth.key"
        self.certificate_path = self.directory / "auth.crt"

    def create(self):
        return keys.create_missing_keys(self.directory, "test-issuer")

    def load(self):
        key = serialization.load_pem_private_key(self.key_path.read_bytes(), password=None)
        return key, x509.load_pem_x509_certificate(self.certificate_path.read_bytes())

    def assert_pair_matches(self):
        key, certificate = self.load()
        self.assertEqual(certificate.public_key(), key.public_key())

    def test_writes_a_key_and_its_self_signed_certificate(self):
        self.assertTrue(self.create())
        self.assertEqual({path.name for path in self.directory.iterdir()}, {"auth.key", "auth.crt"})
        key, certificate = self.load()
        self.assertEqual(key.key_size, 2048)
        self.assertEqual(certificate.public_key(), key.public_key())
        certificate.verify_directly_issued_by(certificate)
        self.assertEqual(certificate.subject.rfc4514_string(), "CN=test-issuer")
        lifetime = certificate.not_valid_after_utc - certificate.not_valid_before_utc
        self.assertEqual(lifetime, dt.timedelta(days=3650))

    def test_only_the_certificate_is_readable_by_others(self):
        with mock.patch.object(keys.os, "chmod", wraps=keys.os.chmod) as chmod:
            self.create()
        self.assertEqual([call.args[1] for call in chmod.call_args_list], [0o600, 0o644])
        if keys.os.name == "posix":
            self.assertEqual(self.key_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.certificate_path.stat().st_mode & 0o777, 0o644)

    def test_second_run_changes_nothing(self):
        self.create()
        before = (self.key_path.read_bytes(), self.certificate_path.read_bytes())
        self.assertFalse(self.create())
        self.assertEqual((self.key_path.read_bytes(), self.certificate_path.read_bytes()), before)

    def test_a_missing_file_gives_a_new_matching_pair(self):
        for name in ("auth.key", "auth.crt"):
            with self.subTest(missing=name):
                self.create()
                (self.directory / name).unlink()
                self.assertTrue(self.create())
                self.assert_pair_matches()

    def test_a_run_stopped_between_the_files_is_repaired_by_the_next_one(self):
        self.create()
        self.key_path.unlink()
        write_file = keys._write_file

        def stop_before_the_certificate(path, content, mode):
            if path == self.certificate_path:
                raise OSError(28, "No space left on device")
            write_file(path, content, mode)

        with mock.patch.object(keys, "_write_file", side_effect=stop_before_the_certificate):
            with self.assertRaises(OSError):
                self.create()
        self.assertTrue(self.create())
        self.assert_pair_matches()

    def test_loaded_key_follows_the_file(self):
        self.create()
        first = keys.load_private_key(self.directory)
        self.assertIs(keys.load_private_key(self.directory), first)
        self.key_path.unlink()
        self.create()
        second = keys.load_private_key(self.directory)
        self.assertNotEqual(second.private_numbers(), first.private_numbers())
        self.assertEqual(second.private_numbers(), self.load()[0].private_numbers())

    def test_failed_write_leaves_no_temporary_file(self):
        with mock.patch.object(keys.os, "replace", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(PermissionError):
                self.create()
        self.assertEqual(list(self.directory.iterdir()), [])
