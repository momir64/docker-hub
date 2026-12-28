from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase
from django.views.generic import TemplateView

from apps.core.dialogs import DialogMixin, confirm_name_error


class ThrowAwayDialogView(DialogMixin, TemplateView):
    template_name = "organizations/detail/settings/deactivate/deactivate.html"


class DialogMixinTests(SimpleTestCase):
    def get(self, **headers):
        request = RequestFactory().get("/dialog/", headers=headers)
        request.user = AnonymousUser()
        return ThrowAwayDialogView.as_view()(request).render()

    def test_normal_request_gets_the_whole_page(self):
        html = self.get().content.decode()
        self.assertIn("<!doctype html>", html)
        self.assertIn("dialog-page", html)
        self.assertNotIn("dialog-fragment", html)

    def test_request_of_the_script_gets_only_the_dialog(self):
        html = self.get(x_requested_with="XMLHttpRequest").content.decode()
        self.assertIn("dialog-fragment", html)
        self.assertIn("Deactivate organization", html)
        self.assertNotIn("<html", html)

    def test_both_answers_are_cached_separately(self):
        self.assertIn("X-Requested-With", self.get()["Vary"])


class ConfirmNameTests(SimpleTestCase):
    def error(self, data):
        return confirm_name_error(RequestFactory().post("/", data), "alice/web")

    def test_only_the_exact_name_is_accepted(self):
        self.assertEqual(self.error({"confirm_name": "alice/web"}), "")
        for data in ({}, {"confirm_name": ""}, {"confirm_name": "Alice/web"}, {"confirm_name": "alice/web2"}):
            with self.subTest(data=data):
                self.assertEqual(self.error(data), "The name does not match.")
