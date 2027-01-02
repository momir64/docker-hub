from datetime import UTC, datetime, timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.registry.client import get_registry_client, reset_registry_client
from apps.registry.exceptions import RegistryError, RegistryUnavailable
from apps.registry.sync import SyncResult, create_pushed_repository, find_repository, sync_repository
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, TagFactory

LOGGER = "apps.registry.sync"
PUSHED = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)
LATER = PUSHED + timedelta(hours=1)


class SyncTestCase(TestCase):
    def setUp(self):
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()


class SyncRepositoryTests(SyncTestCase):
    def setUp(self):
        super().setUp()
        self.repo = RepositoryFactory(owner_user=UserFactory(username="alice"), name="web")
        self.old = timezone.now() - timedelta(days=1)
        Repository.objects.update(updated_at=self.old)

    def rows(self):
        return list(self.repo.tags.order_by("name").values_list("name", "digest", "pushed_at"))

    def assert_touched(self, touched):
        self.repo.refresh_from_db()
        (self.assertGreater if touched else self.assertEqual)(self.repo.updated_at, self.old)

    def test_new_tags_also_with_the_same_digest(self):
        self.registry.push("alice/web", "v1", digest="sha256:one", size_bytes=5, media_type="type/one")
        self.registry.push("alice/web", "latest", digest="sha256:one")
        self.registry.push("alice/other", "v9")
        with self.assertLogs(LOGGER, "INFO") as logs:
            self.assertEqual(sync_repository(self.repo, event_time=PUSHED), SyncResult(added=2))
        self.assertEqual(self.rows(), [("latest", "sha256:one", PUSHED), ("v1", "sha256:one", PUSHED)])
        tag = self.repo.tags.get(name="v1")
        self.assertEqual((tag.size_bytes, tag.media_type), (5, "type/one"))
        self.assert_touched(True)
        record = logs.records[0]
        self.assertEqual(
            (record.getMessage(), record.repo, record.added, record.updated, record.removed),
            ("Sync finished", "alice/web", 2, 0, 0),
        )

    def test_without_an_event_the_push_time_is_now(self):
        self.registry.push("alice/web", "v1")
        before = timezone.now()
        sync_repository(self.repo)
        self.assertTrue(before <= self.repo.tags.get().pushed_at <= timezone.now())

    def test_overwritten_tag(self):
        for name in ("v1", "v2"):
            TagFactory(repository=self.repo, name=name, digest="sha256:one", pushed_at=PUSHED)
        self.registry.push("alice/web", "v1", digest="sha256:two", size_bytes=7)
        self.registry.push("alice/web", "v2", digest="sha256:one")
        self.assertEqual(sync_repository(self.repo, event_time=LATER), SyncResult(updated=1))
        self.assertEqual(self.rows(), [("v1", "sha256:two", LATER), ("v2", "sha256:one", PUSHED)])
        self.assertEqual(self.repo.tags.get(name="v1").size_bytes, 7)
        self.assert_touched(True)

    def test_corrected_size_keeps_the_push_time(self):
        TagFactory(repository=self.repo, name="v1", digest="sha256:one", size_bytes=1, pushed_at=PUSHED)
        self.registry.push("alice/web", "v1", digest="sha256:one", size_bytes=2)
        self.assertEqual(sync_repository(self.repo, event_time=LATER), SyncResult(updated=1))
        self.assertEqual(self.rows(), [("v1", "sha256:one", PUSHED)])
        self.assertEqual(self.repo.tags.get().size_bytes, 2)

    def test_removed_tag(self):
        other = TagFactory(name="v1")
        TagFactory(repository=self.repo, name="v1")
        self.assertEqual(sync_repository(self.repo), SyncResult(removed=1))
        self.assertEqual(self.rows(), [])
        self.assertTrue(type(other).objects.filter(pk=other.pk).exists())
        self.assert_touched(True)

    def test_tag_that_disappears_after_the_list_counts_as_removed(self):
        TagFactory(repository=self.repo, name="gone")
        with mock.patch.object(self.registry, "list_tags", return_value=["gone"]):
            self.assertEqual(sync_repository(self.repo), SyncResult(removed=1))

    def test_repeated_run_changes_nothing(self):
        self.registry.push("alice/web", "v1")
        sync_repository(self.repo, event_time=PUSHED)
        Repository.objects.update(updated_at=self.old)
        rows = self.rows()
        self.assertEqual(sync_repository(self.repo, event_time=LATER), SyncResult())
        self.assertEqual(self.rows(), rows)
        self.assert_touched(False)

    def test_registry_failure_changes_nothing(self):
        TagFactory(repository=self.repo, name="v1")
        self.registry.push("alice/web", "v2")
        rows = self.rows()
        for error in (RegistryUnavailable("down"), RegistryError("refused")):
            with self.subTest(error=error), mock.patch.object(self.registry, "get_tag_info", side_effect=error):
                with self.assertLogs(LOGGER, "ERROR") as logs, self.assertRaises(type(error)):
                    sync_repository(self.repo)
                self.assertEqual((logs.records[0].getMessage(), logs.records[0].repo), ("Sync failed", "alice/web"))
                self.assertIsNotNone(logs.records[0].exc_info)
        self.assertEqual(self.rows(), rows)
        self.assert_touched(False)

    def test_repository_deleted_in_the_meantime(self):
        self.registry.push("alice/web", "v1")
        Repository.objects.all().delete()
        self.assertEqual(sync_repository(self.repo), SyncResult())


class FindRepositoryTests(TestCase):
    def test_paths(self):
        user_repo = RepositoryFactory(owner_user=UserFactory(username="alice"), name="web")
        official = RepositoryFactory(official=True, name="nginx")
        expected = {"alice/web": user_repo, "nginx": official}
        for path in ("web", "alice/nginx", "a/b/c", ""):
            expected[path] = None
        for path, repo in expected.items():
            with self.subTest(path=path):
                self.assertEqual(find_repository(path), repo)


class CreatePushedRepositoryTests(SyncTestCase):
    def setUp(self):
        super().setUp()
        self.alice = UserFactory(username="alice")

    def create(self, path, username="alice"):
        self.registry.push(path, "v1")
        return create_pushed_repository(path, username)

    def test_own_namespace(self):
        repo = self.create("alice/web")
        self.assertEqual((repo.owner_user, repo.created_by, repo.visibility), (self.alice, self.alice, "PUBLIC"))

    def test_organization_of_a_member(self):
        organization = OrganizationFactory(namespace="acme")
        self.assertIsNone(self.create("acme/web"))
        MembershipFactory(organization=organization, user=self.alice)
        repo = self.create("acme/web")
        self.assertEqual((repo.owner_org, repo.created_by), (organization, self.alice))

    def test_refused(self):
        UserFactory(username="bobby")
        UserFactory(username="chief", admin=True)
        cases = (
            ("bobby/web", "alice"),
            ("nobody/web", "alice"),
            ("alice/web", "nobody"),
            ("alice/web", ""),
            ("chief/web", "chief"),
            ("nginx", "chief"),
            ("alice/web/more", "alice"),
        )
        for path, username in cases:
            with self.subTest(path=path, username=username):
                self.assertIsNone(self.create(path, username))
        self.assertFalse(Repository.objects.exists())

    def test_without_tags_in_the_registry(self):
        self.assertIsNone(create_pushed_repository("alice/web", "alice"))
        self.assertFalse(Repository.objects.exists())

    def test_created_by_another_request_in_the_meantime(self):
        repo = RepositoryFactory(owner_user=self.alice, name="web")
        self.assertEqual(self.create("alice/web"), repo)
