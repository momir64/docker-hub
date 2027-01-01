from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory


class UserModelTests(TestCase):
    def test_username_and_email_are_stored_lowercase(self):
        user = UserFactory(username="Alice", email="Alice@Example.com")
        self.assertEqual((user.username, user.email), ("alice", "alice@example.com"))

    def test_username_and_email_are_unique(self):
        UserFactory(username="alice", email="alice@example.com")
        for fields in ({"username": "ALICE"}, {"email": "ALICE@example.com"}):
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), transaction.atomic():
                UserFactory(**fields)

    def test_only_one_super_admin(self):
        UserFactory(super_admin=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserFactory(super_admin=True)
        UserFactory(admin=True)
        UserFactory(admin=True)

    def test_is_admin(self):
        self.assertFalse(UserFactory().is_admin)
        self.assertTrue(UserFactory(admin=True).is_admin)
        self.assertTrue(UserFactory(super_admin=True).is_admin)

    def test_defaults(self):
        user = UserFactory()
        self.assertEqual(user.role, Role.USER)
        self.assertFalse(user.must_change_password or user.verified_publisher or user.sponsored_oss)

    def test_model_validation(self):
        user = User(username="ab", email="not-an-email", password="x")
        with self.assertRaises(ValidationError) as context:
            user.full_clean()
        self.assertEqual(set(context.exception.message_dict), {"username", "email"})
