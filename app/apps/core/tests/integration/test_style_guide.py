from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

PAGE = reverse("core:style_guide")
DIALOG = reverse("core:style_guide_dialog")
COMPONENTS = Path(settings.BASE_DIR) / "frontend" / "common" / "components"


@override_settings(DEBUG=True)
class StyleGuideTests(SimpleTestCase):
    """SimpleTestCase forbids database queries, so the page works with plain objects only."""

    def test_shows_every_component(self):
        response = self.client.get(PAGE)
        self.assertEqual(response.status_code, 200)
        shown = {component["name"] for component in response.context["components"]}
        self.assertEqual(shown, {path.name for path in COMPONENTS.iterdir()} - {"sidebar"})

    def test_every_finished_component_lists_its_parameters(self):
        for component in self.client.get(PAGE).context["components"]:
            if "Hello world" not in component["examples"][0]["html"]:
                with self.subTest(component=component["name"]):
                    self.assertTrue(component["documentation"])

    def test_sample_form_shows_its_errors(self):
        response = self.client.post(PAGE, {"name": ""})
        self.assertContains(response, "This field is required.")
        self.assertContains(response, "autofocus", count=1)

    def test_dialog_with_a_wrong_name_shows_the_error(self):
        self.assertContains(self.client.post(DIALOG, {"confirm_name": "wrong"}), "The name does not match.")

    def test_dialog_with_the_right_name_returns_to_the_page(self):
        response = self.client.post(DIALOG, {"confirm_name": "alice/web"})
        self.assertRedirects(response, PAGE, fetch_redirect_response=False)


@override_settings(DEBUG=False)
class StyleGuideInProductionTests(SimpleTestCase):
    def test_pages_do_not_exist(self):
        for url in (PAGE, DIALOG):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
