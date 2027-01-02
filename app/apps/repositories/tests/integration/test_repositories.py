from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.registry.client import get_registry_client, reset_registry_client
from apps.registry.exceptions import RegistryError
from apps.repositories import access, services
from apps.repositories.enums import AccessLevel, Visibility
from apps.repositories.models import Repository, Star, Tag
from apps.repositories.tests.factories import (
    RepositoryFactory,
    StarFactory,
    TagFactory,
    TeamRepositoryPermissionFactory,
)

MINE = reverse("repositories:mine")
CREATE = reverse("repositories:create")
LOGIN = reverse("accounts:login")


class RepositoryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.bobby = UserFactory(username="bobby")
        cls.admins = [UserFactory(admin=True), UserFactory(super_admin=True)]
        cls.acme = OrganizationFactory(namespace="acme", name="Acme Corporation")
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
        OrganizationFactory(namespace="other")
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
        OrganizationFactory(namespace="other")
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

    def test_card_shows_visibility_badge_stars_and_last_update(self):
        self.acme.verified_publisher = True
        self.acme.save()
        moment = datetime(2026, 12, 27, 10, 30, tzinfo=UTC)
        with patch("django.utils.timezone.now", return_value=moment):
            repo = self.add("api", self.acme, description="<b>Api</b>")
        response = self.client.get(MINE)
        self.assertContains(response, f'<a href="{repo.get_absolute_url()}">acme/api</a>', html=True)
        for text in ("</span> Public</span>", "0 stars", "Verified Publisher", "2026-12-27 10:30 UTC", "&lt;b&gt;Api"):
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


