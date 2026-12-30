import json
import re
from urllib.parse import parse_qs, urlsplit

import requests
import responses
from django.test import SimpleTestCase

from apps.registry.client import TagInfo
from apps.registry.exceptions import RegistryError, RegistryNotFound, RegistryUnavailable
from apps.registry.http_client import HttpRegistryClient
from apps.registry.tests.unit.test_client_contract import DIGEST, MEDIA_TYPES, OTHER_DIGEST, RegistryClientContract

BASE = "http://registry.test:5000"
TAGS_URL = f"{BASE}/v2/alice/app/tags/list"
LOGGER = "apps.registry.http_client"
OCI_MANIFEST, OCI_INDEX, DOCKER_MANIFEST, DOCKER_LIST = MEDIA_TYPES


def manifest_url(reference, path="alice/app"):
    return f"{BASE}/v2/{path}/manifests/{reference}"


def error_body(code):
    return {"errors": [{"code": code, "message": code.lower()}]}


def image_manifest(size_bytes):
    """A manifest whose config and layers have `size_bytes` together."""
    return {"config": {"size": 100}, "layers": [{"size": 200}, {"size": size_bytes - 300}]}


def index_child(digest, os="linux", architecture="amd64"):
    return {"digest": digest, "size": 480, "platform": {"os": os, "architecture": architecture}}


class HttpClientTestCase(SimpleTestCase):
    def setUp(self):
        self.scopes = []
        self.client = HttpRegistryClient(BASE + "/", self.provide_token)
        self.http = responses.RequestsMock(assert_all_requests_are_fired=False)
        self.http.start()
        self.addCleanup(self.http.stop, allow_assert=False)

    def provide_token(self, scopes):
        self.scopes.append(scopes)
        return "secret-token"

    def add_manifest(self, reference, body, media_type=OCI_MANIFEST, digest=DIGEST, path="alice/app"):
        self.http.get(
            manifest_url(reference, path),
            body=json.dumps(body),
            content_type=media_type,
            headers={"Docker-Content-Digest": digest},
        )


class HttpRegistryClientContractTests(RegistryClientContract, HttpClientTestCase):
    """The shared contract against a small registry that answers over mocked HTTP."""

    def setUp(self):
        super().setUp()
        self.repositories = {}
        self.manifests = {}
        self.down = False
        anything = re.compile(re.escape(BASE) + "/v2/.*")
        for method in ("GET", "DELETE"):
            self.http.add_callback(method, anything, callback=self.answer)

    def push(self, path, tag, digest, size_bytes=1000, media_type=OCI_MANIFEST):
        body = image_manifest(size_bytes)
        if media_type in (OCI_INDEX, DOCKER_LIST):
            child = "sha256:" + "c" * 64
            self.manifests[child] = (OCI_MANIFEST, body)
            body = {"manifests": [index_child(child)]}
        self.manifests[digest] = (media_type, body)
        self.repositories.setdefault(path, {})[tag] = digest

    def take_down(self):
        self.down = True
        self.enterContext(self.assertLogs(LOGGER, "ERROR"))

    def answer(self, request):
        if self.down:
            raise requests.ConnectionError("connection refused")
        route = urlsplit(request.url).path.removeprefix("/v2/")
        if not route:
            return 401, {}, json.dumps(error_body("UNAUTHORIZED"))
        if route.endswith("/tags/list"):
            tags = self.repositories.get(route.removesuffix("/tags/list"))
            if tags is None:
                return 404, {}, json.dumps(error_body("NAME_UNKNOWN"))
            return 200, {}, json.dumps({"tags": list(tags) or None})
        path, _, reference = route.partition("/manifests/")
        tags = self.repositories.get(path, {})
        if request.method == "DELETE":
            if tags.pop(reference, None):
                return 202, {}, ""
            if reference not in tags.values():
                return 404, {}, json.dumps(error_body("MANIFEST_UNKNOWN"))
            self.repositories[path] = {tag: digest for tag, digest in tags.items() if digest != reference}
            return 202, {}, ""
        digest = tags.get(reference, reference)
        if digest not in self.manifests:
            return 404, {}, json.dumps(error_body("MANIFEST_UNKNOWN"))
        media_type, body = self.manifests[digest]
        return 200, {"Docker-Content-Digest": digest, "Content-Type": media_type}, json.dumps(body)


