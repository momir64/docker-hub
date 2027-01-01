from pathlib import Path

from django.conf import settings
from django.template.loader import get_template
from django.test import SimpleTestCase

from apps.core.placeholders import PlaceholderView

FRONTEND = Path(settings.BASE_DIR) / "frontend"
FEATURES = {"core", "accounts", "explore", "repositories", "organizations", "analytics"}
COMMON_FOLDERS = {"components", "layout", "errors", "assets"}
FLAT_COMMON_FOLDERS = {"layout", "errors", "assets"}
FILE_TYPES = {".html", ".css", ".js"}


def placeholder_views(cls=PlaceholderView):
    for sub in cls.__subclasses__():
        yield sub
        yield from placeholder_views(sub)


def unit_files():
    for top in sorted(FEATURES | {"common"}):
        for file in (FRONTEND / top).rglob("*.*"):
            relative = file.relative_to(FRONTEND)
            if file.name == ".gitkeep":
                continue
            if relative.parts[0] == "common" and relative.parts[1] in FLAT_COMMON_FOLDERS:
                continue
            yield relative, file


class FrontendStructureTests(SimpleTestCase):
    def test_top_level_folders_are_the_features_and_common(self):
        names = {path.name for path in FRONTEND.iterdir() if path.is_dir()}
        self.assertEqual(names, FEATURES | {"common"})

    def test_common_has_only_its_four_folders(self):
        names = {path.name for path in (FRONTEND / "common").iterdir()}
        self.assertEqual(names, COMMON_FOLDERS)

    def test_every_file_sits_in_a_folder_with_the_same_name(self):
        for relative, file in unit_files():
            with self.subTest(file=str(relative)):
                self.assertIn(file.suffix, FILE_TYPES)
                self.assertEqual(file.stem, file.parent.name)
                self.assertTrue((file.parent / f"{file.parent.name}.html").exists())

    def test_shared_components_are_one_folder_deep(self):
        for file in (FRONTEND / "common" / "components").rglob("*.*"):
            with self.subTest(file=file.name):
                self.assertEqual(len(file.relative_to(FRONTEND / "common" / "components").parts), 2)

    def test_every_placeholder_view_points_to_an_existing_template(self):
        for view in placeholder_views():
            if view.template_name:
                with self.subTest(view=view.__name__):
                    get_template(view.template_name)

    def test_layouts_and_error_pages_exist(self):
        names = ["common/layout/base.html", "common/layout/dialog_page.html", "common/layout/dialog_fragment.html"]
        names += [f"common/errors/{code}.html" for code in (403, 404, 500, 503)]
        for name in names:
            with self.subTest(template=name):
                get_template(name)
