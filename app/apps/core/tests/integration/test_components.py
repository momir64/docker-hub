import re
from datetime import UTC, datetime
from types import SimpleNamespace

from crispy_forms.helper import FormHelper
from django import forms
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
        for name in (
            "badge",
            "badge_switches",
            "card",
            "confirm_delete",
            "copy_command",
            "empty_state",
            "form",
            "page_title",
            "pagination",
            "repo_card",
            "table_toolbar",
        ):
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


class BadgeSwitchesTests(SimpleTestCase):
    def switches(self, path="/users/", **flags):
        """Badge, state of the switch and the value it sends, for every form of the component."""
        request = RequestFactory().get(path)
        request.user = AnonymousUser()
        html = component("badge_switches", request, target=publisher(**flags), action_url="/users/alice/badges/")
        pattern = r'name="badge" value="(\w+)".*?name="enabled" value="(\w+)".*?aria-checked="(\w+)"'
        found = {badge: (checked, enabled) for badge, enabled, checked in re.findall(pattern, html, re.DOTALL)}
        return html, found

    def test_switch_shows_the_state_and_sends_the_opposite_one(self):
        on, off = ("true", "false"), ("false", "true")
        for verified, sponsored in ((True, False), (False, True), (True, True), (False, False)):
            with self.subTest(verified=verified, sponsored=sponsored):
                _, found = self.switches(verified_publisher=verified, sponsored_oss=sponsored)
                expected = {"VERIFIED_PUBLISHER": on if verified else off, "SPONSORED_OSS": on if sponsored else off}
                self.assertEqual(found, expected)

    def test_each_switch_is_a_post_form_with_a_csrf_token(self):
        html, _ = self.switches()
        self.assertEqual(html.count('<form method="post" action="/users/alice/badges/">'), 2)
        self.assertEqual(html.count('name="csrfmiddlewaretoken"'), 2)

    def test_address_keeps_the_query_string(self):
        html, _ = self.switches("/users/?q=a%26b&page=2")
        self.assertEqual(html.count('action="/users/alice/badges/?q=a%26b&amp;page=2"'), 2)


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

    def test_card_keeps_its_title_from_the_template_inside(self):
        html = component("card", title="Tags", template="common/components/empty_state/empty_state.html", text="None")
        self.assertEqual(html.count("Tags"), 1)
        self.assertIn("None", html)

    def test_card_shows_a_table_toolbar(self):
        html = component("card", title="Tags", template="common/components/table_toolbar/table_toolbar.html")
        self.assertEqual(html.count("Tags"), 1)
        self.assertIn("list-content", html)


class OrgAvatarTests(SimpleTestCase):
    def avatar(self, **values):
        organization = SimpleNamespace(**({"namespace": "acme", "name": "acme <b>", "image": None} | values))
        return component("org_avatar", organization=organization)

    def test_first_letter_without_an_image(self):
        self.assertInHTML('<span class="c-org-avatar" aria-hidden="true">A</span>', self.avatar())
        self.assertIn("&lt;", self.avatar(name="<b>"))

    def test_image(self):
        html = self.avatar(image=SimpleNamespace(url="/media/orgs/a.png"))
        self.assertInHTML('<img class="c-org-avatar" src="/media/orgs/a.png" alt="">', html)

    def test_large_size(self):
        html = component("org_avatar", organization=SimpleNamespace(name="acme", image=None), size="lg")
        self.assertIn("c-org-avatar-lg", html)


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


class NameForm(forms.Form):
    name = forms.CharField()


class FilterForm(forms.Form):
    q = forms.CharField(label="Name", required=False)
    owner = forms.ChoiceField(choices=[("", "All"), ("me", "Me")], required=False)


