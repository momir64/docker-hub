from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.registry.client import get_registry_client, reset_registry_client
from apps.repositories import services
from apps.repositories.enums import Visibility
from apps.repositories.models import Repository
from apps.repositories.tests.factories import RepositoryFactory, TagFactory

LIST = reverse("repositories:official_list")
CREATE = reverse("repositories:official_create")
LOGIN = reverse("accounts:login")


class OfficialTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.admin = UserFactory(admin=True)
        cls.super_admin = UserFactory(super_admin=True)
        cls.admins = (cls.admin, cls.super_admin)

    def setUp(self):
        self.client.force_login(self.admin)

    def assert_only_admins(self, path):
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                self.client.force_login(self.alice)
                self.assertEqual(method(path).status_code, 403)
                self.client.logout()
                self.assertRedirects(method(path), f"{LOGIN}?next={path}", fetch_redirect_response=False)


class OfficialListTests(OfficialTestCase):
    def listed(self, query=""):
        response = self.client.get(f"{LIST}{query}")
        self.assertEqual(response.status_code, 200)
        return [repo.registry_path for repo in response.context["page_obj"]]

    def test_only_admins_open_it(self):
        self.assert_only_admins(LIST)

    def test_every_admin_sees_all_official_repositories_and_no_others(self):
        RepositoryFactory(official=True, name="nginx", created_by=self.admin)
        RepositoryFactory(official=True, name="hardened", private=True)
        RepositoryFactory(owner_user=self.alice, name="web")
        for admin in self.admins:
            with self.subTest(role=admin.role):
                self.client.force_login(admin)
                self.assertCountEqual(self.listed(), ["nginx", "hardened"])

    def test_filter_by_name(self):
        for name in ("nginx", "nginx-extra", "redis"):
            RepositoryFactory(official=True, name=name)
        self.assertCountEqual(self.listed("?q=NGINX"), ["nginx", "nginx-extra"])
        self.assertContains(self.client.get(f"{LIST}?q=nginx"), f'href="{LIST}">Clear</a>')

    def test_card_links_to_the_page_and_shows_the_badges(self):
        RepositoryFactory(official=True, name="hardened", private=True)
        response = self.client.get(LIST)
        self.assertContains(response, '<a href="/_/hardened/">hardened</a>', html=True)
        for text in ("Docker Official Image", "</span> Private</span>", "0 stars"):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_last_updated_first_with_twelve_per_page(self):
        now = timezone.now()
        for number in range(13):
            repo = RepositoryFactory(official=True, name=f"image-{number:02}")
            Repository.objects.filter(pk=repo.pk).update(updated_at=now - timedelta(hours=number))
        self.assertEqual(self.listed("?q=image"), [f"image-{number:02}" for number in range(12)])
        self.assertEqual(self.listed("?q=image&page=2"), ["image-12"])
        self.assertContains(self.client.get(f"{LIST}?q=image"), 'href="?q=image&amp;page=2"')

    def test_empty_states(self):
        response = self.client.get(LIST)
        self.assertContains(response, "There are no official repositories yet.")
        self.assertContains(response, f'href="{CREATE}"')
        self.assertContains(self.client.get(f"{LIST}?q=web"), "No official repositories match the filter.")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        # Session, user, count and the page itself.
        for count in (3, 9):
            for number in range(count):
                RepositoryFactory(official=True, name=f"image-{count}-{number}")
            with self.subTest(count=count), self.assertNumQueries(4):
                self.client.get(LIST)


