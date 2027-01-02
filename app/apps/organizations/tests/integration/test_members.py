from datetime import UTC, datetime

from django.test import TestCase
from django.urls import reverse

from apps.accounts.tests.factories import PASSWORD, UserFactory
from apps.organizations import permissions, services
from apps.organizations.models import Membership, TeamMembership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory, TeamMembershipFactory


def message_texts(response):
    return [(message.level_tag, message.message) for message in response.context["messages"]]


def log_lines(logs):
    return [(line.getMessage(), line.org, line.target_user, line.actor) for line in logs.records]


class MemberListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", owner__username="marko")
        cls.owner = cls.organization.owner
        cls.member = MembershipFactory(organization=cls.organization, user__username="bobby").user
        MembershipFactory(organization=cls.organization, user__username="zoran")
        MembershipFactory(user__username="stranger")
        cls.url = reverse("organizations:members", kwargs={"namespace": "acme"})

    def usernames(self, response):
        return [membership.user.username for membership in response.context["memberships"]]

    def test_owner_and_members_see_all_members_by_username(self):
        for user in (self.owner, self.member):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(self.url)
                self.assertEqual(self.usernames(response), ["bobby", "marko", "zoran"])
                self.assertNotContains(response, "stranger")

    def test_row_shows_the_joined_date_and_only_the_owner_is_marked(self):
        self.organization.memberships.filter(user=self.member).update(joined_at=datetime(2026, 5, 4, 13, 7, tzinfo=UTC))
        self.client.force_login(self.member)
        response = self.client.get(self.url)
        self.assertContains(response, "2026-05-04 13:07 UTC")
        self.assertContains(response, ">Owner</span>", count=1)
        rows = response.content.decode().split("<tr>")
        self.assertIn("marko", next(row for row in rows if ">Owner</span>" in row))

    def test_long_list_is_split_into_pages(self):
        MembershipFactory.create_batch(25, organization=self.organization)
        self.client.force_login(self.member)
        first, second = (self.client.get(self.url, {"page": page}) for page in (1, 2))
        self.assertEqual((len(self.usernames(first)), len(self.usernames(second))), (25, 3))
        self.assertContains(first, "1 of 2")

    def test_number_of_queries_does_not_grow_with_the_list(self):
        self.client.force_login(self.member)
        with self.assertNumQueries(7):
            self.client.get(self.url)
        MembershipFactory.create_batch(10, organization=self.organization)
        with self.assertNumQueries(7):
            self.client.get(self.url)

    def test_removed_member_loses_the_page(self):
        self.client.force_login(self.member)
        Membership.objects.filter(user=self.member).delete()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_only_the_owner_sees_the_controls(self):
        remove = reverse("organizations:member_remove", kwargs={"namespace": "acme", "username": "bobby"})
        remove_owner = reverse("organizations:member_remove", kwargs={"namespace": "acme", "username": "marko"})
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertContains(response, 'name="q"')
        self.assertContains(response, f'href="{remove}"')
        self.assertNotContains(response, remove_owner)
        self.client.force_login(self.member)
        response = self.client.get(self.url, {"q": "stranger"})
        for text in ('name="q"', remove, "stranger", reverse("organizations:member_add", args=["acme"])):
            self.assertNotContains(response, text)


class MemberSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", owner__username="annaowner")
        MembershipFactory(organization=cls.organization, user__username="annamember")
        MembershipFactory(user__username="joanna")
        UserFactory(username="annabel")
        UserFactory(username="peter")
        UserFactory(admin=True, username="annaadmin")
        UserFactory(super_admin=True, username="annasuper")
        cls.url = reverse("organizations:members", kwargs={"namespace": "acme"})

    def setUp(self):
        self.client.force_login(self.organization.owner)

    def search(self, query):
        response = self.client.get(self.url, {"q": query})
        return response, [user.username for user in response.context["found_users"]]

    def test_finds_regular_users_who_are_not_members(self):
        for query in ("anna", "ANNA", " anna "):
            with self.subTest(query=query):
                response, found = self.search(query)
                self.assertEqual(found, ["annabel", "joanna"])
                self.assertContains(response, 'aria-label="Add annabel"')
                self.assertContains(response, 'name="username" value="annabel"')

    def test_two_characters_are_needed(self):
        response, found = self.search("a")
        self.assertEqual(found, [])
        self.assertContains(response, "at least 2 characters")
        self.assertEqual(self.search("an")[1], ["annabel", "joanna"])

    def test_empty_search_lists_nobody_and_shows_no_error(self):
        for query in ("", "  "):
            with self.subTest(query=query):
                response, found = self.search(query)
                self.assertEqual(found, [])
                self.assertEqual(response.context["filter_form"].errors, {})
                self.assertNotContains(response, "No users match")

    def test_no_match_is_explained(self):
        response, found = self.search("annamember")
        self.assertEqual(found, [])
        self.assertContains(response, "No users match the search.")

    def test_at_most_ten_results(self):
        for number in range(12):
            UserFactory(username=f"many{number:02}")
        response, found = self.search("many")
        self.assertEqual(found, [f"many{number:02}" for number in range(10)])
        self.assertContains(response, "Only the first 10 users are shown.")

    def test_exactly_ten_results_are_not_called_incomplete(self):
        for number in range(10):
            UserFactory(username=f"many{number:02}")
        response, found = self.search("many")
        self.assertEqual(len(found), 10)
        self.assertNotContains(response, "Only the first")

    def test_exact_username_is_first_even_when_many_names_contain_it(self):
        UserFactory(username="mark")
        for number in range(10):
            UserFactory(username=f"amark{number}")
        for query in ("mark", "MARK"):
            with self.subTest(query=query):
                self.assertEqual(self.search(query)[1], ["mark", *(f"amark{number}" for number in range(9))])


class MemberAddTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", name="Acme Corporation", owner__username="alice")
        cls.user = UserFactory(username="bobby")
        cls.url = reverse("organizations:member_add", kwargs={"namespace": "acme"})
        cls.members_url = reverse("organizations:members", kwargs={"namespace": "acme"})

    def setUp(self):
        self.client.force_login(self.organization.owner)

    def add(self, username):
        return self.client.post(self.url, {"username": username}, follow=True)

    def test_owner_adds_a_user_who_then_sees_the_organization(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.add("bobby")
        self.assertRedirects(response, self.members_url)
        self.assertEqual(message_texts(response), [("success", "bobby has been added to Acme Corporation.")])
        self.assertEqual(log_lines(logs), [("Member added", "acme", "bobby", "alice")])
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("organizations:list")), "Acme Corporation")
        self.assertEqual(self.client.get(self.members_url).status_code, 200)

    def test_refused_users_are_explained_and_not_added(self):
        UserFactory(admin=True, username="boss")
        for username, text in (
            ("alice", "alice is already a member."),
            ("boss", "Only regular users can be members of an organization."),
        ):
            with self.subTest(username=username):
                response = self.add(username)
                self.assertRedirects(response, self.members_url)
                self.assertEqual([message for _, message in message_texts(response)], [text])
        self.assertEqual(self.organization.memberships.count(), 1)

    def test_unknown_user_gives_404(self):
        for data in ({"username": "nobody"}, {}):
            with self.subTest(data=data):
                self.assertEqual(self.client.post(self.url, data).status_code, 404)

    def test_get_changes_nothing_and_returns_to_the_members(self):
        self.assertRedirects(self.client.get(self.url, {"username": "bobby"}), self.members_url)
        self.assertEqual(self.organization.memberships.count(), 1)

    def test_login_after_an_expired_session_leads_to_the_members(self):
        self.client.logout()
        login_url = self.client.post(self.url, {"username": "bobby"}).headers["Location"]
        response = self.client.post(login_url, {"identifier": "alice", "password": PASSWORD}, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], self.members_url)
        self.assertEqual(response.status_code, 200)

    def test_only_the_owner_adds(self):
        member = MembershipFactory(organization=self.organization).user
        for user in (member, self.user, UserFactory(admin=True), UserFactory(super_admin=True)):
            with self.subTest(user=user.username), self.assertLogs(permissions.logger, "WARNING"):
                self.client.force_login(user)
                self.assertEqual(self.client.post(self.url, {"username": "bobby"}).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.post(self.url, {"username": "bobby"}).status_code, 302)
        self.assertFalse(self.organization.memberships.filter(user=self.user).exists())


class MemberRemoveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = OrganizationFactory(namespace="acme", name="Acme Corporation", owner__username="alice")
        cls.member = UserFactory(username="bobby")
        TeamMembershipFactory(team__organization=cls.organization, user=cls.member)
        cls.url = cls.remove_url("bobby")
        cls.members_url = reverse("organizations:members", kwargs={"namespace": "acme"})

    @staticmethod
    def remove_url(username):
        return reverse("organizations:member_remove", kwargs={"namespace": "acme", "username": username})

    def setUp(self):
        self.client.force_login(self.organization.owner)

    def assert_still_a_member(self):
        self.assertTrue(self.organization.memberships.filter(user=self.member).exists())
        self.assertTrue(TeamMembership.objects.filter(user=self.member).exists())

    def test_confirmation_opens_as_a_page_and_as_a_dialog_and_removes_nobody(self):
        for headers, is_page in (({}, True), ({"X-Requested-With": "XMLHttpRequest"}, False)):
            with self.subTest(is_page=is_page):
                response = self.client.get(self.url, headers=headers)
                self.assertContains(response, "Remove bobby from Acme Corporation?")
                self.assertContains(response, f'href="{self.members_url}"')
                self.assertEqual("<html" in response.content.decode(), is_page)
        self.assert_still_a_member()

    def test_owner_removes_a_member_who_then_loses_the_organization_and_the_teams(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, self.members_url)
        self.assertEqual(message_texts(response), [("success", "bobby has been removed from Acme Corporation.")])
        self.assertEqual(log_lines(logs), [("Member removed", "acme", "bobby", "alice")])
        self.assertFalse(TeamMembership.objects.filter(user=self.member).exists())
        self.client.force_login(self.member)
        self.assertNotContains(self.client.get(reverse("organizations:list")), "Acme Corporation")
        self.assertEqual(self.client.get(self.members_url).status_code, 403)

    def test_second_removal_is_explained(self):
        self.client.post(self.url)
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, self.members_url)
        self.assertEqual(message_texts(response)[-1][1], "bobby is not a member.")

    def test_owner_stays(self):
        url = self.remove_url("alice")
        self.assertEqual(self.client.get(url).status_code, 404)
        response = self.client.post(url, follow=True)
        self.assertEqual([message for _, message in message_texts(response)], ["The owner cannot be removed."])
        self.assertTrue(self.organization.memberships.filter(user=self.organization.owner).exists())

    def test_confirmation_for_somebody_else_gives_404(self):
        UserFactory(username="stranger")
        for username in ("stranger", "nobody"):
            with self.subTest(username=username):
                self.assertEqual(self.client.get(self.remove_url(username)).status_code, 404)
        self.assertEqual(self.client.post(self.remove_url("nobody")).status_code, 404)

    def test_only_the_owner_removes(self):
        other = MembershipFactory(organization=self.organization).user
        for user in (self.member, other, UserFactory(), UserFactory(admin=True), UserFactory(super_admin=True)):
            with self.subTest(user=user.username), self.assertLogs(permissions.logger, "WARNING"):
                self.client.force_login(user)
                self.assertEqual(self.client.post(self.url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.post(self.url).status_code, 302)
        self.assert_still_a_member()
