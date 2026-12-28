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
            ({"sort": "\x00"}, "", "newest"),
        )
        for data, query, sort in cases:
            with self.subTest(data=data):
                form = TagFilterForm(data)
                self.assertEqual((form.query, form.order), (query, sort))

    def test_unknown_sort_shows_no_error(self):
        form = TagFilterForm({"sort": "secret"})
        self.assertEqual(form.errors, {})
        self.assertNotIn("selected", str(form["sort"]))

    def test_query_string_has_only_changed_values(self):
        cases = (
            ({}, 1, ""),
            ({"sort": "newest"}, 1, ""),
            ({"sort": "secret", "other": "x"}, 1, ""),
            ({"q": "v&1", "sort": "size"}, 1, "?q=v%261&sort=size"),
            ({"q": "v"}, 2, "?q=v&page=2"),
        )
        for data, page, expected in cases:
            with self.subTest(data=data, page=page):
                self.assertEqual(TagFilterForm(data).query_string(page), expected)

    def test_every_choice_has_an_order(self):
        self.assertEqual([value for value, _ in SORT_CHOICES], list(TAG_ORDERS))
