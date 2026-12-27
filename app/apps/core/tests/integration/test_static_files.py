import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

PRODUCTION_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"},
}
STATIC_TAG = re.compile(r"""\{%\s*static\s+["']([^"']+)["']""")


class StaticFileTests(SimpleTestCase):
    def test_collectstatic_resolves_every_reference_and_publishes_no_template(self):
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(STORAGES=PRODUCTION_STORAGES, STATIC_ROOT=directory):
                call_command("collectstatic", interactive=False, verbosity=0)
            published = [path.name for path in Path(directory).rglob("*") if path.is_file()]
        self.assertIn("staticfiles.json", published)
        self.assertEqual([name for name in published if name.endswith(".html")], [])

    def test_every_static_tag_names_an_existing_file(self):
        missing = [
            f"{template.name}: {name}"
            for template in Path(settings.BASE_DIR, "frontend").rglob("*.html")
            for name in STATIC_TAG.findall(template.read_text(encoding="utf-8"))
            if finders.find(name) is None
        ]
        self.assertEqual(missing, [])
