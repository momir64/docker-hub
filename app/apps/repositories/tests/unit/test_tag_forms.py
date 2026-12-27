from django.test import SimpleTestCase

from apps.repositories.forms.tags import SORT_CHOICES, TagFilterForm
from apps.repositories.managers import TAG_ORDERS


class TagFilterFormTests(SimpleTestCase):
    def test_query_and_sort_with_unknown_values_ignored(self):
        cases = (
            ({}, "", "newest"),
            ({"q": " v1 ", "sort": "size"}, "v1", "size"),
            ({"q": "v1", "sort": "secret"}, "v1", "newest"),
            ({"q": "v\x001", "sort": "name"}, "", "name"),
        )
        for data, query, sort in cases:
            with self.subTest(data=data):
                form = TagFilterForm(data)
                self.assertEqual((form.query, form.order), (query, sort))

    def test_every_choice_has_an_order(self):
        self.assertEqual([value for value, _ in SORT_CHOICES], list(TAG_ORDERS))