class ListTagsTests(HttpClientTestCase):
    def test_token_and_scope(self):
        self.http.get(TAGS_URL, json={"tags": ["v1"]})
        self.client.list_tags("alice/app")
        self.assertEqual(self.scopes, [["repository:alice/app:pull"]])
        self.assertEqual(self.http.calls[0].request.headers["Authorization"], "Bearer secret-token")

    def test_follows_pages(self):
        link = {"Link": '</v2/alice/app/tags/list?n=100&last=v2>; rel="next"'}
        self.http.get(TAGS_URL, json={"tags": ["v1", "v2"]}, headers=link)
        self.http.get(TAGS_URL, json={"tags": ["v3"]})
        self.assertEqual(self.client.list_tags("alice/app"), ["v1", "v2", "v3"])
        queries = [parse_qs(urlsplit(call.request.url).query) for call in self.http.calls]
        self.assertEqual(queries, [{"n": ["100"]}, {"n": ["100"], "last": ["v2"]}])

    def test_registry_that_ignores_paging_is_asked_once(self):
        tags = [f"v{number:03}" for number in range(250)]
        self.http.get(TAGS_URL, json={"tags": tags[::-1]})
        self.assertEqual(self.client.list_tags("alice/app"), tags)
        self.assertEqual(len(self.http.calls), 1)

    def test_page_without_new_tags_ends_the_loop(self):
        self.http.get(TAGS_URL, json={"tags": ["v1"]}, headers={"Link": '</next>; rel="next"'})
        self.assertEqual(self.client.list_tags("alice/app"), ["v1"])
        self.assertEqual(len(self.http.calls), 2)

    def test_other_404_is_an_error(self):
        for body in (json.dumps(error_body("UNSUPPORTED")), "<h1>Not Found</h1>", "[]"):
            with self.subTest(body=body):
                self.http.upsert("GET", TAGS_URL, body=body, status=404)
                with self.assertRaises(RegistryError):
                    self.client.list_tags("alice/app")

    def test_unusable_answers(self):
        for body in ("not json", "[]"):
            with self.subTest(body=body):
                self.http.upsert("GET", TAGS_URL, body=body)
                with self.assertRaises(RegistryError):
                    self.client.list_tags("alice/app")


