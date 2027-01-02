from django.test import SimpleTestCase, TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.repositories.enums import Visibility
from apps.repositories.forms.repositories import (
    OfficialCreateForm,
    OfficialFilterForm,
    RepositoryCreateForm,
    RepositoryFilterForm,
    RepositorySettingsForm,
)


class RepositoryFormTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = UserFactory(username="alice")
        cls.zeta = OrganizationFactory(namespace="zeta", owner=cls.alice)
        cls.acme = MembershipFactory(user=cls.alice, organization__namespace="acme").organization
        OrganizationFactory(namespace="other")


class RepositoryCreateFormTests(RepositoryFormTestCase):
    def form(self, **overrides):
        data = {"owner": "me", "name": "web", "description": "", "visibility": "PUBLIC"}
        return RepositoryCreateForm(data | overrides, user=self.alice)

    def test_owner_choices_are_the_user_and_the_organizations_of_the_user(self):
        choices = [value for value, _ in RepositoryCreateForm(user=self.alice).fields["owner"].choices]
        self.assertEqual(choices, ["me", "acme", "zeta"])

    def test_owner_becomes_the_object(self):
        for value, owner in (("me", self.alice), ("acme", self.acme)):
            with self.subTest(owner=value):
                form = self.form(owner=value)
                self.assertTrue(form.is_valid())
                self.assertEqual(form.cleaned_data["owner"], owner)

    def test_visibility_is_public_by_default_and_description_is_optional(self):
        form = RepositoryCreateForm(user=self.alice)
        self.assertEqual(form["visibility"].value(), Visibility.PUBLIC)
        self.assertFalse(form.fields["description"].required)

    def test_invalid_values(self):
        cases = (
            {"owner": "other"},
            {"owner": "alice"},
            {"name": ""},
            {"description": "x" * 101},
            {"visibility": "SECRET"},
        )
        for overrides in cases:
            with self.subTest(**overrides):
                self.assertEqual(list(self.form(**overrides).errors), list(overrides))


class RepositoryFilterFormTests(RepositoryFormTestCase):
    def test_only_the_filters_that_are_set_and_known(self):
        cases = (
            ({}, {}),
            ({"q": " web ", "owner": "", "visibility": ""}, {"q": "web"}),
            ({"owner": "me"}, {"owner": "alice"}),
            ({"owner": "acme", "visibility": "PRIVATE"}, {"owner": "acme", "visibility": "PRIVATE"}),
            ({"q": "web", "owner": "other", "visibility": "SECRET"}, {"q": "web"}),
        )
        for data, expected in cases:
            with self.subTest(data=data):
                self.assertEqual(RepositoryFilterForm(data, user=self.alice).filters, expected)


class RepositorySettingsFormTests(SimpleTestCase):
    def test_only_description_and_visibility_can_be_sent(self):
        data = {"name": "other", "description": " My site ", "visibility": "PRIVATE"}
        form = RepositorySettingsForm(data, initial={"name": "web"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data, {"name": "web", "description": "My site", "visibility": "PRIVATE"})

    def test_invalid_values(self):
        for overrides in ({"description": "x" * 101}, {"visibility": "SECRET"}, {"visibility": ""}):
            with self.subTest(**overrides):
                form = RepositorySettingsForm({"description": "", "visibility": "PUBLIC"} | overrides)
                self.assertEqual(list(form.errors), list(overrides))


class OfficialFormsTests(SimpleTestCase):
    def test_create_form_has_no_owner(self):
        form = OfficialCreateForm({"owner": "alice", "name": " nginx ", "description": "", "visibility": "PRIVATE"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data, {"name": "nginx", "description": "", "visibility": "PRIVATE"})

    def test_filter_form_knows_only_the_name(self):
        for data, expected in (({}, {}), ({"q": " ngi ", "owner": "alice", "visibility": "PRIVATE"}, {"q": "ngi"})):
            with self.subTest(data=data):
                self.assertEqual(OfficialFilterForm(data).filters, expected)