class OfficialCreateTests(OfficialTestCase):
    def post(self, **overrides):
        data = {"name": "nginx", "description": "Web server", "visibility": "PUBLIC"}
        return self.client.post(CREATE, data | overrides)

    def test_only_admins_open_it(self):
        self.assert_only_admins(CREATE)
        self.client.force_login(self.alice)
        self.assertEqual(self.post().status_code, 403)
        self.assertFalse(Repository.objects.exists())

    def test_form_has_no_owner(self):
        response = self.client.get(CREATE)
        self.assertEqual(list(response.context["form"].fields), ["name", "description", "visibility"])
        self.assertContains(response, f'href="{LIST}">Cancel</a>')

    def test_every_admin_creates(self):
        for admin, name in ((self.admin, "nginx"), (self.super_admin, "redis")):
            with self.subTest(role=admin.role):
                self.client.force_login(admin)
                with self.assertLogs(services.logger, "INFO") as logs:
                    response = self.post(name=name, visibility="PRIVATE", owner="alice")
                self.assertRedirects(response, f"/_/{name}/", fetch_redirect_response=False)
                record = logs.records[0]
                self.assertEqual(
                    (record.getMessage(), record.repo, record.owner), ("Repository created", name, "official")
                )
                repo = Repository.objects.get(name=name)
                self.assertEqual((repo.is_official, repo.owner_user, repo.created_by), (True, None, admin))
                self.assertEqual((repo.description, repo.visibility), ("Web server", Visibility.PRIVATE))
                self.assertContains(self.client.get(response.url), f"Repository {name} has been created.")

    def test_invalid_input_shows_the_errors_and_keeps_the_values(self):
        RepositoryFactory(official=True, name="redis")
        cases = (
            ({"name": "alice"}, "name", "This name is already taken."),
            ({"name": "redis"}, "name", "This name is already taken."),
            ({"name": "library"}, "name", "This name is reserved."),
            ({"name": "My Image"}, "name", "Use 2 to 100 lowercase letters and digits"),
            ({"name": ""}, "name", "This field is required."),
            ({"description": "x" * 101}, "description", "at most 100 characters"),
            ({"visibility": "SECRET"}, "visibility", "Select a valid choice."),
        )
        for overrides, field, message in cases:
            with self.subTest(**overrides):
                response = self.post(**overrides)
                self.assertContains(response, message)
                self.assertEqual(list(response.context["form"].errors), [field])
                self.assertEqual(response.context["form"]["name"].value(), overrides.get("name", "nginx"))
        self.assertEqual(Repository.objects.count(), 1)


class OfficialRepositoryTests(OfficialTestCase):
    """The pages under `/_/<name>/` are the views of every repository, here are the differences."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.nginx = RepositoryFactory(official=True, name="nginx", created_by=cls.admin)
        cls.hardened = RepositoryFactory(official=True, name="hardened", private=True, created_by=cls.admin)
        TagFactory(repository=cls.nginx, name="v1")

    def setUp(self):
        super().setUp()
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()
        self.registry.push("nginx", "v1")

    def test_visitors_read_public_ones_and_do_not_see_private_ones(self):
        for user in (None, self.alice):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for page in ("", "tags/"):
                with self.subTest(user=str(user), page=page):
                    self.assertEqual(self.client.get(f"/_/nginx/{page}").status_code, 200)
                    self.assertEqual(self.client.get(f"/_/hardened/{page}").status_code, 404)

    def test_regular_user_cannot_change_anything(self):
        self.client.force_login(self.alice)
        for page in ("settings/", "delete/", "tags/v1/delete/"):
            for method in (self.client.get, self.client.post):
                with self.subTest(page=page, method=method.__name__):
                    self.assertEqual(method(f"/_/nginx/{page}").status_code, 403)
                    self.assertEqual(method(f"/_/hardened/{page}").status_code, 404)
        self.assertTrue(self.nginx.tags.exists())

    def test_overview_shows_the_badge_and_commands_without_an_owner(self):
        self.client.force_login(self.super_admin)
        response = self.client.get("/_/nginx/")
        for text in (
            ">nginx</h1>",
            "Docker Official Image",
            'value="docker push localhost:8080/nginx:latest"',
            'value="docker pull localhost:8080/nginx:v1"',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertNotContains(response, "<dt>Owner</dt>")

    def test_every_admin_manages_what_another_admin_created(self):
        self.client.force_login(self.super_admin)
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.client.post("/_/nginx/settings/", {"description": "New", "visibility": "PRIVATE"})
            self.assertRedirects(response, "/_/nginx/")
            response = self.client.post("/_/nginx/tags/v1/delete/")
            self.assertRedirects(response, "/_/nginx/tags/")
            self.assertEqual(self.registry.list_tags("nginx"), [])
            response = self.client.post("/_/nginx/delete/", {"confirm_name": "nginx"})
            self.assertRedirects(response, LIST)
        self.assertEqual(
            [(record.getMessage(), record.repo) for record in logs.records],
            [("Repository updated", "nginx"), ("Tag deleted", "nginx"), ("Repository deleted", "nginx")],
        )
        self.assertEqual(self.client.get("/_/nginx/").status_code, 404)
