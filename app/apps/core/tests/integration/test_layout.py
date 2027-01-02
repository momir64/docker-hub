import re

from django.test import TestCase
from django.urls import reverse

ASSET = re.compile(r"""<(?:link|script)[^>]+(?:href|src)="([^"]+)""")


class BaseLayoutTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse("core:home")).content.decode()
        self.assets = ASSET.findall(self.html)

    def test_dark_theme_is_on(self):
        self.assertIn('data-bs-theme="dark"', self.html)

    def test_page_is_inside_the_centred_column(self):
        self.assertRegex(self.html, r'<div class="app-column">\s*<section class="page page-core-home')

    def test_every_asset_is_served_by_the_application(self):
        self.assertTrue(self.assets)
        self.assertEqual([asset for asset in self.assets if not asset.startswith("/static/")], [])

    def test_tokens_come_after_bootstrap_so_they_override_it(self):
        bootstrap = self.assets.index("/static/common/assets/vendor/bootstrap/bootstrap.min.css")
        tokens = self.assets.index("/static/common/assets/css/tokens.css")
        self.assertLess(bootstrap, tokens)