class RepositoryPageTestCase(RepositoryTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.web = RepositoryFactory(owner_user=cls.alice, name="web", description="<b>Site</b>")
        cls.secret = RepositoryFactory(owner_user=cls.alice, name="secret", private=True)
        cls.api = RepositoryFactory(owner_user=None, owner_org=cls.acme, created_by=cls.acme.owner, name="api")
        cls.hidden = RepositoryFactory(
            owner_user=None, owner_org=cls.acme, created_by=cls.acme.owner, name="hidden", private=True
        )
        cls.nginx = RepositoryFactory(official=True, name="nginx")
        cls.reader, cls.writer, cls.manager = (
            cls.member_with(level) for level in (AccessLevel.READ, AccessLevel.WRITE, AccessLevel.ADMIN)
        )

    @classmethod
    def member_with(cls, level):
        user = UserFactory()
        MembershipFactory(user=user, organization=cls.acme)
        permission = TeamRepositoryPermissionFactory(
            team__organization=cls.acme, repository=cls.hidden, access=level
        )
        permission.team.memberships.create(user=user)
        return user

    def sign_in(self, user):
        self.client.logout()
        if user:
            self.client.force_login(user)

    def assert_statuses(self, page, cases):
        for label, user, repo, status in cases:
            with self.subTest(label, repo=str(repo)):
                self.sign_in(user)
                self.assertEqual(self.client.get(f"{repo.get_absolute_url()}{page}").status_code, status)


class RepositoryDetailTests(RepositoryPageTestCase):
    def test_access_matrix(self):
        self.assert_statuses(
            "",
            (
                ("anonymous", None, self.web, 200),
                ("anonymous", None, self.secret, 404),
                ("anonymous", None, self.nginx, 200),
                ("other user", self.bobby, self.web, 200),
                ("other user", self.bobby, self.secret, 404),
                ("owner", self.alice, self.secret, 200),
                ("member without a grant", self.alice, self.api, 200),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 200),
                ("team WRITE", self.writer, self.hidden, 200),
                ("team ADMIN", self.manager, self.hidden, 200),
                ("organization owner", self.acme.owner, self.hidden, 200),
                *(("admin", admin, self.web, 200) for admin in self.admins),
                *(("admin", admin, self.secret, 404) for admin in self.admins),
            ),
        )

    def test_unknown_repository_looks_like_a_hidden_one(self):
        for path in ("/r/alice/nothing/", "/r/nobody/web/", "/_/web/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_denied_access_is_logged(self):
        self.sign_in(self.bobby)
        with self.assertLogs(access.logger, "WARNING") as logs:
            self.client.get(self.secret.get_absolute_url())
        self.assertEqual((logs.records[0].user, logs.records[0].repo), ("bobby", "alice/secret"))

    def test_overview(self):
        self.alice.sponsored_oss = True
        self.alice.save()
        Repository.objects.filter(pk=self.web.pk).update(updated_at=datetime(2026, 12, 27, 10, 30, tzinfo=UTC))
        StarFactory(repository=self.web)
        response = self.client.get(self.web.get_absolute_url())
        for text in (
            ">alice/web</h1>",
            "Sponsored OSS",
            "Public",
            "&lt;b&gt;Site&lt;/b&gt;",
            '<dd class="mb-0"><a href="/u/alice/">alice</a></dd>',
            '</span> 1<span class="visually-hidden"> star</span>',
            "2026-12-27 10:30 UTC",
            "No tags yet, push an image",
            'value="docker login localhost:8080"',
            'value="docker tag local-image localhost:8080/alice/web:latest"',
            'value="docker push localhost:8080/alice/web:latest"',
            'value="docker pull localhost:8080/alice/web:latest"',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_owner_links_to_the_organization_for_everyone(self):
        for user in (self.alice, self.acme.owner, self.bobby, self.admins[0], None):
            with self.subTest(user=str(user)):
                self.sign_in(user)
                response = self.client.get(self.api.get_absolute_url())
                self.assertContains(response, '<a href="/orgs/acme/">Acme Corporation</a>')

    def test_official_repository_has_no_owner(self):
        response = self.client.get(self.nginx.get_absolute_url())
        self.assertNotContains(response, "<dt>Owner</dt>")
        self.assertNotContains(response, 'href="/u/')

    def test_commands_follow_the_access(self):
        everything = ["login", "tag", "push", "pull"]
        cases = (
            ("anonymous", None, self.web, ["pull"]),
            ("anonymous", None, self.nginx, ["pull"]),
            ("other user", self.bobby, self.web, ["pull"]),
            ("admin", self.admins[0], self.web, ["pull"]),
            ("team READ, private", self.reader, self.hidden, ["login", "pull"]),
            ("team WRITE", self.writer, self.hidden, everything),
            ("owner", self.alice, self.web, everything),
            ("admin", self.admins[0], self.nginx, everything),
        )
        for label, user, repo, expected in cases:
            with self.subTest(label, repo=str(repo)):
                self.sign_in(user)
                html = self.client.get(repo.get_absolute_url()).content.decode()
                self.assertEqual([name for name in everything if f'value="docker {name} ' in html], expected)

    def test_empty_repository_mentions_pushing_only_with_write(self):
        for page in ("", "tags/"):
            for user, repo, can_push in (
                (None, self.web, False),
                (self.reader, self.hidden, False),
                (self.writer, self.hidden, True),
            ):
                with self.subTest(page=page, user=str(user)):
                    self.sign_in(user)
                    response = self.client.get(f"{repo.get_absolute_url()}{page}")
                    self.assertContains(response, "No tags yet")
                    check = self.assertContains if can_push else self.assertNotContains
                    check(response, "push an image")

    def test_tabs_follow_the_access(self):
        cases = (
            (self.reader, self.hidden, "/r/acme/hidden/", False),
            (self.writer, self.hidden, "/r/acme/hidden/", False),
            (self.manager, self.hidden, "/r/acme/hidden/", True),
            (None, self.nginx, "/_/nginx/", False),
            (self.admins[0], self.nginx, "/_/nginx/", True),
        )
        for user, repo, path, manages in cases:
            with self.subTest(path=path, user=str(user)):
                self.sign_in(user)
                tabs = self.client.get(repo.get_absolute_url()).context["tabs"]
                expected = [path, f"{path}tags/"] + ([f"{path}settings/"] if manages else [])
                self.assertEqual([tab["url"] for tab in tabs], expected)
                self.assertEqual([tab["label"] for tab in tabs if tab["active"]], ["Overview"])


class OrganizationNameTests(RepositoryTestCase):
    """The name of an organization is free text and not unique, so it must not decide anything."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other = OrganizationFactory(namespace="evilorg", owner=cls.alice)
        cls.personal = RepositoryFactory(owner_user=cls.bobby, name="api")
        cls.api, cls.other_api = (
            RepositoryFactory(owner_user=None, owner_org=owner, name="api") for owner in (cls.acme, cls.other)
        )

    # The name of another organization, its namespace, a user, the option "Me" and names that are no part of a URL.
    NAMES = ("Acme Corporation", "acme", "bobby", "me", "Evil Org", "a/b")

    def rename(self, name):
        self.other.name = name
        self.other.save()

    def test_every_repository_keeps_its_own_page(self):
        repos = (("acme/api", self.api), ("evilorg/api", self.other_api), ("bobby/api", self.personal))
        for name in self.NAMES:
            self.rename(name)
            for path, repo in repos:
                with self.subTest(name=name, path=path):
                    response = self.client.get(f"/r/{path}/")
                    self.assertContains(response, f'value="docker pull localhost:8080/{path}:latest"')
                    self.assertEqual(response.context["repo"], repo)

    def test_lists_and_filter_use_the_namespace(self):
        for name in self.NAMES:
            self.rename(name)
            for query, expected in (("", ["acme/api", "evilorg/api"]), ("?owner=evilorg", ["evilorg/api"])):
                with self.subTest(name=name, query=query):
                    response = self.client.get(f"{MINE}{query}")
                    self.assertCountEqual([repo.registry_path for repo in response.context["page_obj"]], expected)

    def test_repository_is_created_for_the_chosen_owner(self):
        for number, name in enumerate(self.NAMES):
            self.rename(name)
            for owner, expected in (("acme", self.acme), ("evilorg", self.other), ("me", None)):
                with self.subTest(name=name, owner=owner):
                    repo_name = f"{owner}-{number}"
                    self.client.post(CREATE, {"owner": owner, "name": repo_name, "visibility": "PUBLIC"})
                    self.assertEqual(Repository.objects.get(name=repo_name).owner_org, expected)

    def test_deleting_a_tag_leaves_the_images_of_the_other_organization(self):
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        registry = get_registry_client()
        for path in ("acme/api", "evilorg/api"):
            for tag in ("v1", "v2"):
                registry.push(path, tag)
        self.rename("acme")
        services.delete_tag(TagFactory(repository=self.other_api, name="v1"))
        self.assertEqual(registry.list_tags("evilorg/api"), ["v2"])
        self.assertEqual(registry.list_tags("acme/api"), ["v1", "v2"])


class RepositorySettingsTests(RepositoryPageTestCase):
    def setUp(self):
        super().setUp()
        self.path = f"{self.web.get_absolute_url()}settings/"

    def post(self, **overrides):
        return self.client.post(self.path, {"description": "New", "visibility": "PRIVATE"} | overrides)

    def test_access_matrix(self):
        self.assert_statuses(
            "settings/",
            (
                ("owner", self.alice, self.web, 200),
                ("other user", self.bobby, self.web, 403),
                ("other user", self.bobby, self.secret, 404),
                ("member without a grant", self.alice, self.api, 403),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 403),
                ("team WRITE", self.writer, self.hidden, 403),
                ("team ADMIN", self.manager, self.hidden, 200),
                ("organization owner", self.acme.owner, self.hidden, 200),
                ("regular user", self.alice, self.nginx, 403),
                *(("admin", admin, self.nginx, 200) for admin in self.admins),
                *(("admin", admin, self.web, 403) for admin in self.admins),
            ),
        )

    def test_anonymous_is_sent_to_login_whether_or_not_the_repository_exists(self):
        self.client.logout()
        for path in (self.path, "/r/alice/secret/settings/", "/r/alice/nothing/settings/"):
            for method in (self.client.get, self.client.post):
                with self.subTest(path=path, method=method.__name__):
                    self.assertRedirects(method(path), f"{LOGIN}?next={path}", fetch_redirect_response=False)

    def test_update_is_saved_and_logged(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.post()
        self.assertRedirects(response, "/r/alice/web/", fetch_redirect_response=False)
        self.assertEqual((logs.records[0].getMessage(), logs.records[0].repo), ("Repository updated", "alice/web"))
        self.web.refresh_from_db()
        self.assertEqual((self.web.description, self.web.visibility), ("New", Visibility.PRIVATE))
        self.assertContains(self.client.get(response.url), "Repository alice/web has been updated.")

    def test_forbidden_update_changes_nothing(self):
        self.sign_in(self.bobby)
        self.assertEqual(self.post().status_code, 403)
        self.web.refresh_from_db()
        self.assertEqual((self.web.description, self.web.visibility), ("<b>Site</b>", Visibility.PUBLIC))

    def test_name_cannot_change(self):
        self.post(name="other")
        self.web.refresh_from_db()
        self.assertEqual(self.web.name, "web")

    def test_page_shows_the_current_values_inside_the_shell(self):
        response = self.client.get(self.path)
        self.assertEqual(
            response.context["form"].initial, {"name": "web", "description": "<b>Site</b>", "visibility": "PUBLIC"}
        )
        self.assertContains(response, ">alice/web</h1>")
        self.assertContains(response, "The name cannot be changed.")
        self.assertContains(response, "Danger zone")
        self.assertContains(response, 'href="/r/alice/web/delete/"')
        self.assertNotContains(response, "docker login")

    def test_invalid_input_shows_the_errors(self):
        for overrides in ({"description": "x" * 101}, {"visibility": "SECRET"}):
            with self.subTest(**overrides):
                response = self.post(**overrides)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["form"].errors), list(overrides))
        self.web.refresh_from_db()
        self.assertEqual(self.web.description, "<b>Site</b>")


class RepositoryDeleteTests(RepositoryPageTestCase):
    path = "/r/alice/web/delete/"

    def setUp(self):
        super().setUp()
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()
        self.registry.push("alice/web", "v1")
        TagFactory(repository=self.web, name="v1")
        StarFactory(repository=self.web, user=self.bobby)

    def assert_kept(self):
        self.assertTrue(Repository.objects.filter(pk=self.web.pk).exists())
        self.assertEqual((self.web.tags.count(), self.web.stars.count()), (1, 1))
        self.assertEqual(self.registry.repositories["alice/web"].keys(), {"v1"})

    def test_access_matrix(self):
        self.assert_statuses(
            "delete/",
            (
                ("owner", self.alice, self.web, 200),
                ("other user", self.bobby, self.web, 403),
                ("other user", self.bobby, self.secret, 404),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 403),
                ("team WRITE", self.writer, self.hidden, 403),
                ("team ADMIN", self.manager, self.hidden, 200),
                ("organization owner", self.acme.owner, self.hidden, 200),
                ("regular user", self.alice, self.nginx, 403),
                *(("admin", admin, self.nginx, 200) for admin in self.admins),
                *(("admin", admin, self.web, 403) for admin in self.admins),
            ),
        )

    def test_anonymous_is_sent_to_login_whether_or_not_the_repository_exists(self):
        self.client.logout()
        for path in (self.path, "/r/alice/secret/delete/", "/r/alice/nothing/delete/"):
            for method in (self.client.get, self.client.post):
                with self.subTest(path=path, method=method.__name__):
                    self.assertRedirects(method(path), f"{LOGIN}?next={path}", fetch_redirect_response=False)
        self.assert_kept()

    def test_forbidden_post_changes_nothing(self):
        self.sign_in(self.writer)
        self.assertEqual(self.client.post("/r/acme/hidden/delete/", {"confirm_name": "hidden"}).status_code, 403)
        self.assertTrue(Repository.objects.filter(pk=self.hidden.pk).exists())
        self.assertEqual(self.registry.calls, [])

    def test_confirmation_page_deletes_nothing(self):
        response = self.client.get(self.path)
        self.assertContains(response, 'data-confirm-name="web"')
        self.assertContains(response, 'href="/r/alice/web/settings/"')
        self.assert_kept()

    def test_opens_as_a_page_and_as_a_dialog(self):
        settings = self.client.get("/r/alice/web/settings/")
        self.assertContains(settings, f'href="{self.path}" data-dialog>')
        self.assertTemplateUsed(self.client.get(self.path), "common/layout/dialog_page.html")
        dialog = self.client.get(self.path, headers={"X-Requested-With": "XMLHttpRequest"})
        self.assertTemplateUsed(dialog, "common/layout/dialog_fragment.html")
        self.assertNotContains(dialog, "<html")
        self.assertContains(dialog, 'data-confirm-name="web"')

    def test_wrong_name_is_rejected(self):
        for name in ("", "Web", "alice/web", "secret"):
            with self.subTest(name=name):
                response = self.client.post(self.path, {"confirm_name": name})
                self.assertContains(response, "The name does not match.")
        self.assertEqual(self.registry.calls, [])
        self.assert_kept()

    def test_typed_name_deletes_the_repository_with_everything(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.client.post(self.path, {"confirm_name": "web"})
        self.assertRedirects(response, MINE, fetch_redirect_response=False)
        self.assertFalse(Repository.objects.filter(pk=self.web.pk).exists())
        self.assertFalse(Tag.objects.exists() or Star.objects.exists())
        self.assertEqual(self.registry.list_tags("alice/web"), [])
        record = logs.records[0]
        self.assertEqual((record.getMessage(), record.repo, record.manifests), ("Repository deleted", "alice/web", 1))
        self.assertContains(self.client.get(MINE), "Repository alice/web has been deleted.")
        self.assertEqual(self.client.get("/r/alice/web/").status_code, 404)

    def test_official_repository_returns_to_the_official_list(self):
        self.sign_in(self.admins[0])
        response = self.client.post("/_/nginx/delete/", {"confirm_name": "nginx"})
        self.assertRedirects(response, reverse("repositories:official_list"), fetch_redirect_response=False)
        self.assertFalse(Repository.objects.filter(pk=self.nginx.pk).exists())

    def test_registry_down_shows_the_error_and_keeps_everything(self):
        self.registry.simulate_down()
        with self.assertLogs(services.logger, "ERROR"):
            response = self.client.post(self.path, {"confirm_name": "web"})
        self.assertContains(response, "The registry is not available right now", status_code=503)
        self.assert_kept()

    def test_refused_request_shows_the_error_and_keeps_everything(self):
        with (
            patch.object(self.registry, "delete_manifest", side_effect=RegistryError("refused")),
            self.assertLogs(services.logger, "ERROR"),
        ):
            response = self.client.post(self.path, {"confirm_name": "web"})
        self.assertContains(response, "The registry is not available right now", status_code=503)
        self.assert_kept()
