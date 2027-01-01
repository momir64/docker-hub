from django.test import TestCase

from apps.accounts.forms.password import PasswordChangeForm
from apps.accounts.tests.factories import PASSWORD, UserFactory

NEW_PASSWORD = "An0ther-pass-word"


class PasswordChangeFormTests(TestCase):
    def setUp(self):
        self.user = UserFactory(must_change_password=True)

    def submit(self, new_password):
        data = {"old_password": PASSWORD, "new_password1": new_password, "new_password2": new_password}
        return PasswordChangeForm(self.user, data)

    def test_new_password_must_differ_from_the_old_one(self):
        form = self.submit(PASSWORD)
        self.assertFalse(form.is_valid())
        self.assertTrue(form.has_error("new_password1", "password_unchanged"))

    def test_weak_password_is_refused_by_the_validators(self):
        form = self.submit("12345")
        self.assertFalse(form.is_valid())
        self.assertTrue(form.has_error("new_password2", "password_too_short"))

    def test_save_stores_the_new_password_and_clears_the_flag(self):
        form = self.submit(NEW_PASSWORD)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertFalse(self.user.must_change_password)

    def test_refused_form_changes_nothing(self):
        self.assertFalse(self.submit(PASSWORD).is_valid())
        self.assertTrue(self.user.must_change_password)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))
        self.assertTrue(self.user.must_change_password)
