from dataclasses import FrozenInstanceError
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.registry.client import RegistryClient, TagInfo, get_registry_client, reset_registry_client
from apps.registry.exceptions import RegistryError, RegistryNotFound, RegistryUnavailable
from apps.registry.http_client import HttpRegistryClient
from apps.registry.mock_client import MockRegistryClient

MEDIA_TYPES = (
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
)
DIGEST = "sha256:" + "a" * 64
OTHER_DIGEST = "sha256:" + "b" * 64


class RegistryClientContract:
    """The behavior every `RegistryClient` shares. A test class sets `client` and says how to push and break it."""

    client: RegistryClient

    def push(self, path, tag, digest, size_bytes=1000, media_type=MEDIA_TYPES[0]):
        raise NotImplementedError

    def take_down(self):
        raise NotImplementedError

    def test_unknown_repository_has_no_tags(self):
        self.assertEqual(self.client.list_tags("alice/unknown"), [])

    def test_tags_are_sorted_and_belong_to_one_repository(self):
        self.push("alice/app", "v2", DIGEST)
        self.push("alice/app", "v1", OTHER_DIGEST)
        self.push("official", "latest", DIGEST)
        self.assertEqual(self.client.list_tags("alice/app"), ["v1", "v2"])
        self.assertEqual(self.client.list_tags("official"), ["latest"])

    def test_tag_info_for_every_media_type(self):
        for number, media_type in enumerate(MEDIA_TYPES):
            with self.subTest(media_type=media_type):
                self.push("alice/app", f"v{number}", DIGEST, 1234, media_type)
                self.assertEqual(self.client.get_tag_info("alice/app", f"v{number}"), TagInfo(DIGEST, 1234, media_type))

    def test_pushing_a_tag_again_replaces_it(self):
        self.push("alice/app", "v1", DIGEST)
        self.push("alice/app", "v1", OTHER_DIGEST)
        self.assertEqual(self.client.list_tags("alice/app"), ["v1"])
        self.assertEqual(self.client.get_tag_info("alice/app", "v1").digest, OTHER_DIGEST)

    def test_missing_tag_is_not_found(self):
        self.push("alice/app", "v1", DIGEST)
        for path, tag in (("alice/app", "v2"), ("alice/unknown", "v1")):
            with self.subTest(path=path, tag=tag), self.assertRaises(RegistryNotFound):
                self.client.get_tag_info(path, tag)

    def test_delete_tag_leaves_the_other_tags_of_the_image(self):
        self.push("alice/app", "v1", DIGEST)
        self.push("alice/app", "latest", DIGEST)
        self.push("alice/other", "latest", DIGEST)
        self.assertIsNone(self.client.delete_tag("alice/app", "latest"))
        self.assertEqual(self.client.list_tags("alice/app"), ["v1"])
        self.assertEqual(self.client.get_tag_info("alice/app", "v1").digest, DIGEST)
        self.assertEqual(self.client.list_tags("alice/other"), ["latest"])

    def test_delete_the_only_tag(self):
        self.push("alice/app", "v1", DIGEST)
        self.client.delete_tag("alice/app", "v1")
        self.assertEqual(self.client.list_tags("alice/app"), [])

    def test_delete_removes_every_tag_with_the_digest(self):
        self.push("alice/app", "v1", DIGEST)
        self.push("alice/app", "latest", DIGEST)
        self.push("alice/app", "v2", OTHER_DIGEST)
        self.push("alice/other", "v1", DIGEST)
        self.assertIsNone(self.client.delete_manifest("alice/app", DIGEST))
        self.assertEqual(self.client.list_tags("alice/app"), ["v2"])
        self.assertEqual(self.client.list_tags("alice/other"), ["v1"])

    def test_deleting_the_last_tag_leaves_an_empty_list(self):
        self.push("alice/app", "v1", DIGEST)
        self.client.delete_manifest("alice/app", DIGEST)
        self.assertEqual(self.client.list_tags("alice/app"), [])

    def test_deleting_something_missing_is_not_an_error(self):
        self.push("alice/app", "v1", DIGEST)
        self.client.delete_manifest("alice/app", OTHER_DIGEST)
        self.client.delete_manifest("alice/unknown", DIGEST)
        self.client.delete_tag("alice/app", "v2")
        self.client.delete_tag("alice/unknown", "v1")
        self.assertEqual(self.client.list_tags("alice/app"), ["v1"])

    def test_registry_that_is_down(self):
        self.assertIs(self.client.ping(), True)
        self.push("alice/app", "v1", DIGEST)
        self.take_down()
        for call in (
            lambda: self.client.list_tags("alice/app"),
            lambda: self.client.get_tag_info("alice/app", "v1"),
            lambda: self.client.delete_tag("alice/app", "v1"),
            lambda: self.client.delete_manifest("alice/app", DIGEST),
        ):
            with self.assertRaises(RegistryUnavailable):
                call()
        self.assertIs(self.client.ping(), False)


