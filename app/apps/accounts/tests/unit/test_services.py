from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.accounts.tests.factories import PASSWORD, UserFactory


class RegisterUserTests(TestCase):
    def register(self, **overrides):
        values = {"username": "alice", "email": "alice@example.com", "password": PASSWORD}
        return services.register_user(**(values | overrides))

    def assert_refused(self, codes, **overrides):
        count = User.objects.count()
        with self.assertNoLogs(services.logger, "INFO"), self.assertRaises(ValidationError) as caught:
            self.register(**overrides)
        found = {field: [error.code for error in errors] for field, errors in caught.exception.error_dict.items()}
        self.assertEqual(found, codes)
        self.assertEqual(User.objects.count(), count)

    def test_creates_a_regular_user_and_logs_it_without_the_password(self):
        with self.assertLogs(services.logger, "INFO") as logs:
            self.register(username="ALICE", email="Alice@Example.COM", first_name="Alice", last_name="Smith")
        user = User.objects.get(username="alice")
        self.assertEqual((user.email, user.first_name, user.last_name), ("alice@example.com", "Alice", "Smith"))
        self.assertEqual((user.role, user.must_change_password), (Role.USER, False))
        self.assertTrue(user.check_password(PASSWORD))

        record = logs.records[0]
        self.assertEqual((record.levelname, record.getMessage(), record.user), ("INFO", "User registered", "alice"))
        self.assertNotIn(PASSWORD, str(vars(record)))

    def test_reserved_and_taken_values_are_refused(self):
        UserFactory(username="bobby", email="bobby@example.com")
        self.assert_refused({"username": ["reserved_name"]}, username="admin")
        self.assert_refused({"username": ["name_taken"]}, username="BOBBY")
        self.assert_refused({"email": ["email_taken"]}, email="BOBBY@example.com")
        self.assert_refused(
            {"username": ["name_taken"], "email": ["email_taken"]}, username="bobby", email="bobby@example.com"
        )

    def test_values_taken_after_the_check_are_refused(self):
        UserFactory(username="bobby", email="bobby@example.com")
        require_available = services._require_available
        for codes, overrides in (
            ({"username": ["name_taken"]}, {"username": "bobby"}),
            ({"email": ["email_taken"]}, {"email": "bobby@example.com"}),
        ):
            with self.subTest(**overrides), patch.object(services, "_require_available") as check:
                # The first check still sees free values, the unique constraint of the database then refuses them.
                check.side_effect = lambda *args: None if check.call_count == 1 else require_available(*args)
                self.assert_refused(codes, **overrides)
                self.assertEqual(check.call_count, 2)

    def test_other_database_errors_are_not_hidden(self):
        with patch.object(User.objects, "create_user", side_effect=IntegrityError), self.assertRaises(IntegrityError):
            self.register()
