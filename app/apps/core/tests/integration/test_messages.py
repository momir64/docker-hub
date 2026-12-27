from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.template.loader import render_to_string
from django.test import SimpleTestCase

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

    def test_text_is_escaped(self):
        self.assertNotIn("<script>", self.render(Message(constants.INFO, "<script>")))

    def test_nothing_is_shown_without_messages(self):
        self.assertEqual(self.render().strip(), "")
