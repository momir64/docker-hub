from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.repositories import services
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, TeamRepositoryPermissionFactory

MINE = reverse("repositories:mine")
CREATE = reverse("repositories:create")
LOGIN = reverse("accounts:login")


class RepositoryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.bobby = UserFactory(username="bobby")
        cls.admins = [UserFactory(admin=True), UserFactory(super_admin=True)]
        cls.acme = OrganizationFactory(name="acme")
        MembershipFactory(user=cls.alice, organization=cls.acme)

    def setUp(self):
        self.client.force_login(self.alice)


class RepositoryCreateTests(RepositoryTestCase):
    def post(self, **overrides):
        data = {"owner": "me", "name": "web", "description": "My site", "visibility": "PUBLIC"}
        return self.client.post(CREATE, data | overrides)

    def test_role_matrix(self):
        self.assertContains(self.client.get(CREATE), "New repository")
        for admin in self.admins:
            with self.subTest(role=admin.role):
                self.client.force_login(admin)
                self.assertEqual(self.client.get(CREATE).status_code, 403)
                self.assertEqual(self.post().status_code, 403)
        self.client.logout()
        for response in (self.client.get(CREATE), self.post()):
            self.assertRedirects(response, f"{LOGIN}?next={CREATE}", fetch_redirect_response=False)
        self.assertFalse(Repository.objects.exists())

    def test_create_for_the_user_and_for_an_organization(self):
        for owner, name, path in (("me", "web", "alice/web"), ("acme", "api", "acme/api")):
            with self.subTest(owner=owner):
                with self.assertLogs(services.logger, "INFO") as logs:
                    response = self.post(owner=owner, name=name, visibility="PRIVATE")
                self.assertRedirects(response, f"/r/{path}/", fetch_redirect_response=False)
                self.assertEqual(logs.records[0].getMessage(), "Repository created")
                self.assertEqual(logs.records[0].repo, path)
                repo = Repository.objects.get(name=name)
                self.assertEqual((repo.registry_path, repo.visibility), (path, Visibility.PRIVATE))
                self.assertEqual((repo.description, repo.created_by), ("My site", self.alice))
        self.assertContains(self.client.get(MINE), "Repository acme/api has been created.")

    def test_owner_is_preselected_from_the_address(self):
        self.assertContains(self.client.get(f"{CREATE}?owner=acme"), '<option value="acme" selected>acme</option>')
        self.assertContains(self.client.get(CREATE), '<option value="me" selected>Me</option>')
        self.assertNotContains(self.client.get(f"{CREATE}?owner=unknown"), "unknown")

    def test_invalid_input_shows_the_errors_and_keeps_the_values(self):
        RepositoryFactory(owner_user=self.alice, name="taken")
        OrganizationFactory(name="other")
        cases = (
            ({"name": "My Repo"}, "name", "Use 2 to 100 lowercase letters and digits"),
            ({"name": "taken"}, "name", "This name is already taken."),
            ({"name": ""}, "name", "This field is required."),
            ({"description": "x" * 101}, "description", "at most 100 characters"),
            ({"owner": "other"}, "owner", "Select a valid choice."),
            ({"visibility": "SECRET"}, "visibility", "Select a valid choice."),
        )
        for overrides, field, message in cases:
            with self.subTest(**overrides):
                response = self.post(**overrides)
                self.assertContains(response, message)
                self.assertEqual(list(response.context["form"].errors), [field])
                self.assertEqual(response.context["form"]["name"].value(), overrides.get("name", "web"))
        self.assertEqual(Repository.objects.count(), 1)


