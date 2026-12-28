import re

from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

LEVELS = (
    (constants.DEBUG, "alert-info", "status"),
    (constants.INFO, "alert-info", "status"),
    (constants.SUCCESS, "alert-success", "status"),
    (constants.WARNING, "alert-warning", "alert"),
    (constants.ERROR, "alert-danger", "alert"),
)


class MessagesComponentTests(SimpleTestCase):
    def render(self, *messages):
        return render_to_string("common/components/messages/messages.html", {"messages": messages})

    def test_every_level_has_its_style_and_role(self):
        for level, style, role in LEVELS:
            with self.subTest(level=level):
                html = self.render(Message(level, "Saved"))
                self.assertIn(f'<div class="alert {style}" role="{role}">', html)
                self.assertIn("Saved", html)
                self.assertIn('data-bs-dismiss="alert"', html)

    def test_text_is_escaped(self):
        self.assertNotIn("<script>", self.render(Message(constants.INFO, "<script>")))

    def test_nothing_is_shown_without_messages(self):
        self.assertEqual(self.render().strip(), "")


class MessageCornerTests(TestCase):
    """Every page shows the result of an operation in the corner, see base.html."""

    def corner(self, response):
        return re.search(r'<div class="message-corner">(.*?)<section', response.content.decode(), re.DOTALL)[1]

    def test_page_that_was_only_opened_shows_nothing(self):
        self.assertNotIn("alert", self.corner(self.client.get(reverse("accounts:login"))))

    def test_refused_form_shows_its_errors_only_in_the_form(self):
        response = self.client.post(reverse("accounts:login"), {})
        self.assertContains(response, "This field is required.")
        self.assertNotIn("alert", self.corner(response))

    def test_success_is_shown_once(self):
        data = {"username": "alice", "email": "alice@example.com"}
        data |= {"password": "Str0ng-pass-word", "password_confirmation": "Str0ng-pass-word"}
        html = self.corner(self.client.post(reverse("accounts:register"), data, follow=True))
        self.assertIn('<div class="alert alert-success" role="status">', html)
        self.assertIn("Welcome, alice. Your account has been created.", html)
        self.assertIn("messages.js", html)
        self.assertNotIn("alert", self.corner(self.client.get(reverse("repositories:mine"))))
