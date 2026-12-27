from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.views.generic import TemplateView

from apps.repositories.tests.integration.test_repositories import RepositoryPageTestCase
from apps.repositories.views.repositories import RepositoryPageMixin


class RepositoryTagsTests(RepositoryPageTestCase):
    def test_access(self):
        self.assert_statuses(
            "tags/",
            (
                ("anonymous", None, self.web, 200),
                ("anonymous", None, self.secret, 404),
                ("anonymous", None, self.nginx, 200),
                ("other user", self.bobby, self.secret, 404),
                ("owner", self.alice, self.secret, 200),
                ("member without a grant", self.alice, self.hidden, 404),
                ("team READ", self.reader, self.hidden, 200),
            ),
        )

    def test_page_is_inside_the_shell(self):
        for repo in (self.web, self.nginx):
            with self.subTest(repo=str(repo)):
                response = self.client.get(f"{repo.get_absolute_url()}tags/")
                self.assertContains(response, f"<h1>{repo}</h1>")
                self.assertEqual([tab["label"] for tab in response.context["tabs"] if tab["active"]], ["Tags"])
                self.assertNotContains(response, "docker login")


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