class GetTagInfoTests(HttpClientTestCase):
    def test_single_manifests(self):
        for media_type in (OCI_MANIFEST, DOCKER_MANIFEST):
            with self.subTest(media_type=media_type):
                self.http.reset()
                self.add_manifest("v1", image_manifest(5000), f"{media_type}; charset=utf-8")
                self.assertEqual(self.client.get_tag_info("alice/app", "v1"), TagInfo(DIGEST, 5000, media_type))
                accept = self.http.calls[0].request.headers["Accept"]
                self.assertEqual(accept.split(", "), [OCI_MANIFEST, OCI_INDEX, DOCKER_MANIFEST, DOCKER_LIST])

    def test_index_sums_its_platforms_and_skips_attestations(self):
        amd, arm, attestation = ("sha256:" + letter * 64 for letter in "cde")
        body = {
            "manifests": [
                index_child(amd),
                index_child(arm, architecture="arm64"),
                index_child(attestation, os="unknown", architecture="unknown"),
            ]
        }
        for media_type in (OCI_INDEX, DOCKER_LIST):
            with self.subTest(media_type=media_type):
                self.http.reset()
                self.add_manifest("v1", body, media_type)
                self.add_manifest(amd, image_manifest(1000), digest=amd)
                self.add_manifest(arm, image_manifest(2000), digest=arm)
                self.assertEqual(self.client.get_tag_info("alice/app", "v1"), TagInfo(DIGEST, 3000, media_type))
        self.assertEqual(self.scopes, [["repository:alice/app:pull"]] * 2)

    def test_missing_platform_is_skipped_with_a_warning(self):
        amd, arm = ("sha256:" + letter * 64 for letter in "cd")
        self.add_manifest("v1", {"manifests": [index_child(amd), index_child(arm, architecture="arm64")]}, OCI_INDEX)
        self.http.get(manifest_url(amd), json=error_body("MANIFEST_UNKNOWN"), status=404)
        self.add_manifest(arm, image_manifest(2000), digest=arm)
        with self.assertLogs(LOGGER, "WARNING") as logs:
            info = self.client.get_tag_info("alice/app", "v1")
        self.assertEqual(info, TagInfo(DIGEST, 2000, OCI_INDEX))
        self.assertEqual([record.levelname for record in logs.records], ["WARNING"])
        self.assertIn(amd, logs.output[0])
        self.assertEqual(logs.records[0].repo, "alice/app")

    def test_unreadable_platform_is_skipped_with_a_warning(self):
        """An index entry can point to a plain blob, the registry then answers 500 for it every time."""
        blob, arm = ("sha256:" + letter * 64 for letter in "cd")
        self.add_manifest("v1", {"manifests": [index_child(blob), index_child(arm, architecture="arm64")]}, OCI_INDEX)
        self.add_manifest(arm, image_manifest(2000), digest=arm)
        for answer in (
            {"json": error_body("UNKNOWN"), "status": 500},
            {"body": "not a manifest"},
            {"json": {"blob": True}, "content_type": OCI_MANIFEST},
        ):
            with self.subTest(answer=answer):
                self.http.upsert("GET", manifest_url(blob), **answer)
                with self.assertLogs(LOGGER, "WARNING") as logs:
                    info = self.client.get_tag_info("alice/app", "v1")
                self.assertEqual(info, TagInfo(DIGEST, 2000, OCI_INDEX))
                self.assertEqual(logs.records[-1].levelname, "WARNING")
                self.assertIn(blob, logs.output[-1])
                self.assertEqual(logs.records[-1].repo, "alice/app")

    def test_unreachable_registry_is_not_a_bad_platform(self):
        arm = "sha256:" + "d" * 64
        self.add_manifest("v1", {"manifests": [index_child(arm)]}, OCI_INDEX)
        self.http.add("GET", manifest_url(arm), body=requests.ConnectionError())
        with self.assertLogs(LOGGER, "ERROR"), self.assertRaises(RegistryUnavailable):
            self.client.get_tag_info("alice/app", "v1")

    def test_child_without_platform_counts(self):
        self.add_manifest("v1", {"manifests": [{"digest": OTHER_DIGEST}]}, OCI_INDEX)
        self.add_manifest(OTHER_DIGEST, image_manifest(1000), digest=OTHER_DIGEST)
        self.assertEqual(self.client.get_tag_info("alice/app", "v1").size_bytes, 1000)

    def test_missing_parts_count_as_empty(self):
        """The registry accepts all of these, a tag that cannot be read would block deleting its repository."""
        config = {"size": 100}
        for media_type, body, size_bytes in (
            (OCI_MANIFEST, {"config": config}, 100),
            (DOCKER_MANIFEST, {"config": config, "layers": None}, 100),
            (OCI_MANIFEST, {"config": {}, "layers": [{}, {"size": 200}]}, 200),
            (OCI_INDEX, {"schemaVersion": 2}, 0),
            (DOCKER_LIST, {"manifests": None}, 0),
        ):
            with self.subTest(media_type=media_type, body=body):
                self.http.reset()
                self.add_manifest("v1", body, media_type)
                self.assertEqual(self.client.get_tag_info("alice/app", "v1"), TagInfo(DIGEST, size_bytes, media_type))

    def test_official_repository_has_one_path_component(self):
        self.add_manifest("v1", image_manifest(1000), path="official")
        self.assertEqual(self.client.get_tag_info("official", "v1").digest, DIGEST)

    def test_missing_tag(self):
        self.http.get(manifest_url("v1"), json=error_body("MANIFEST_UNKNOWN"), status=404)
        with self.assertRaises(RegistryNotFound):
            self.client.get_tag_info("alice/app", "v1")

    def test_answer_without_digest(self):
        self.http.get(manifest_url("v1"), json=image_manifest(1000))
        with self.assertRaises(RegistryError):
            self.client.get_tag_info("alice/app", "v1")

    def test_unknown_kind_of_manifest(self):
        self.add_manifest("v1", {"schemaVersion": 1})
        with self.assertRaises(RegistryError):
            self.client.get_tag_info("alice/app", "v1")


