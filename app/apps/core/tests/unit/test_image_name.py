import re
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

REPOSITORY = Path(settings.BASE_DIR).parent
PLACES = {
    ".env.example": r"^APP_NAME=(\S+)$",
    "docker-compose.yml": r"\$\{APP_NAME:-([^}]+)\}",
    ".github/workflows/cd.yml": r"^  APP_NAME: (\S+)$",
}


@skipUnless((REPOSITORY / "docker-compose.yml").is_file(), "the image holds only app/")
class ImageNameTests(SimpleTestCase):
    def test_compose_and_cd_use_the_name_of_the_env_example(self):
        names = {
            path: re.findall(pattern, (REPOSITORY / path).read_text(encoding="utf-8"), re.MULTILINE)
            for path, pattern in PLACES.items()
        }
        self.assertEqual(len(names[".env.example"]), 1)
        self.assertEqual(names, dict.fromkeys(PLACES, names[".env.example"]))
