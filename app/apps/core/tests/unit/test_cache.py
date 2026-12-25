from django.core.cache import cache
from django.test import SimpleTestCase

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