class RepositoryHomeTests(RepositoryTestCase):
    def listed(self, query=""):
        response = self.client.get(f"{MINE}{query}")
        self.assertEqual(response.status_code, 200)
        return [repo.registry_path for repo in response.context["page_obj"]]

    def add(self, name, owner=None, **fields):
        owners = {"owner_user": self.alice} if owner is None else {"owner_user": None, "owner_org": owner}
        return RepositoryFactory(name=name, **owners, **fields)

    def test_anonymous_and_admins_are_sent_elsewhere(self):
        for admin in self.admins:
            with self.subTest(role=admin.role):
                self.client.force_login(admin)
                self.assertRedirects(
                    self.client.get(MINE), reverse("repositories:official_list"), fetch_redirect_response=False
                )
        self.client.logout()
        self.assertRedirects(self.client.get(MINE), f"{LOGIN}?next={MINE}", fetch_redirect_response=False)

    def test_lists_only_visible_repositories_of_the_user_and_the_organizations(self):
        self.add("web", private=True)
        self.add("api", self.acme)
        granted = self.add("granted", self.acme, private=True)
        self.add("hidden", self.acme, private=True)
        permission = TeamRepositoryPermissionFactory(team__organization=self.acme, repository=granted)
        permission.team.memberships.create(user=self.alice)
        RepositoryFactory(owner_user=self.bobby, name="public")
        RepositoryFactory(owner_user=self.bobby, name="secret", private=True)
        RepositoryFactory(official=True, name="nginx")

        self.assertCountEqual(self.listed(), ["alice/web", "acme/api", "acme/granted"])
        self.client.force_login(self.acme.owner)
        self.assertCountEqual(self.listed(), ["acme/api", "acme/granted", "acme/hidden"])

    def test_filters(self):
        self.add("web")
        self.add("web-private", private=True)
        self.add("web", self.acme)
        OrganizationFactory(name="other")
        cases = (
            ("?q=priv", ["alice/web-private"]),
            ("?owner=me", ["alice/web", "alice/web-private"]),
            ("?owner=acme", ["acme/web"]),
            ("?visibility=PRIVATE", ["alice/web-private"]),
            ("?q=web&owner=me&visibility=PUBLIC", ["alice/web"]),
            ("?owner=other&visibility=SECRET", ["alice/web", "alice/web-private", "acme/web"]),
        )
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertCountEqual(self.listed(query), expected)

    def test_row_shows_owner_visibility_badge_and_last_update(self):
        self.acme.verified_publisher = True
        self.acme.save()
        moment = datetime(2026, 12, 27, 10, 30, tzinfo=UTC)
        with patch("django.utils.timezone.now", return_value=moment):
            repo = self.add("api", self.acme, description="<b>Api</b>")
        response = self.client.get(MINE)
        self.assertContains(response, f'<a href="{repo.get_absolute_url()}">acme/api</a>', html=True)
        for text in ("<td>acme</td>", "<td>Public</td>", "Verified Publisher", "2026-12-27 10:30 UTC", "&lt;b&gt;Api"):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_last_updated_first_with_twelve_per_page(self):
        now = timezone.now()
        for number in range(13):
            repo = self.add(f"repo-{number:02}")
            Repository.objects.filter(pk=repo.pk).update(updated_at=now - timedelta(hours=number))
        first = self.listed("?q=repo")
        self.assertEqual(first, [f"alice/repo-{number:02}" for number in range(12)])
        self.assertEqual(self.listed("?q=repo&page=2"), ["alice/repo-12"])
        self.assertContains(self.client.get(f"{MINE}?q=repo"), 'href="?q=repo&amp;page=2"')
        self.assertEqual(self.client.get(f"{MINE}?page=3").status_code, 404)

    def test_empty_states(self):
        response = self.client.get(MINE)
        self.assertContains(response, "You have no repositories yet.")
        self.assertContains(response, f'href="{CREATE}"')
        self.assertContains(self.client.get(f"{MINE}?q=web"), "No repositories match the filters.")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        def add_repositories(count):
            for number in range(count):
                self.add(f"{count}-{number}", self.acme if number % 2 else None)

        # Session, user, owners for the filter, count and the page itself.
        add_repositories(3)
        with self.assertNumQueries(5):
            self.client.get(MINE)
        add_repositories(27)
        with self.assertNumQueries(5):
            self.client.get(MINE)
