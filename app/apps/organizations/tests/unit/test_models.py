from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Organization, Team, TeamMembership, organization_image_path
from apps.organizations.tests.factories import (
    MembershipFactory,
    OrganizationFactory,
    TeamFactory,
    TeamMembershipFactory,
)


class OrganizationModelTests(TestCase):
    def test_create_with_owner_makes_the_owner_a_member(self):
        owner = UserFactory()
        organization = Organization.objects.create_with_owner(owner=owner, namespace="Acme", name="Acme Corporation")
        self.assertEqual((organization.namespace, organization.name), ("acme", "Acme Corporation"))
        self.assertEqual(list(organization.memberships.values_list("user", flat=True)), [owner.pk])

    def test_namespaces_are_unique_and_names_are_not(self):
        OrganizationFactory(namespace="acme", name="Acme Corporation")
        OrganizationFactory(namespace="rockets", name="Acme Corporation")
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrganizationFactory(namespace="ACME")

    def test_reserved_namespace_fails_validation(self):
        organization = Organization(namespace="library", name="Library", owner=UserFactory())
        with self.assertRaises(ValidationError) as caught:
            organization.full_clean()
        self.assertEqual(list(caught.exception.error_dict), ["namespace"])

    def test_membership_is_unique(self):
        membership = MembershipFactory()
        with self.assertRaises(IntegrityError), transaction.atomic():
            MembershipFactory(user=membership.user, organization=membership.organization)

    def test_team_name_is_unique_per_organization(self):
        team = TeamFactory(name="devs")
        TeamFactory(name="devs")
        with self.assertRaises(IntegrityError), transaction.atomic():
            TeamFactory(name="devs", organization=team.organization)

    def test_team_membership_is_unique_and_implies_membership(self):
        team_membership = TeamMembershipFactory()
        organization = team_membership.team.organization
        self.assertTrue(organization.memberships.filter(user=team_membership.user).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            TeamMembership.objects.create(team=team_membership.team, user=team_membership.user)

    def test_deleting_an_organization_removes_its_teams(self):
        team_membership = TeamMembershipFactory()
        team_membership.team.organization.delete()
        self.assertFalse(Team.objects.exists() or TeamMembership.objects.exists())

    def test_image_gets_a_random_name_and_keeps_the_extension(self):
        first = organization_image_path(None, "My Logo.PNG")
        self.assertRegex(first, r"^orgs/[0-9a-f]{32}\.png$")
        self.assertNotEqual(first, organization_image_path(None, "My Logo.PNG"))
