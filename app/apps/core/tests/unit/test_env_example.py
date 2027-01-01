import re
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

READ = re.compile(r"""(?:os\.environ\.get\(|os\.environ\[|os\.getenv\(|env_bool\(|env_list\()\s*["']([A-Z0-9_]+)["']""")
LISTED = re.compile(r"^([A-Z0-9_]+)=", re.MULTILINE)
REPOSITORY = Path(settings.BASE_DIR).parent


@skipUnless((REPOSITORY / "docker-compose.yml").is_file(), "the image holds only app/")
class EnvExampleTests(SimpleTestCase):
    def test_lists_every_variable_the_code_reads(self):
        read = {
            name
            for path in Path(settings.BASE_DIR).rglob("*.py")
            if not {"tests", ".venv", "venv"} & set(path.parts)
            for name in READ.findall(path.read_text(encoding="utf-8"))
        }
        listed = set(LISTED.findall((REPOSITORY / ".env.example").read_text(encoding="utf-8")))
        self.assertIn("DJANGO_SECRET_KEY", read)
        self.assertEqual(sorted(read - listed), [])
