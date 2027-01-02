import json
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from django.test import Client, TestCase, override_settings

from apps.accounts.tests.factories import UserFactory
from apps.registry.client import get_registry_client, reset_registry_client
from apps.registry.exceptions import RegistryError
from apps.repositories.models import Repository, Tag
from apps.repositories.tests.factories import RepositoryFactory, TagFactory

URL = "/registry/events/"
LOGGER = "apps.registry.views.events"
TOKEN = "events-secret"
FIXTURES = Path(__file__).parent.parent / "fixtures"


def fixture(name):
    return json.loads((FIXTURES / f"event_{name}.json").read_text(encoding="utf-8"))


@override_settings(REGISTRY_EVENTS_TOKEN=TOKEN)
class EventsTestCase(TestCase):
    def setUp(self):
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()
        self.alice = UserFactory(username="alice")
        # The registry has no CSRF token.
        self.client = Client(enforce_csrf_checks=True)

    def send(self, data, authorization=f"Bearer {TOKEN}"):
        headers = {} if authorization is None else {"Authorization": authorization}
        body = data if isinstance(data, str) else json.dumps(data)
        return self.client.post(URL, body, content_type="application/json", headers=headers)

    def assert_warning(self, message, data, status=200, **kwargs):
        with self.assertLogs(LOGGER, "WARNING") as logs:
            self.assertEqual(self.send(data, **kwargs).status_code, status)
        self.assertEqual([record.getMessage() for record in logs.records], [message])
        self.assertNotIn(TOKEN, "".join(logs.output))


class AuthenticationTests(EventsTestCase):
    def test_wrong_or_missing_token(self):
        self.registry.push("alice/app", "v1")
        for authorization in (None, "", "Bearer", "Bearer wrong", f"Basic {TOKEN}", TOKEN, "Bearer \u00e9"):
            with self.subTest(authorization=authorization):
                self.assert_warning(
                    "Bad events token", fixture("push_manifest"), status=401, authorization=authorization
                )
        self.assertFalse(Repository.objects.exists())

    def test_nobody_gets_in_without_a_configured_token(self):
        with override_settings(REGISTRY_EVENTS_TOKEN=""):
            for authorization in (None, "Bearer", "Bearer "):
                with self.subTest(authorization=authorization):
                    self.assert_warning("Bad events token", {"events": []}, status=401, authorization=authorization)

    def test_session_of_a_user_who_must_change_the_password_does_not_matter(self):
        self.client.force_login(UserFactory(must_change_password=True))
        self.assertEqual(self.send({"events": []}).status_code, 200)

    def test_only_post(self):
        self.assertEqual(self.client.get(URL).status_code, 405)


