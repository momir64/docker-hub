from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from apps.accounts.tests.factories import UserFactory
from apps.organizations.forms.organizations import OrganizationCreateForm, OrganizationSettingsForm
from apps.organizations.tests.factories import image_file


class OrganizationCreateFormTests(TestCase):
    def form(self, image=None, **overrides):
        data = {"namespace": "acme", "name": "Acme Corporation"} | overrides
        return OrganizationCreateForm(data, {"image": image} if image else {})

    def assert_refused(self, codes, **values):
        errors = self.form(**values).errors.as_data()
        found = {field: [error.code for error in field_errors] for field, field_errors in errors.items()}
        self.assertEqual(found, codes)

    def test_only_the_namespace_and_the_name_are_required(self):
        form = self.form()
        self.assertTrue(form.is_valid())
        self.assertEqual(
            form.cleaned_data,
            {"namespace": "acme", "name": "Acme Corporation", "description": "", "image": None},
        )
        self.assert_refused({"namespace": ["required"], "name": ["required"]}, namespace="", name="")

    def test_only_the_namespace_is_lowercased(self):
        form = self.form(namespace="ACME", name="ACME")
        self.assertTrue(form.is_valid())
        self.assertEqual((form.cleaned_data["namespace"], form.cleaned_data["name"]), ("acme", "ACME"))

    def test_all_errors_are_shown_at_once(self):
        UserFactory(username="bobby")
        self.assert_refused(
            {
                "namespace": ["name_taken"],
                "name": ["min_length"],
                "description": ["max_length"],
                "image": ["invalid_image"],
            },
            namespace="BOBBY",
            name="A",
            description="a" * 201,
            image=image_file("logo.png", "GIF"),
        )

    def test_empty_file_is_refused(self):
        self.assert_refused({"image": ["empty"]}, image=SimpleUploadedFile("logo.png", b""))

    def test_file_input_offers_only_the_allowed_types(self):
        self.assertIn('accept="image/png,image/jpeg,image/webp"', str(self.form()["image"]))


class OrganizationSettingsFormTests(SimpleTestCase):
    def test_the_checkbox_is_shown_only_with_an_image(self):
        fields = ["name", "description", "image"]
        self.assertEqual(list(OrganizationSettingsForm(has_image=False).fields), fields)
        self.assertEqual(list(OrganizationSettingsForm(has_image=True).fields), [*fields, "remove_image"])

    def test_new_image_and_removal_together_are_refused(self):
        form = OrganizationSettingsForm({"name": "Acme", "remove_image": "on"}, {"image": image_file()}, has_image=True)
        self.assertEqual([error.code for error in form.errors.as_data()["remove_image"]], ["both"])
        self.assertEqual(list(form.errors), ["remove_image"])
