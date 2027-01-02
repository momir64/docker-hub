from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.registry.client import get_registry_client, reset_registry_client
from apps.registry.exceptions import RegistryError
from apps.repositories.models import Tag
from apps.repositories.tests.factories import RepositoryFactory, TagFactory


class SyncRegistryTests(TestCase):
    def setUp(self):
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()
        self.web = RepositoryFactory(owner_user=UserFactory(username="alice"), name="web")
        self.nginx = RepositoryFactory(official=True, name="nginx")
        TagFactory(repository=self.web, name="gone")
        self.registry.push("alice/web", "v1")
        self.registry.push("nginx", "v1")
        self.stdout, self.stderr = StringIO(), StringIO()

    def run_command(self, *args):
        call_command("sync_registry", *args, stdout=self.stdout, stderr=self.stderr)
        return self.stdout.getvalue()

    def tags(self):
        return sorted(str(tag) for tag in Tag.objects.all())

    def test_all_repositories(self):
        with self.assertLogs("apps.registry.sync", "INFO") as logs:
            output = self.run_command()
        self.assertIn("Repositories synced: 2. Tags added: 2, updated: 0, removed: 1.", output)
        self.assertEqual(self.tags(), ["alice/web:v1", "nginx:v1"])
        self.assertEqual([record.getMessage() for record in logs.records], ["Sync finished"] * 2)

    def test_one_repository(self):
        self.assertIn("Repositories synced: 1. Tags added: 1,", self.run_command("--repository", "nginx"))
        self.assertEqual(self.tags(), ["alice/web:gone", "nginx:v1"])
        self.run_command("--repository", "alice/web")
        self.assertEqual(self.tags(), ["alice/web:v1", "nginx:v1"])

    def test_unknown_repository(self):
        with self.assertRaisesMessage(CommandError, "Repository alice/nope does not exist."):
            self.run_command("--repository", "alice/nope")

    def test_registry_down(self):
        self.registry.simulate_down()
        with self.assertRaisesMessage(CommandError, "The registry is unavailable") as caught:
            self.run_command()
        self.assertEqual(caught.exception.returncode, 1)
        self.assertEqual(self.tags(), ["alice/web:gone"])

    def test_one_refused_repository_does_not_stop_the_others(self):
        list_tags = self.registry.list_tags

        def refuse_web(path):
            if path == "alice/web":
                raise RegistryError("refused")
            return list_tags(path)

        with mock.patch.object(self.registry, "list_tags", side_effect=refuse_web):
            with self.assertRaisesMessage(CommandError, "Repositories that failed: 1."):
                self.run_command()
        self.assertIn("alice/web: refused", self.stderr.getvalue())
        self.assertEqual(self.tags(), ["alice/web:gone", "nginx:v1"])
