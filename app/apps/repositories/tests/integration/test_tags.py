from datetime import UTC, datetime, timedelta

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse
from django.views.generic import TemplateView

from apps.registry.client import get_registry_client, reset_registry_client
from apps.repositories import services
from apps.repositories.models import Tag
from apps.repositories.tests.factories import TagFactory
from apps.repositories.tests.integration.test_repositories import RepositoryPageTestCase
from apps.repositories.views.repositories import RepositoryPageMixin

LOGIN = reverse("accounts:login")
NOW = datetime(2026, 12, 27, 10, 30, tzinfo=UTC)
DIGEST = "sha256:" + "ab" * 32


class RepositoryTagsTests(RepositoryPageTestCase):
    def listed(self, query=""):
        response = self.client.get(f"/r/alice/web/tags/{query}")
        self.assertEqual(response.status_code, 200)
        return [tag.name for tag in response.context["page_obj"]]

    def add_three(self):
        for name, size, age in (("v2", 3000, 2), ("latest", 1000, 0), ("v1", 2000, 1)):
            TagFactory(repository=self.web, name=name, size_bytes=size, pushed_at=NOW - timedelta(days=age))

    def test_access_matrix(self):
        self.assert_statuses(
            "tags/",
            (
                ("anonymous", None, self.web, 200),
                ("anonymous", None, self.secret, 404),
                ("anonymous", None, self.nginx, 200),
                ("other user", self.bobby, self.web, 200),
                ("other user", self.bobby, self.secret, 404),
                ("owner", self.alice, self.secret, 200),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 200),
                ("team WRITE", self.writer, self.hidden, 200),
                ("team ADMIN", self.manager, self.hidden, 200),
                ("organization owner", self.acme.owner, self.hidden, 200),
                *(("admin", admin, self.nginx, 200) for admin in self.admins),
                *(("admin", admin, self.secret, 404) for admin in self.admins),
            ),
        )

    def test_page_is_inside_the_shell(self):
        for repo in (self.web, self.nginx):
            with self.subTest(repo=str(repo)):
                response = self.client.get(f"{repo.get_absolute_url()}tags/")
                self.assertContains(response, f">{repo}</h1>")
                self.assertEqual([tab["label"] for tab in response.context["tabs"] if tab["active"]], ["Tags"])
                self.assertNotContains(response, "docker login")

    def test_sort_and_filter(self):
        self.add_three()
        TagFactory(repository=self.secret, name="other")
        cases = (
            ("", ["latest", "v1", "v2"]),
            ("?sort=newest", ["latest", "v1", "v2"]),
            ("?sort=oldest", ["v2", "v1", "latest"]),
            ("?sort=name", ["latest", "v1", "v2"]),
            ("?sort=size", ["v2", "v1", "latest"]),
            ("?sort=unknown", ["latest", "v1", "v2"]),
            ("?q=V", ["v1", "v2"]),
            ("?q=v&sort=oldest", ["v2", "v1"]),
        )
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(self.listed(query), expected)

    def test_unknown_sort_shows_no_error(self):
        self.assertNotContains(self.client.get("/r/alice/web/tags/?sort=abc"), "Select a valid choice")

    def test_twenty_five_per_page_and_links_keep_the_query(self):
        for number in range(26):
            TagFactory(repository=self.web, name=f"v{number:02}")
        self.assertEqual(self.listed("?q=v&sort=name"), [f"v{number:02}" for number in range(25)])
        self.assertEqual(self.listed("?q=v&sort=name&page=2"), ["v25"])
        response = self.client.get("/r/alice/web/tags/?q=v&sort=name")
        self.assertContains(response, 'href="?q=v&amp;sort=name&amp;page=2"')
        self.assertEqual(self.client.get("/r/alice/web/tags/?page=3").status_code, 404)

    def test_row_and_shell(self):
        TagFactory(repository=self.web, name="v1", digest=DIGEST, size_bytes=5 * 1024 * 1024, pushed_at=NOW)
        response = self.client.get("/r/alice/web/tags/")
        name = '<span class="tag-name">v1</span>'
        for text in (">alice/web</h1>", name, f'title="{DIGEST}"', "5.0\xa0MB", "2026-12-27 10:30 UTC"):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertEqual([tab["label"] for tab in response.context["tabs"] if tab["active"]], ["Tags"])

    def test_delete_link_needs_write_access(self):
        for repo in (self.hidden, self.nginx):
            TagFactory(repository=repo, name="v1")
        cases = (
            (self.reader, self.hidden, False),
            (self.writer, self.hidden, True),
            (None, self.nginx, False),
            (self.admins[0], self.nginx, True),
        )
        for user, repo, linked in cases:
            with self.subTest(user=str(user), repo=str(repo)):
                self.sign_in(user)
                path = f"{repo.get_absolute_url()}tags/"
                html = self.client.get(path).content.decode()
                self.assertEqual(f'href="{path}v1/delete/"' in html, linked)

    def test_delete_link_keeps_the_filter_sort_and_page(self):
        for number in range(26):
            TagFactory(repository=self.web, name=f"v{number:02}")
        self.sign_in(self.alice)
        response = self.client.get("/r/alice/web/tags/?q=v&sort=name&page=2")
        self.assertContains(response, 'href="/r/alice/web/tags/v25/delete/?q=v&amp;sort=name&amp;page=2"')

    def test_empty_states(self):
        self.assertContains(self.client.get("/r/alice/web/tags/"), "No tags yet, push an image")
        self.assertContains(self.client.get("/r/alice/web/tags/?q=v"), "No tags match the filter.")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        # Session, user, repository, count and the page itself.
        for count in (2, 20):
            for _ in range(count):
                TagFactory(repository=self.web)
            with self.subTest(count=count), self.assertNumQueries(5):
                self.client.get("/r/alice/web/tags/")

    def test_detail_page_shows_the_five_newest(self):
        for number in range(6):
            TagFactory(repository=self.web, name=f"v{number}", pushed_at=NOW + timedelta(days=number))
        TagFactory(repository=self.nginx, name="v1")
        response = self.client.get("/r/alice/web/")
        self.assertEqual([tag.name for tag in response.context["latest_tags"]], ["v5", "v4", "v3", "v2", "v1"])
        self.assertContains(response, '<a href="/r/alice/web/tags/">See all tags (6)</a>')
        self.assertNotContains(response, "No tags yet")
        self.assertContains(self.client.get("/_/nginx/"), '<a href="/_/nginx/tags/">See all tags (1)</a>')

    def test_pull_command_uses_latest_or_the_newest_tag(self):
        def assert_pulls(tag):
            commands = dict(self.client.get("/r/alice/web/").context["commands"])
            self.assertTrue(commands["Pull"].endswith(f"/alice/web:{tag}"), commands["Pull"])
            self.assertTrue(commands["Push"].endswith("/alice/web:latest"), commands["Push"])

        assert_pulls("latest")
        for number in range(6):
            TagFactory(repository=self.web, name=f"v{number}", pushed_at=NOW + timedelta(days=number))
        assert_pulls("v5")
        # Older than the five tags on the page.
        TagFactory(repository=self.web, name="latest", pushed_at=NOW - timedelta(days=1))
        assert_pulls("latest")