class MockRegistryClientTests(RegistryClientContract, SimpleTestCase):
    def setUp(self):
        self.client = MockRegistryClient()

    def push(self, path, tag, digest, size_bytes=1000, media_type=MEDIA_TYPES[0]):
        self.client.push(path, tag, digest=digest, size_bytes=size_bytes, media_type=media_type)

    def take_down(self):
        self.client.simulate_down()

    def test_generated_digest_is_stable(self):
        first = self.client.push("alice/app", "v1")
        self.assertRegex(first.digest, r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(self.client.push("alice/app", "v1"), first)
        self.assertNotEqual(self.client.push("alice/app", "v2").digest, first.digest)
        self.assertNotEqual(self.client.push("alice/app", "v1", size_bytes=5).digest, first.digest)

    def test_calls_are_recorded_also_while_down(self):
        self.client.push("alice/app", "v1", digest=DIGEST)
        self.client.list_tags("alice/app")
        self.client.get_tag_info("alice/app", "v1")
        self.client.simulate_down()
        with self.assertRaises(RegistryUnavailable):
            self.client.delete_manifest("alice/app", DIGEST)
        self.client.ping()
        self.assertEqual(
            self.client.calls,
            [
                ("list_tags", "alice/app"),
                ("get_tag_info", "alice/app", "v1"),
                ("delete_manifest", "alice/app", DIGEST),
                ("ping",),
            ],
        )

    def test_failed_delete_changes_nothing_and_the_registry_can_come_back(self):
        self.client.push("alice/app", "v1", digest=DIGEST)
        self.client.simulate_down()
        with self.assertRaises(RegistryUnavailable):
            self.client.delete_manifest("alice/app", DIGEST)
        self.client.simulate_down(False)
        self.assertEqual(self.client.list_tags("alice/app"), ["v1"])

    def test_reset(self):
        self.client.push("alice/app", "v1")
        self.client.simulate_down()
        self.client.reset()
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.client.list_tags("alice/app"), [])


class ContractTypesTests(SimpleTestCase):
    def test_tag_info_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            TagInfo(DIGEST, 1, MEDIA_TYPES[0]).size_bytes = 2

    def test_every_error_is_a_registry_error(self):
        self.assertTrue(issubclass(RegistryUnavailable, RegistryError))
        self.assertTrue(issubclass(RegistryNotFound, RegistryError))


class GetRegistryClientTests(SimpleTestCase):
    def setUp(self):
        reset_registry_client()
        self.addCleanup(reset_registry_client)

    def test_test_wiring_shares_one_mock_until_reset(self):
        client = get_registry_client()
        self.assertIsInstance(client, MockRegistryClient)
        self.assertIs(get_registry_client(), client)
        reset_registry_client()
        self.assertIsNot(get_registry_client(), client)

    @override_settings(REGISTRY_USE_MOCK=False, REGISTRY_URL="http://registry.test:5000/")
    def test_production_wiring_uses_http_and_the_internal_token(self):
        client = get_registry_client()
        self.assertIsInstance(client, HttpRegistryClient)
        self.assertEqual(client.base_url, "http://registry.test:5000")
        self.assertIs(get_registry_client(), client)
        with mock.patch("apps.registry.tokens.internal_token", create=True, return_value="signed") as internal_token:
            self.assertEqual(client.token_provider(["repository:alice/app:pull"]), "signed")
        internal_token.assert_called_once_with(["repository:alice/app:pull"])
