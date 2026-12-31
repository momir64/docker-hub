import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from config.settings.base import env_bool, env_list
from config.wiring import settings_module

SHOW_PRODUCTION_SETTINGS = (
    "import json, config.settings.prod as prod;"
    "print(json.dumps([prod.DEBUG, prod.DATABASES['default']['ENGINE'], prod.CACHES['default']['BACKEND'],"
    " prod.SESSION_ENGINE, prod.STORAGES['staticfiles']['BACKEND']]))"
)


def run_python(*arguments, **variables):
    inherited = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("DJANGO_", "UKS_", "POSTGRES_", "REDIS_"))
    }
    return subprocess.run(
        [sys.executable, *arguments], cwd=settings.BASE_DIR, env=inherited | variables, capture_output=True, text=True
    )


class WiringTests(SimpleTestCase):
    def test_only_off_selects_the_production_settings(self):
        for value, module in ((None, "test"), ("ON", "test"), ("OFF", "prod"), ("off", "prod")):
            variables = {} if value is None else {"UKS_TEST_DB": value}
            with self.subTest(value=value), mock.patch.dict(os.environ, variables, clear=True):
                self.assertEqual(settings_module(), f"config.settings.{module}")

    def test_a_web_server_without_the_variable_gets_the_production_settings(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertEqual(settings_module(default="OFF"), "config.settings.prod")
        with mock.patch.dict(os.environ, {"UKS_TEST_DB": "ON"}):
            self.assertEqual(settings_module(default="OFF"), "config.settings.test")


class EnvironmentHelperTests(SimpleTestCase):
    def test_env_bool(self):
        cases = {"1": True, "true": True, " On ": True, "yes": True, "off": False, "": False}
        for value, expected in cases.items():
            with self.subTest(value=value), mock.patch.dict(os.environ, {"FLAG": value}):
                self.assertIs(env_bool("FLAG", False), expected)
        with mock.patch.dict(os.environ, clear=True):
            self.assertIs(env_bool("FLAG", True), True)

    def test_env_list(self):
        with mock.patch.dict(os.environ, {"NAMES": " a, b ,,c "}):
            self.assertEqual(env_list("NAMES", ""), ["a", "b", "c"])
        with mock.patch.dict(os.environ, clear=True):
            self.assertEqual(env_list("NAMES", "x,y"), ["x", "y"])


class ProductionSettingsTests(SimpleTestCase):
    def production_settings(self, **variables):
        result = run_python("-c", SHOW_PRODUCTION_SETTINGS, **variables)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_log_file_is_in_the_directory_of_the_environment(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        show = "import config.settings.base as base; print(base.LOGGING['handlers']['file']['filename'])"
        result = run_python("-c", show, LOG_DIR=str(folder))
        self.assertEqual(Path(result.stdout.strip()), folder / "app.json.log")

    def test_secret_key_is_required_when_debug_is_off(self):
        result = run_python("-c", SHOW_PRODUCTION_SETTINGS)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY must be set", result.stderr)

    def test_the_real_services_are_wired(self):
        self.assertEqual(
            self.production_settings(DJANGO_SECRET_KEY="test-secret"),
            [
                False,
                "django.db.backends.postgresql",
                "django_redis.cache.RedisCache",
                "django.contrib.sessions.backends.cached_db",
                "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
            ],
        )

    def test_debug_needs_no_secret_key(self):
        self.assertIs(self.production_settings(DJANGO_DEBUG="on")[0], True)

    def test_system_check_passes_with_both_wirings(self):
        for wiring in ("ON", "OFF"):
            with self.subTest(UKS_TEST_DB=wiring):
                result = run_python("manage.py", "check", UKS_TEST_DB=wiring, DJANGO_SECRET_KEY="test-secret")
                self.assertEqual(result.returncode, 0, result.stderr)
