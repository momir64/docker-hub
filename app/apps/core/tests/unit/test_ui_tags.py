from django.template import Context, Template
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse


def render(source, **context):
    return Template("{% load ui %}" + source).render(Context(context))


class IconTests(SimpleTestCase):
    def test_icon_is_hidden_from_screen_readers(self):
        html = render('{% icon "search" %}')
        self.assertInHTML(
            '<span class="material-symbols-outlined icon icon-md" aria-hidden="true" translate="no">search</span>', html
        )

    def test_size_and_filled(self):
        self.assertIn("icon-lg icon-filled", render('{% icon "search" size="lg" filled=True %}'))

    def test_name_is_escaped(self):
        self.assertNotIn("<script>", render("{% icon name %}", name="<script>"))


class NavLinkTests(SimpleTestCase):
    def link(self, path, **context):
        request = RequestFactory().get(path)
        return render('{% nav_link "organizations:list" "apartment" label %}', request=request, label="Orgs", **context)

    def test_own_page_is_the_current_page(self):
        html = self.link(reverse("organizations:list"))
        self.assertIn('aria-current="page"', html)
        self.assertIn("icon-filled", html)

    def test_page_below_it_keeps_the_link_active(self):
        self.assertIn('aria-current="true"', self.link(reverse("organizations:create")))

    def test_other_page_is_not_active(self):
        self.assertNotIn("aria-current", self.link(reverse("explore:search")))

    def test_works_without_a_request(self):
        self.assertIn("Orgs", render('{% nav_link "organizations:list" "apartment" "Orgs" %}'))

    def test_label_and_note_are_escaped(self):
        html = render('{% nav_link "accounts:profile" "key" text note=text %}', text="<b>x</b>")
        self.assertNotIn("<b>", html)
