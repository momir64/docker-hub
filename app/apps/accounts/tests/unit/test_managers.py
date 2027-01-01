from django.test import TestCase

from apps.accounts.models import Role, User


class UserManagerTests(TestCase):
    def test_create_user(self):
        user = User.objects.create_user("Alice", "Alice@Example.com", "secret-pass")
        self.assertEqual((user.username, user.email, user.role), ("alice", "alice@example.com", Role.USER))
        self.assertTrue(user.check_password("secret-pass"))
        self.assertFalse(user.must_change_password)

    def test_create_admin_and_super_admin_must_change_the_password(self):
        admin = User.objects.create_admin("demoadmin", "admin@example.com", "secret-pass")
        root = User.objects.create_super_admin("superadmin", "root@example.com", "secret-pass")
        self.assertEqual((admin.role, root.role), (Role.ADMIN, Role.SUPER_ADMIN))
        self.assertTrue(admin.must_change_password and root.must_change_password)

    def test_username_and_email_are_required(self):
        for username, email in (("", "a@example.com"), ("alice", "")):
            with self.subTest(username=username, email=email), self.assertRaises(ValueError):
                User.objects.create_user(username, email, "secret-pass")

    def test_natural_key_ignores_case(self):
        user = User.objects.create_user("alice", "alice@example.com", "secret-pass")
        self.assertEqual(User.objects.get_by_natural_key("ALICE"), user)
