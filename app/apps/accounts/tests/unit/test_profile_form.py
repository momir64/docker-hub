from django.test import TestCase

from apps.accounts.forms.profile import ProfileForm
from apps.accounts.tests.factories import UserFactory


class ProfileFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory(username="alice", email="alice@example.com")
        UserFactory(username="bobby", email="bobby@example.com")

    def submit(self, **changes):
        data = {"first_name": "Alice", "last_name": "Smith", "email": "alice@example.com", "bio": "Hello"}
        return ProfileForm(data | changes, user=self.user)

    def assert_refused(self, form, field, code):
        self.assertFalse(form.is_valid())
        self.assertEqual(list(form.errors), [field])
        self.assertTrue(form.has_error(field, code))

    def test_user_may_keep_the_email_in_any_case(self):
        for email in ("alice@example.com", "Alice@Example.COM"):
            with self.subTest(email=email):
                form = self.submit(email=email)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["email"], "alice@example.com")

    def test_new_email_is_lowercased(self):
        form = self.submit(email="New@Example.com")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["email"], "new@example.com")

    def test_email_of_another_user_is_refused_in_any_case(self):
        for email in ("bobby@example.com", "BOBBY@example.com"):
            with self.subTest(email=email):
                self.assert_refused(self.submit(email=email), "email", "email_taken")

    def test_missing_or_malformed_email_is_refused(self):
        self.assert_refused(self.submit(email=""), "email", "required")
        self.assert_refused(self.submit(email="not-an-email"), "email", "invalid")

    def test_bio_has_at_most_200_characters(self):
        self.assertTrue(self.submit(bio="x" * 200).is_valid())
        self.assert_refused(self.submit(bio="x" * 201), "bio", "max_length")

    def test_line_break_in_the_bio_counts_as_one_character(self):
        form = self.submit(bio="a" * 100 + "\r\n" + "b" * 99)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["bio"], "a" * 100 + "\n" + "b" * 99)

    def test_names_have_at_most_150_characters(self):
        for field in ("first_name", "last_name"):
            with self.subTest(field=field):
                self.assertTrue(self.submit(**{field: "x" * 150}).is_valid())
                self.assert_refused(self.submit(**{field: "x" * 151}), field, "max_length")

    def test_names_and_bio_are_optional(self):
        form = self.submit(first_name="", last_name="", bio="")
        self.assertTrue(form.is_valid(), form.errors)

    def test_username_and_role_cannot_be_changed(self):
        form = self.submit(username="mallory", role="SUPER_ADMIN")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(set(form.cleaned_data), {"first_name", "last_name", "email", "bio"})