class EventsTests(EventsTestCase):
    def test_push_events_of_a_known_repository(self):
        repo = RepositoryFactory(owner_user=self.alice, name="app", private=True)
        for name, tag in (("push_manifest", "v1"), ("push_index_child", ""), ("push_index", "multi")):
            with self.subTest(fixture=name), self.assertLogs("apps.registry", "INFO") as logs:
                if tag:
                    self.registry.push("alice/app", tag)
                self.assertEqual(self.send(fixture(name)).status_code, 200)
                record = logs.records[0]
                self.assertEqual(
                    (record.getMessage(), record.repo, record.tag, record.user),
                    ("Push event received", "alice/app", tag, "alice"),
                )
                self.assertEqual(logs.records[-1].getMessage(), "Sync finished")
        self.assertEqual(list(repo.tags.order_by("name").values_list("name", flat=True)), ["multi", "v1"])
        pushed_at = repo.tags.get(name="v1").pushed_at
        self.assertEqual(pushed_at, datetime(2026, 12, 26, 10, 28, 42, 75147, tzinfo=UTC))

    def test_delete_events(self):
        repo = RepositoryFactory(owner_user=self.alice, name="app")
        for name in ("delete_tag", "delete_digest"):
            with self.subTest(fixture=name):
                TagFactory(repository=repo, name="v1")
                with self.assertLogs(LOGGER, "INFO") as logs:
                    self.assertEqual(self.send(fixture(name)).status_code, 200)
                self.assertEqual(logs.records[0].getMessage(), "Delete event received")
                self.assertFalse(repo.tags.exists())

    def test_pull_event_is_ignored(self):
        RepositoryFactory(owner_user=self.alice, name="app")
        with self.assertNoLogs(LOGGER, "INFO"):
            self.assertEqual(self.send(fixture("pull")).status_code, 200)
        self.assertEqual(self.registry.calls, [])

    def test_push_to_a_new_repository_creates_it(self):
        self.registry.push("alice/app", "v1")
        self.assertEqual(self.send(fixture("push_manifest")).status_code, 200)
        repo = Repository.objects.get()
        self.assertEqual((repo.registry_path, repo.visibility, repo.created_by), ("alice/app", "PUBLIC", self.alice))
        self.assertEqual(repo.tags.get().name, "v1")

    def test_same_event_twice(self):
        self.registry.push("alice/app", "v1")
        self.send(fixture("push_manifest"))
        before = list(Tag.objects.values()), list(Repository.objects.values())
        self.assertEqual(self.send(fixture("push_manifest")).status_code, 200)
        self.assertEqual((list(Tag.objects.values()), list(Repository.objects.values())), before)

    def test_unknown_repository(self):
        message = "Unknown repository in registry event"
        # Deleted: the registry has no tags of it any more.
        self.assert_warning(message, fixture("push_manifest"))
        self.registry.push("alice/app", "v1")
        self.assert_warning(message, fixture("delete_tag"))
        stranger = fixture("push_manifest")
        stranger["events"][0]["actor"]["name"] = UserFactory().username
        anonymous = fixture("push_manifest")
        anonymous["events"][0]["actor"] = {}
        official = fixture("push_manifest")
        official["events"][0]["target"]["repository"] = "nginx"
        self.registry.push("nginx", "v1")
        for data in (stranger, anonymous, official):
            with self.subTest(event=data), self.assertLogs("apps", "WARNING"):
                self.assertEqual(self.send(data).status_code, 200)
        self.assertFalse(Repository.objects.exists())

    def test_a_repository_is_synced_once_per_request(self):
        for name in ("app", "web"):
            RepositoryFactory(owner_user=self.alice, name=name)
            self.registry.push(f"alice/{name}", "v1")
        other = fixture("push_manifest")["events"][0]
        other["target"]["repository"] = "alice/web"
        events = [*fixture("push_index_child")["events"], *fixture("push_index")["events"], other]
        self.assertEqual(self.send({"events": events}).status_code, 200)
        lists = [call for call in self.registry.calls if call[0] == "list_tags"]
        self.assertEqual(lists, [("list_tags", "alice/app"), ("list_tags", "alice/web")])
        # The newest of the two events.
        pushed_at = Tag.objects.get(repository__name="app").pushed_at
        self.assertEqual(pushed_at, datetime(2026, 12, 26, 10, 28, 45, 658732, tzinfo=UTC))

    def test_registry_down_is_retried(self):
        self.registry.push("alice/app", "v1")
        self.registry.simulate_down()
        self.assertEqual(self.send(fixture("push_manifest")).status_code, 503)
        self.assertFalse(Repository.objects.exists())
        RepositoryFactory(owner_user=self.alice, name="app")
        with self.assertLogs("apps.registry.sync", "ERROR") as logs:
            self.assertEqual(self.send(fixture("push_manifest")).status_code, 503)
        self.assertEqual(logs.records[0].getMessage(), "Sync failed")
        self.registry.simulate_down(False)
        self.assertEqual(self.send(fixture("push_manifest")).status_code, 200)
        self.assertEqual(Tag.objects.get().name, "v1")

    def test_refusal_of_the_registry_is_not_retried(self):
        RepositoryFactory(owner_user=self.alice, name="app")
        with mock.patch.object(self.registry, "list_tags", side_effect=RegistryError("refused")):
            with self.assertLogs("apps.registry.sync", "ERROR"):
                self.assertEqual(self.send(fixture("push_manifest")).status_code, 200)

    def test_malformed_body(self):
        for body in ("", "{", "[]", "{}", '{"events": null}', '{"events": [1]}', '{"events": [{"action": "push"}]}'):
            with self.subTest(body=body):
                self.assert_warning("Malformed registry events", body, status=400)

    def test_event_without_a_usable_time(self):
        RepositoryFactory(owner_user=self.alice, name="app")
        for number, timestamp in enumerate((None, "", "yesterday", "2026-12-26T10:28:42")):
            with self.subTest(timestamp=timestamp):
                self.registry.push("alice/app", f"v{number}")
                data = fixture("push_manifest")
                data["events"][0]["timestamp"] = timestamp
                self.assertEqual(self.send(data).status_code, 200)
                self.assertTrue(Tag.objects.filter(name=f"v{number}").exists())
