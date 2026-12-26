import re

from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory

ADMINS = {"admin", "super_admin"}
SIGNED_IN = {"user", "admin", "super_admin"}

ACCESS = (
    ("repositories:official_list", {}, ADMINS),
    ("repositories:official_create", {}, ADMINS),
    ("repositories:official_settings", {"name": "app"}, ADMINS),
    ("repositories:official_delete", {"name": "app"}, ADMINS),
    ("repositories:official_tag_delete", {"name": "app", "tag": "v1"}, ADMINS),
    ("accounts:user_search", {}, ADMINS),
    ("accounts:user_badges", {"username": "alice"}, ADMINS),
    ("organizations:admin_list", {}, ADMINS),
    ("organizations:badges", {"name": "app"}, ADMINS),
    ("analytics:search", {}, ADMINS),
    ("accounts:admin_list", {}, {"super_admin"}),
    ("accounts:admin_create", {}, {"super_admin"}),
    ("repositories:create", {}, {"user"}),
    ("organizations:create", {}, {"user"}),
    ("accounts:profile", {}, SIGNED_IN),
    ("accounts:profile_edit", {}, SIGNED_IN),
)

ADMIN_LINKS = [
    "explore:search",
    "repositories:official_list",
    "accounts:user_search",
    "organizations:admin_list",
    "analytics:search",
]
SIDEBAR = {
    "anonymous": ["explore:search", "accounts:login", "accounts:register"],
    "user": ["explore:search", "repositories:mine", "organizations:list"],
    "admin": ADMIN_LINKS,
    "super_admin": ADMIN_LINKS + ["accounts:admin_list"],
}


class RoleAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actors = {
            "anonymous": None,
            "user": UserFactory(),
            "admin": UserFactory(admin=True),
            "super_admin": UserFactory(super_admin=True),
        }

    def sign_in(self, actor):
        self.client.logout()
        if self.actors[actor]:
            self.client.force_login(self.actors[actor])

    def test_every_protected_page_for_every_role(self):
        for actor in self.actors:
            self.sign_in(actor)
            for name, kwargs, allowed in ACCESS:
                path = reverse(name, kwargs=kwargs)
                for method in (self.client.get, self.client.post):
                    with self.subTest(actor=actor, page=name, method=method.__name__):
                        response = method(path)
                        if actor == "anonymous":
                            self.assertRedirects(
                                response, f"{reverse('accounts:login')}?next={path}", fetch_redirect_response=False
                            )
                        elif actor in allowed:
                            self.assertNotIn(response.status_code, (302, 403))
                        else:
                            self.assertEqual(response.status_code, 403)

    def test_sidebar_shows_only_the_links_of_the_role(self):
        for actor, names in SIDEBAR.items():
            with self.subTest(actor=actor):
                self.sign_in(actor)
                html = self.client.get(reverse("explore:search")).content.decode()
                nav = re.search(r'<nav class="c-sidebar-nav">(.*?)</nav>', html, re.DOTALL)[1]
                self.assertEqual(re.findall(r'href="([^"]+)"', nav), [reverse(name) for name in names])
                self.assertEqual("c-sidebar-account" in html, actor != "anonymous")
                self.assertEqual(f'action="{reverse("accounts:logout")}"' in html, actor != "anonymous")

    def test_home_leads_to_the_page_of_the_role(self):
        self.assertTemplateUsed(self.client.get(reverse("core:home")), "core/home/home.html")
        for actor in SIGNED_IN:
            with self.subTest(actor=actor):
                self.sign_in(actor)
                target = "repositories:official_list" if actor in ADMINS else "repositories:mine"
                self.assertRedirects(
                    self.client.get(reverse("core:home")), reverse(target), fetch_redirect_response=False
                )

    def test_admin_is_sent_from_user_lists_to_the_admin_lists(self):
        pages = (
            ("repositories:mine", "repositories:official_list"),
            ("organizations:list", "organizations:admin_list"),
        )
        for page, admin_page in pages:
            with self.subTest(page=page):
                self.sign_in("anonymous")
                self.assertIn(reverse("accounts:login"), self.client.get(reverse(page)).url)
                self.sign_in("user")
                self.assertNotIn(self.client.get(reverse(page)).status_code, (302, 403))
                self.sign_in("admin")
                self.assertRedirects(
                    self.client.get(reverse(page)), reverse(admin_page), fetch_redirect_response=False
                )

    def test_signed_in_user_cannot_open_register(self):
        self.sign_in("user")
        self.assertRedirects(
            self.client.get(reverse("accounts:register")), reverse("core:home"), fetch_redirect_response=False
        )

    def test_forbidden_page_is_styled_and_keeps_the_sidebar(self):
        self.sign_in("user")
        response = self.client.get(reverse("analytics:search"))
        self.assertContains(response, "403 Forbidden", status_code=403)
        self.assertContains(response, "c-sidebar-nav", status_code=403)
