from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.core.management.commands.seed_demo import PASSWORD, USERS
from apps.repositories.access import get_access
from apps.repositories.enums import AccessLevel, Visibility
from apps.repositories.models import Repository


class SeededWorldTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.users = {user.username: user for user in User.objects.all()}
        cls.repos = {repo.registry_path: repo for repo in Repository.objects.all()}

    def sign_in(self, username):
        self.assertTrue(self.client.login(username=username, password=PASSWORD))

    def test_every_account_signs_in_without_a_forced_password_change(self):
        for username in USERS:
            with self.subTest(username):
                self.sign_in(username)
                self.assertFalse(self.users[username].must_change_password)

    def test_access_of_the_documented_pairs(self):
        expected = {
            ("alice", "acme/secret"): AccessLevel.ADMIN,
            ("bobby", "acme/secret"): AccessLevel.WRITE,
            ("carla", "acme/api"): AccessLevel.ADMIN,
            ("carla", "acme/secret"): AccessLevel.READ,
            ("demoadmin", "hardened"): AccessLevel.ADMIN,
            ("demoadmin", "alice/notes"): AccessLevel.NONE,
        }
        for path, repo in self.repos.items():
            expected[("dylan", path)] = AccessLevel.NONE if repo.visibility == Visibility.PRIVATE else AccessLevel.READ
        for (username, path), level in expected.items():
            with self.subTest(user=username, repo=path):
                self.assertEqual(get_access(self.users[username], self.repos[path]), level)

    def test_repositories_page_of_an_owner_lists_the_seeded_repositories(self):
        self.sign_in("alice")
        response = self.client.get(reverse("repositories:mine"))
        for path in ("alice/web", "alice/notes", "acme/api", "acme/secret"):
            self.assertContains(response, path)
        self.assertNotContains(response, "bobby/tools")
        self.assertEqual(self.client.get(reverse("repositories:mine"), {"page": 2}).status_code, 200)

    def test_private_repository_opens_for_a_team_member_and_not_for_an_outsider(self):
        url = self.repos["acme/secret"].get_absolute_url()
        self.sign_in("bobby")
        self.assertContains(self.client.get(url), "Billing worker")
        self.client.logout()
        self.sign_in("dylan")
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_official_repository_page_is_public(self):
        response = self.client.get(self.repos["nginx"].get_absolute_url())
        self.assertContains(response, "Official build of the nginx web server")
