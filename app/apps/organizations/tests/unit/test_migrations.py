from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("organizations", "0001_initial")]
AFTER = [("organizations", "0002_organization_namespace")]


def migrate(target):
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


class OrganizationNamespaceMigrationTests(TransactionTestCase):
    def setUp(self):
        self.addCleanup(lambda: migrate(MigrationExecutor(connection).loader.graph.leaf_nodes()))

    def test_old_name_becomes_the_namespace_and_the_first_name(self):
        old_apps = migrate(BEFORE)
        owner = old_apps.get_model("accounts", "User").objects.create(username="alice", email="alice@example.com")
        old_apps.get_model("organizations", "Organization").objects.create(name="acme", owner=owner)
        organization = migrate(AFTER).get_model("organizations", "Organization").objects.get()
        self.assertEqual((organization.namespace, organization.name), ("acme", "acme"))
