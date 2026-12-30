from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.core.fields import MultilineField


class MultilineFieldTests(SimpleTestCase):
    def test_line_break_counts_as_one_character(self):
        field = MultilineField(max_length=5)
        self.assertEqual(field.clean("ab\r\ncd"), "ab\ncd")
        with self.assertRaises(ValidationError):
            field.clean("ab\r\ncde")

    def test_empty_value_stays_empty(self):
        self.assertEqual(MultilineField(required=False).clean(None), "")
