"""Tests that every website page renders and its assets exist."""

from django.contrib.staticfiles import finders
from django.test import TestCase

from .pages import PAGES


class PageTests(TestCase):

    def test_every_page_renders(self):
        for name, meta in PAGES.items():
            with self.subTest(page=name):
                url = "/" if name == "index" else f"/{name}.html"
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f"<title>{meta['title']} · Translated Tafsirs</title>")
                self.assertContains(response, '<main id="main">')

    def test_unknown_page_is_404(self):
        response = self.client.get("/nope.html")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "<main", status_code=404)

    def test_csrf_cookie_is_set_for_the_api(self):
        response = self.client.get("/surahs.html")
        self.assertIn("csrftoken", response.cookies)

    def test_language_menu_on_every_page(self):
        for name in PAGES:
            with self.subTest(page=name):
                url = "/" if name == "index" else f"/{name}.html"
                self.assertContains(self.client.get(url), "data-lang-pick")

    def test_active_nav_item(self):
        response = self.client.get("/surahs.html")
        self.assertContains(response, 'href="surahs.html" aria-current="page"')

    def test_post_is_not_allowed(self):
        self.assertEqual(self.client.post("/surahs.html").status_code, 405)

    def test_referenced_assets_exist(self):
        core_css = ["fonts", "base", "components", "motion", "account"]
        core_js = ["api", "site", "motion"]
        for meta in PAGES.values():
            for css in core_css + meta["css"]:
                self.assertTrue(finders.find(f"frontend/{css}.css"), css)
            for js in core_js + meta["js"]:
                self.assertTrue(finders.find(f"frontend/{js}.js"), js)
