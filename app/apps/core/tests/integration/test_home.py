from django.test import TestCase
from django.urls import reverse


class HomeTests(TestCase):
    def setUp(self):
        self.response = self.client.get(reverse("core:home"))

    def test_visitor_sees_the_page(self):
        self.assertEqual(self.response.status_code, 200)
        self.assertTemplateUsed(self.response, "core/home/home.html")

    def test_search_box_submits_to_explore(self):
        self.assertContains(self.response, f'action="{reverse("explore:search")}" method="get"')
        self.assertContains(self.response, 'name="q"')

    def test_login_and_register_buttons(self):
        self.assertContains(self.response, f'<a class="btn btn-primary" href="{reverse("accounts:register")}">')
        self.assertContains(self.response, f'<a class="btn btn-outline-secondary" href="{reverse("accounts:login")}">')
