from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.core.paginator import Paginator
from django.template import Context, Template
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase


def component(name, request=None, **context):
    return render_to_string(f"common/components/{name}/{name}.html", context, request)


def publisher(**flags):
    return SimpleNamespace(**{"verified_publisher": False, "sponsored_oss": False} | flags)


class OptionalParameterTests(SimpleTestCase):
    def test_components_render_without_parameters(self):
        for name in ("badge", "card", "empty_state", "page_title", "pagination"):
            with self.subTest(component=name):
                component(name)


class BadgeTests(SimpleTestCase):
    def badges(self, obj):
        return Template("{% load ui %}{% badges obj %}").render(Context({"obj": obj}))

    def test_every_kind(self):
        kinds = {
            "official": "Docker Official Image",
            "verified": "Verified Publisher",
            "sponsored": "Sponsored OSS",
            "private": "Private",
            "public": "Public",
        }
        for kind, text in kinds.items():
            with self.subTest(kind=kind):
                self.assertIn(text, component("badge", kind=kind))

    def test_unknown_kind_shows_nothing(self):
        self.assertEqual(component("badge", kind="gold").strip(), "")

    def test_tag_shows_every_badge_of_a_publisher(self):
        html = self.badges(publisher(verified_publisher=True, sponsored_oss=True))
        self.assertIn("badge-verified", html)
        self.assertIn("badge-sponsored", html)

    def test_tag_shows_the_badge_of_an_official_repository(self):
        self.assertIn("badge-official", self.badges(SimpleNamespace(is_official=True)))

    def test_tag_shows_nothing_without_badges_or_object(self):
        for obj in (publisher(), None):
            with self.subTest(obj=obj):
                self.assertEqual(self.badges(obj), "")


class PageTitleAndCardTests(SimpleTestCase):
    def test_page_title(self):
        html = component("page_title", title="alice/<web>", subtitle="Web server", actions="common/errors/500.html")
        self.assertIn("alice/&lt;web&gt;</h1>", html)
        self.assertIn("Web server", html)
        self.assertIn("500 Server error", html)

    def test_card_shows_the_given_template(self):
        html = component("card", title="Tags", template="common/components/badge/badge.html", kind="private")
        self.assertIn("Tags</h2>", html)
        self.assertIn("badge-visibility", html)


class EmptyStateTests(SimpleTestCase):
    def test_all_parameters(self):
        html = component(
            "empty_state", icon="search", title="No tags", text="Push one.", action_url="/x/", action_label="Create"
        )
        for text in (">search</span>", "No tags", "Push one.", 'href="/x/">Create</a>'):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_action_needs_an_address_and_a_label(self):
        self.assertNotIn("<a", component("empty_state", title="No tags", action_label="Create"))


class PaginationTests(SimpleTestCase):
    def page(self, number, query="", items=50):
        request = RequestFactory().get(f"/{query}")
        request.user = AnonymousUser()
        return component("pagination", request, page_obj=Paginator(range(items), 25).page(number))

    def test_links_keep_the_query_string(self):
        self.assertIn('href="?q=web&amp;sort=name&amp;page=2"', self.page(1, "?q=web&sort=name&page=1"))

    def test_first_and_last_page_have_no_link_outside_the_range(self):
        first, last = self.page(1), self.page(2)
        self.assertNotIn('rel="prev"', first)
        self.assertIn('rel="next"', first)
        self.assertIn('rel="prev"', last)
        self.assertNotIn('rel="next"', last)
        self.assertIn("2 of 2", last)

    def test_single_page_shows_nothing(self):
        self.assertEqual(self.page(1, items=3).strip(), "")