class DeleteTagTests(HttpClientTestCase):
    """`latest` is deleted, the other tags decide whether its image goes too."""

    def setUp(self):
        super().setUp()
        self.add_manifest("latest", image_manifest(1000))
        for reference in ("latest", DIGEST):
            self.http.delete(manifest_url(reference), status=202)

    def delete(self, *others):
        self.http.get(TAGS_URL, json={"tags": list(others) or None})
        self.client.delete_tag("alice/app", "latest")

    def deleted(self):
        urls = [call.request.url for call in self.http.calls if call.request.method == "DELETE"]
        return [url.rpartition("/")[2] for url in urls]

    def test_only_tag_takes_the_image_along(self):
        self.delete()
        self.assertEqual(self.deleted(), ["latest", DIGEST])
        self.assertEqual(self.scopes[0], ["repository:alice/app:pull,delete"])

    def test_tag_of_another_image_does_not_keep_it(self):
        self.add_manifest("v2", image_manifest(500), digest=OTHER_DIGEST)
        self.delete("v2")
        self.assertEqual(self.deleted(), ["latest", DIGEST])

    def test_image_stays_when_another_tag_uses_it(self):
        self.add_manifest("v1", image_manifest(1000))
        self.delete("v1")
        self.assertEqual(self.deleted(), ["latest"])

    def test_image_stays_when_it_is_a_platform_of_another_tag(self):
        self.add_manifest("multi", {"manifests": [index_child(DIGEST)]}, OCI_INDEX, OTHER_DIGEST)
        self.delete("multi")
        self.assertEqual(self.deleted(), ["latest"])

    def test_tag_without_a_manifest_does_not_stop_the_check(self):
        self.http.get(manifest_url("broken"), status=404)
        self.delete("broken")
        self.assertEqual(self.deleted(), ["latest", DIGEST])

    def test_tag_with_a_missing_manifest_can_be_deleted(self):
        self.http.replace("GET", manifest_url("latest"), status=404)
        self.delete()
        self.assertEqual(self.deleted(), ["latest"])

    def test_failure_before_the_tag_is_deleted_is_raised(self):
        self.http.replace("DELETE", manifest_url("latest"), status=500)
        with self.assertLogs(LOGGER, "ERROR"), self.assertRaises(RegistryUnavailable):
            self.delete()
        self.assertEqual(self.deleted(), ["latest"])

    def test_failed_cleanup_only_warns(self):
        self.http.replace("DELETE", manifest_url(DIGEST), status=500)
        with self.assertLogs(LOGGER, "WARNING") as logs:
            self.delete()
        self.assertEqual([record.levelname for record in logs.records], ["ERROR", "WARNING"])
        self.assertIn("was not cleaned up", logs.records[1].getMessage())


class DeleteManifestTests(HttpClientTestCase):
    def test_statuses(self):
        for status in (202, 404):
            with self.subTest(status=status):
                self.http.upsert("DELETE", manifest_url(DIGEST), status=status)
                self.assertIsNone(self.client.delete_manifest("alice/app", DIGEST))
        self.assertEqual(self.scopes[0], ["repository:alice/app:pull,delete"])

    def test_disabled_delete_is_explained(self):
        self.http.delete(manifest_url(DIGEST), status=405)
        with self.assertRaisesMessage(RegistryError, "storage.delete.enabled"):
            self.client.delete_manifest("alice/app", DIGEST)

    def test_unexpected_status(self):
        self.http.delete(manifest_url(DIGEST), status=400)
        with self.assertRaisesMessage(RegistryError, "answered 400"):
            self.client.delete_manifest("alice/app", DIGEST)


class ErrorMappingTests(HttpClientTestCase):
    def calls(self):
        yield "GET", TAGS_URL, lambda: self.client.list_tags("alice/app")
        yield "GET", manifest_url("v1"), lambda: self.client.get_tag_info("alice/app", "v1")
        yield "DELETE", manifest_url(DIGEST), lambda: self.client.delete_manifest("alice/app", DIGEST)

    def assert_mapping(self, expected, **answer):
        for method, url, call in self.calls():
            with self.subTest(url=url, method=method, **answer):
                self.http.upsert(method, url, **answer)
                with self.assertLogs(LOGGER, "ERROR") as logs, self.assertRaises(RegistryError) as raised:
                    call()
                self.assertIs(type(raised.exception), expected)
                self.assertEqual(logs.records[0].repo, "alice/app")
                self.assertNotIn("secret-token", "\n".join(logs.output))

    def test_network_problems_mean_unavailable(self):
        for error in (requests.ConnectionError("refused"), requests.ConnectTimeout(), requests.ReadTimeout()):
            self.assert_mapping(RegistryUnavailable, body=error)

    def test_server_errors_mean_unavailable(self):
        for status in (500, 502, 503):
            self.assert_mapping(RegistryUnavailable, status=status)

    def test_refused_token_is_an_error(self):
        for status in (401, 403):
            self.assert_mapping(RegistryError, status=status)

    def test_nothing_is_retried(self):
        self.http.get(TAGS_URL, status=503)
        with self.assertLogs(LOGGER, "ERROR"), self.assertRaises(RegistryUnavailable):
            self.client.list_tags("alice/app")
        self.assertEqual(len(self.http.calls), 1)


class PingTests(HttpClientTestCase):
    def test_statuses(self):
        for status, expected in ((200, True), (401, True), (404, False), (503, False)):
            with self.subTest(status=status):
                self.http.upsert("GET", f"{BASE}/v2/", status=status)
                self.assertIs(self.client.ping(), expected)

    def test_network_problems(self):
        for error in (requests.ConnectionError("refused"), requests.ReadTimeout()):
            with self.subTest(error=error):
                self.http.upsert("GET", f"{BASE}/v2/", body=error)
                self.assertIs(self.client.ping(), False)
