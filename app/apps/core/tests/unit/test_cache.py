import importlib
import os
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from apps.core.cache import bump_version, get_or_set_versioned


class VersionedCacheTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.calls = []

    def build(self):
        self.calls.append(True)
        return len(self.calls)

    def test_value_is_built_once(self):
        self.assertEqual(get_or_set_versioned("explore", "key", 60, self.build), 1)
        self.assertEqual(get_or_set_versioned("explore", "key", 60, self.build), 1)

    def test_bump_invalidates_only_its_namespace(self):
        get_or_set_versioned("explore", "key", 60, self.build)
        get_or_set_versioned("other", "key", 60, self.build)
        bump_version("explore")
        self.assertEqual(get_or_set_versioned("explore", "key", 60, self.build), 3)
        self.assertEqual(get_or_set_versioned("other", "key", 60, self.build), 2)

    def test_bump_before_first_read(self):
        bump_version("explore")
        self.assertEqual(get_or_set_versioned("explore", "key", 60, self.build), 1)


class CacheOutageTests(SimpleTestCase):
    def test_values_are_still_built_when_redis_is_unreachable(self):
        variables = {"DJANGO_SECRET_KEY": "test-secret", "REDIS_URL": "redis://cache.invalid:6379/0"}
        with mock.patch.dict(os.environ, variables):
            production = importlib.reload(importlib.import_module("config.settings.prod"))
        with override_settings(CACHES=production.CACHES, DJANGO_REDIS_LOG_IGNORED_EXCEPTIONS=True):
            with self.assertLogs("django_redis.cache", "ERROR"):
                self.assertEqual(get_or_set_versioned("explore", "key", 60, lambda: "built"), "built")
                bump_version("explore")