class FormTests(SimpleTestCase):
    def test_fields_errors_and_default_button(self):
        html = component("form", form=NameForm({}))
        self.assertIn('method="post" novalidate', html)
        self.assertIn("This field is required.", html)
        self.assertIn(">Save</button>", html)
        self.assertNotIn("Cancel", html)

    def test_labels_and_cancel_link(self):
        html = component("form", form=NameForm(), submit_label="Create", cancel_url="/back/")
        self.assertIn(">Create</button>", html)
        self.assertIn('href="/back/">Cancel</a>', html)

    def test_form_with_its_own_helper(self):
        form = NameForm()
        form.helper = FormHelper()
        form.helper.form_tag = False
        form.helper.label_class = "from-helper"
        html = component("form", form=form, crispy=True)
        self.assertIn("from-helper", html)
        self.assertEqual(html.count("<form"), 1)


class RepoCardTests(SimpleTestCase):
    def repo(self, **values):
        defaults = {
            "registry_path": "alice/web",
            "get_absolute_url": "/r/alice/web/",
            "description": "<b>Web</b>",
            "visibility": "PRIVATE",
            "is_official": False,
            "owner_user": publisher(verified_publisher=True),
            "updated_at": datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
        }
        return SimpleNamespace(**defaults | values)

    def test_content(self):
        html = component("repo_card", repo=self.repo(star_count=1))
        for text in (
            '<a href="/r/alice/web/">alice/web</a>',
            "&lt;b&gt;Web&lt;/b&gt;",
            "badge-verified",
            "Private",
            " 1 star<",
            "2026-01-02 03:04 UTC",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_zero_stars_are_shown_and_a_missing_count_is_not(self):
        self.assertIn(" 0 stars<", component("repo_card", repo=self.repo(star_count=0)))
        self.assertNotIn("star", component("repo_card", repo=self.repo()))


class TableToolbarTests(SimpleTestCase):
    template = "common/components/badge/badge.html"

    def test_search_filters_and_list(self):
        form = FilterForm({"q": '"web"', "owner": "me"})
        html = component("table_toolbar", filter_form=form, template=self.template, kind="public")
        self.assertIn('name="q" value="&quot;web&quot;"', html)
        self.assertIn('<option value="me" selected>', html)
        self.assertEqual(html.count('name="q"'), 1)
        self.assertGreater(html.index("badge-visibility"), html.index("</form>"))

    def test_clear_link_only_when_filtered(self):
        for is_filtered in (True, False):
            with self.subTest(is_filtered=is_filtered):
                html = component("table_toolbar", filter_form=FilterForm(), is_filtered=is_filtered, clear_url="/all/")
                self.assertEqual('href="/all/"' in html, is_filtered)

    def test_form_with_only_a_search_has_no_filter_card(self):
        form = FilterForm()
        del form.fields["owner"]
        self.assertNotIn("card", component("table_toolbar", filter_form=form))


class CopyCommandTests(SimpleTestCase):
    def test_command_is_escaped_and_the_button_waits_for_the_script(self):
        html = component("copy_command", command='docker pull "x"')
        self.assertIn('value="docker pull &quot;x&quot;"', html)
        self.assertIn('aria-label="Copy" hidden', html)
        self.assertIn("copy_command.js", html)

    def test_button_is_the_last_in_the_group_so_its_corners_stay_round(self):
        html = component("copy_command", command="docker pull nginx")
        self.assertRegex(html, r'</button>\s*</div>\s*<span class="visually-hidden" role="status">')


class ConfirmDeleteTests(SimpleTestCase):
    def test_plain_confirmation(self):
        html = component("confirm_delete", text="Delete the tag?", cancel_url="/tags/", submit_label="Delete tag")
        for text in ("Delete the tag?", 'href="/tags/"', ">Delete tag</button>"):
            with self.subTest(text=text):
                self.assertIn(text, html)
        self.assertNotIn("confirm_name", html)

    def test_typed_name_with_an_error(self):
        html = component("confirm_delete", confirm_name="alice/web", error="The name does not match.")
        self.assertIn('data-confirm-name="alice/web"', html)
        self.assertIn('name="confirm_name"', html)
        self.assertIn("The name does not match.", html)
        self.assertNotIn("disabled", html)