class RepositoryPageMixinTests(RepositoryPageTestCase):
    def test_other_url_arguments_are_not_used_for_the_repository_and_the_tabs(self):
        class TagPageView(RepositoryPageMixin, TemplateView):
            template_name = "repositories/detail/tags/tags.html"

        for repo, kwargs in ((self.web, {"owner": "alice", "name": "web"}), (self.nginx, {"name": "nginx"})):
            with self.subTest(repo=str(repo)):
                request = RequestFactory().get("/")
                request.user = AnonymousUser()
                context = TagPageView.as_view()(request, **kwargs, tag="latest").context_data
                self.assertEqual(context["repo"], repo)
                path = repo.get_absolute_url()
                self.assertEqual([tab["url"] for tab in context["tabs"]], [path, f"{path}tags/"])


class TagDeleteTests(RepositoryPageTestCase):
    def setUp(self):
        super().setUp()
        reset_registry_client()
        self.addCleanup(reset_registry_client)
        self.registry = get_registry_client()
        self.path = "/r/alice/web/tags/latest/delete/"
        for name in ("latest", "v1"):
            self.registry.push("alice/web", name, digest=DIGEST)
            TagFactory(repository=self.web, name=name, digest=DIGEST)
        self.registry.push("alice/web", "v2")
        TagFactory(repository=self.web, name="v2")

    def names(self):
        return sorted(self.web.tags.values_list("name", flat=True))

    def test_access_matrix(self):
        for repo in (self.secret, self.hidden, self.api, self.nginx):
            TagFactory(repository=repo, name="latest")
        self.assert_statuses(
            "tags/latest/delete/",
            (
                ("owner", self.alice, self.web, 200),
                ("other user", self.bobby, self.web, 403),
                ("other user", self.bobby, self.secret, 404),
                ("member without a grant", self.alice, self.api, 403),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 403),
                ("team WRITE", self.writer, self.hidden, 200),
                ("team ADMIN", self.manager, self.hidden, 200),
                ("organization owner", self.acme.owner, self.hidden, 200),
                ("regular user", self.alice, self.nginx, 403),
                *(("admin", admin, self.nginx, 200) for admin in self.admins),
                *(("admin", admin, self.web, 403) for admin in self.admins),
            ),
        )

    def test_anonymous_is_sent_to_login_whether_or_not_the_tag_exists(self):
        self.client.logout()
        for path in (self.path, "/r/alice/secret/tags/v1/delete/", "/r/alice/web/tags/nothing/delete/"):
            for method in (self.client.get, self.client.post):
                with self.subTest(path=path, method=method.__name__):
                    self.assertRedirects(method(path), f"{LOGIN}?next={path}", fetch_redirect_response=False)
        self.assertEqual(self.names(), ["latest", "v1", "v2"])

    def test_forbidden_post_changes_nothing(self):
        self.sign_in(self.bobby)
        self.assertEqual(self.client.post(self.path).status_code, 403)
        self.assertEqual(self.names(), ["latest", "v1", "v2"])
        self.assertEqual(self.registry.calls, [])

    def test_unknown_tag(self):
        TagFactory(repository=self.secret, name="other")
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                self.assertEqual(method("/r/alice/web/tags/other/delete/").status_code, 404)

    def test_confirmation_deletes_nothing(self):
        self.assertContains(self.client.get(self.path), "Delete the tag latest of alice/web? This cannot be undone.")
        self.assertEqual(self.names(), ["latest", "v1", "v2"])
        self.assertEqual(self.registry.calls, [])

    def test_opens_as_a_page_and_as_a_dialog(self):
        self.assertContains(self.client.get("/r/alice/web/tags/"), "data-dialog", count=3)
        page = self.client.get(self.path)
        self.assertTemplateUsed(page, "common/layout/dialog_page.html")
        dialog = self.client.get(self.path, headers={"X-Requested-With": "XMLHttpRequest"})
        self.assertTemplateUsed(dialog, "common/layout/dialog_fragment.html")
        self.assertNotContains(dialog, "<html")
        self.assertContains(dialog, "Delete the tag latest of alice/web?")

    def test_post_deletes_only_the_chosen_tag(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.client.post(self.path)
        self.assertRedirects(response, "/r/alice/web/tags/", fetch_redirect_response=False)
        self.assertEqual(self.names(), ["v1", "v2"])
        self.assertEqual(self.registry.list_tags("alice/web"), ["v1", "v2"])
        self.assertEqual((logs.records[0].getMessage(), logs.records[0].tag), ("Tag deleted", "latest"))
        self.assertContains(self.client.get(response.url), "Tag latest has been deleted.")

    def test_returns_to_the_same_place_in_the_list(self):
        for number in range(26):
            TagFactory(repository=self.web, name=f"x{number:02}")
        page = "/r/alice/web/tags/?q=x&sort=name"
        query = "?q=x&sort=name&page=2"
        cancel = self.client.get(f"/r/alice/web/tags/x25/delete/{query}")
        self.assertContains(cancel, 'href="/r/alice/web/tags/?q=x&amp;sort=name&amp;page=2"')
        # x00 leaves 25 tags, so the second page no longer exists.
        response = self.client.post(f"/r/alice/web/tags/x00/delete/{query}")
        self.assertRedirects(response, page)
        response = self.client.post("/r/alice/web/tags/x01/delete/?q=x&sort=name")
        self.assertRedirects(response, page)

    def test_official_tag_returns_to_the_official_page(self):
        TagFactory(repository=self.nginx, name="v1")
        self.sign_in(self.admins[0])
        response = self.client.post("/_/nginx/tags/v1/delete/")
        self.assertRedirects(response, "/_/nginx/tags/", fetch_redirect_response=False)
        self.assertFalse(Tag.objects.filter(repository=self.nginx).exists())

    def test_registry_down_shows_the_error_and_keeps_the_rows(self):
        self.registry.simulate_down()
        with self.assertLogs(services.logger, "ERROR"):
            response = self.client.post(self.path)
        self.assertContains(response, "The registry is not available right now", status_code=503)
        self.assertEqual(self.names(), ["latest", "v1", "v2"])
