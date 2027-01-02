from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import OrganizationFactory, TeamMembershipFactory
from apps.organizations.urls import urlpatterns

PUBLIC_PAGES = {"detail"}
MEMBER_PAGES = {"members", "teams", "team_detail"}
OWNER_PAGES = {
    "settings",
    "deactivate",
    "member_add",
    "member_remove",
    "team_create",
    "team_edit",
    "team_delete",
    "team_member_add",
    "team_member_remove",
    "team_permission_set",
}
# Pages without an organization, and the pages of the admins (ACC-04).
OTHER_PAGES = {"list", "create", "admin_list", "badges"}
LOGGER = "apps.organizations.permissions"


class OrganizationAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme")
        membership = TeamMembershipFactory(team__organization=cls.organization)
        cls.values = {"namespace": "acme", "team_id": membership.team.pk, "username": membership.user.username}
        cls.actors = {
            "owner": cls.organization.owner,
            "member": membership.user,
            "stranger": OrganizationFactory().owner,
            "admin": UserFactory(admin=True),
            "super admin": UserFactory(super_admin=True),
        }

    def url(self, page):
        pattern = next(pattern for pattern in urlpatterns if pattern.name == page)
        return reverse(
            f"organizations:{page}", kwargs={name: self.values[name] for name in pattern.pattern.converters}
        )

    def test_every_route_is_in_this_matrix(self):
        known = PUBLIC_PAGES | MEMBER_PAGES | OWNER_PAGES | OTHER_PAGES
        self.assertEqual({pattern.name for pattern in urlpatterns}, known)

    def test_denied_users_get_403_and_a_log_line(self):
        for actor, user in self.actors.items():
            self.client.force_login(user)
            for page in sorted(MEMBER_PAGES | OWNER_PAGES):
                if actor == "owner" or (actor == "member" and page in MEMBER_PAGES):
                    continue
                for method in (self.client.get, self.client.post):
                    with self.subTest(actor=actor, page=page, method=method.__name__):
                        with self.assertLogs(LOGGER, "WARNING") as logs:
                            response = method(self.url(page))
                        self.assertEqual(response.status_code, 403)
                        found = [(line.getMessage(), line.user, line.org, line.action) for line in logs.records]
                        self.assertEqual(found, [("Denied action", user.username, "acme", page)])

    def test_owner_opens_every_page_and_a_member_the_pages_for_members(self):
        for actor, pages in (("owner", MEMBER_PAGES | OWNER_PAGES), ("member", MEMBER_PAGES)):
            self.client.force_login(self.actors[actor])
            for page in sorted(pages):
                with self.subTest(actor=actor, page=page), self.assertNoLogs(LOGGER, "WARNING"):
                    response = self.client.get(self.url(page))
                    if page == "member_add":
                        self.assertRedirects(response, self.url("members"))
                    else:
                        self.assertNotIn(response.status_code, (302, 403, 404))

    def test_anonymous_visitors_go_to_login(self):
        for page in sorted(MEMBER_PAGES | OWNER_PAGES):
            with self.subTest(page=page):
                url = self.url(page)
                self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_everyone_opens_the_organization_page(self):
        for actor, user in (self.actors | {"anonymous": None}).items():
            self.client.logout()
            if user:
                self.client.force_login(user)
            for page in PUBLIC_PAGES:
                with self.subTest(actor=actor, page=page), self.assertNoLogs(LOGGER, "WARNING"):
                    self.assertEqual(self.client.get(self.url(page)).status_code, 200)

    def test_unknown_organization_gives_404(self):
        address = reverse("organizations:detail", kwargs={"namespace": "nobody"})
        self.assertEqual(self.client.get(address).status_code, 404)
        self.client.force_login(self.actors["stranger"])
        for page in ("detail", "members", "settings"):
            with self.subTest(page=page):
                address = reverse(f"organizations:{page}", kwargs={"namespace": "nobody"})
                self.assertEqual(self.client.get(address).status_code, 404)
