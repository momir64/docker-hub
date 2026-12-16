from django.test import SimpleTestCase, override_settings

from apps.core.context_processors import registry_public_host


class RegistryPublicHostTests(SimpleTestCase):
    @override_settings(REGISTRY_PUBLIC_HOST="registry.test:8080")
    def test_exposes_the_setting(self):
        self.assertEqual(registry_public_host(None), {"REGISTRY_PUBLIC_HOST": "registry.test:8080"})
