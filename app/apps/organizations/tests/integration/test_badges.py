from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts import badges
from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.repositories.tests.factories import RepositoryFactory

LOGIN = reverse("accounts:login")
ORGANIZATIONS = reverse("organizations:admin_list")
BADGES = reverse("organizations:badges", kwargs={"namespace": "acme"})


class OrganizationAdminListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = UserFactory(admin=True)
        cls.owner = UserFactory(username="alice")

    def setUp(self):
        self.client.force_login(self.admin)

    def namespaces(self, **query):
        response = self.client.get(ORGANIZATIONS, query)
        return [organization.namespace for organization in response.context["organizations"]]

    def test_only_admins_open_the_list(self):
        membership = MembershipFactory(organization__owner=self.owner)
        cases = (
            ("admin", self.admin, 200),
            ("super admin", UserFactory(super_admin=True), 200),
            ("regular user", UserFactory(), 403),
            ("owner", self.owner, 403),
            ("member", membership.user, 403),
        )
        for name, user, status in cases:
            with self.subTest(actor=name):
                self.client.force_login(user)
                self.assertEqual(self.client.get(ORGANIZATIONS).status_code, status)
        self.client.logout()
        self.assertRedirects(
            self.client.get(ORGANIZATIONS), f"{LOGIN}?next={ORGANIZATIONS}", fetch_redirect_response=False
        )

    def test_row_shows_the_organization_and_its_owner(self):
        OrganizationFactory(namespace="acme", name="Acme <b>", owner=self.owner, sponsored_oss=True)
        response = self.client.get(ORGANIZATIONS)
        address = reverse("organizations:detail", kwargs={"namespace": "acme"})
        self.assertContains(response, f'<a href="{address}">Acme &lt;b&gt;</a>')
        self.assertContains(response, "<td>acme</td>", html=True)
        self.assertContains(response, "<td>alice</td>", html=True)
        self.assertContains(response, f'action="{BADGES}"', count=2)
        self.assertContains(response, 'aria-checked="true"', count=1)

    def test_search_matches_a_part_of_the_name_or_the_namespace(self):
        for namespace, name in (("acme", "Rockets"), ("globex", "acme fans"), ("initech", "Initech")):
            OrganizationFactory(namespace=namespace, name=name, owner=self.owner)
        cases = (
            ("", ["globex", "initech", "acme"]),
            ("ACME", ["globex", "acme"]),
            (" rock ", ["acme"]),
            ("alice", []),
        )
        for query, expected in cases:
            with self.subTest(query=query):
                self.assertEqual(self.namespaces(q=query), expected)

    def test_empty_lists_say_why_they_are_empty(self):
        self.assertContains(self.client.get(ORGANIZATIONS), "No organizations yet")
        self.assertContains(self.client.get(ORGANIZATIONS, {"q": "x"}), "No organizations match the search.")

    def test_list_is_paginated_and_keeps_the_search(self):
        names = [f"team{number:02}" for number in range(21)]
        for name in names:
            OrganizationFactory(namespace=name, name=name, owner=self.owner)
        OrganizationFactory(namespace="acme", name="Acme", owner=self.owner)
        self.assertEqual(self.namespaces(q="team"), names[:20])
        self.assertEqual(self.namespaces(q="team", page=2), names[20:])
        self.assertContains(self.client.get(ORGANIZATIONS, {"q": "team", "page": 2}), 'href="?q=team&amp;page=1"')

    def test_number_of_queries_does_not_grow_with_the_list(self):
        OrganizationFactory()
        with self.assertNumQueries(4):
            self.client.get(ORGANIZATIONS)
        OrganizationFactory.create_batch(5)
        with self.assertNumQueries(4):
            self.client.get(ORGANIZATIONS)


class OrganizationBadgesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = UserFactory(username="boss", admin=True)
        cls.organization = OrganizationFactory(namespace="acme", name="Acme Corporation")

    def setUp(self):
        self.client.force_login(self.admin)

    def switch(self, badge="VERIFIED_PUBLISHER", enabled="true", query="", **extra):
        return self.client.post(BADGES + query, {"badge": badge, "enabled": enabled}, **extra)

    def flags(self):
        self.organization.refresh_from_db()
        return self.organization.verified_publisher, self.organization.sponsored_oss

    def test_admins_switch_each_badge_on_and_off(self):
        steps = (
            ("VERIFIED_PUBLISHER", "true", (True, False), "Verified Publisher is now on for Acme Corporation."),
            ("SPONSORED_OSS", "true", (True, True), "Sponsored OSS is now on for Acme Corporation."),
            ("VERIFIED_PUBLISHER", "false", (False, True), "Verified Publisher is now off for Acme Corporation."),
            ("SPONSORED_OSS", "false", (False, False), "Sponsored OSS is now off for Acme Corporation."),
        )
        for actor in (self.admin, UserFactory(super_admin=True)):
            self.client.force_login(actor)
            for badge, enabled, expected, message in steps:
                with self.subTest(role=actor.role, badge=badge, enabled=enabled):
                    self.assertContains(self.switch(badge, enabled, follow=True), message)
                    self.assertEqual(self.flags(), expected)

    def test_admin_returns_to_the_same_page_and_search(self):
        query = "?q=acme&page=2"
        for response in (self.switch(query=query), self.client.get(BADGES + query)):
            self.assertRedirects(response, ORGANIZATIONS + query, fetch_redirect_response=False)

    def test_change_is_logged_and_clears_the_explore_cache(self):
        with patch("apps.accounts.badges.bump_version") as bump_version, self.assertLogs(badges.logger, "INFO") as logs:
            self.switch()
        bump_version.assert_called_once_with("explore")
        found = [(line.getMessage(), line.target, line.actor) for line in logs.records]
        self.assertEqual(found, [("Badge changed", "acme", "boss")])

    def test_unknown_organization_gives_404(self):
        address = reverse("organizations:badges", kwargs={"namespace": "nobody"})
        self.assertEqual(self.client.post(address, {"badge": "SPONSORED_OSS", "enabled": "true"}).status_code, 404)

    def test_others_cannot_switch_badges(self):
        member = MembershipFactory(organization=self.organization).user
        for name, user in (("owner", self.organization.owner), ("member", member), ("stranger", UserFactory())):
            with self.subTest(actor=name):
                self.client.force_login(user)
                self.assertEqual(self.switch().status_code, 403)
        self.client.logout()
        self.assertRedirects(self.switch(), f"{LOGIN}?next={BADGES}", fetch_redirect_response=False)
        self.assertEqual(self.flags(), (False, False))

    def test_post_without_a_csrf_token_fails(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.admin)
        self.assertEqual(self.switch().status_code, 403)
        self.assertEqual(self.flags(), (False, False))

    def test_badge_shows_on_the_organization_and_its_repositories(self):
        repository = RepositoryFactory(owner_user=None, owner_org=self.organization, created_by=self.organization.owner)
        pages = (reverse("organizations:detail", kwargs={"namespace": "acme"}), repository.get_absolute_url())
        for enabled in ("true", "false"):
            self.switch(enabled=enabled)
            for page in pages:
                with self.subTest(page=page, enabled=enabled):
                    html = self.client.get(page).content.decode()
                    self.assertEqual("badge-verified" in html, enabled == "true")
