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

    def test_language_menu_only_on_read_pages(self):
        # the header's language menu sits on the Read pages (Choose a surah, Surah, Read)
        for name, meta in PAGES.items():
            with self.subTest(page=name):
                url = "/" if name == "index" else f"/{name}.html"
                response = self.client.get(url, follow=True)
                if meta["nav"] == "read":
                    self.assertContains(response, "data-lang-pick")
                else:
                    self.assertNotContains(response, "data-lang-pick")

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

    def test_favicon_on_every_page(self):
        response = self.client.get("/")
        for path in ("icons/favicon.ico", "icons/favicon.svg", "icons/apple-touch-icon.png"):
            with self.subTest(icon=path):
                self.assertContains(response, f"/static/frontend/{path}")
                self.assertTrue(finders.find(f"frontend/{path}"), path)

    def test_favicon_ico_redirects_to_the_icon(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "/static/frontend/icons/favicon.ico")

    def test_sign_in_button_shows_the_quran_id_logo(self):
        response = self.client.get("/sign-in.html")
        self.assertContains(response, 'src="/static/frontend/icons/quran-id.svg" alt="Quran ID"')
        self.assertTrue(finders.find("frontend/icons/quran-id.svg"))

    def test_unknown_addresses_get_the_designed_404(self):
        for path in ("/nope", "/surahs", "/a/b/c/", "/nope.txt"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)
                self.assertContains(response, "<title>Page not found · Translated Tafsirs</title>", status_code=404)
                # nested addresses keep the site's relative links working
                self.assertContains(response, '<base href="/">', status_code=404)
                self.assertContains(response, 'href="surah.html?n=1"', status_code=404)

    def test_unknown_api_address_is_json_404(self):
        response = self.client.get("/api/v1/nope")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Not Found"})

    def test_pages_do_not_set_a_base(self):
        self.assertNotContains(self.client.get("/surahs.html"), "<base ")

    def test_footer_links_my_suggestions(self):
        for name in ("index", "surahs", "read"):
            with self.subTest(page=name):
                url = "/" if name == "index" else f"/{name}.html"
                footer = self.client.get(url).content.decode().split('<footer', 1)[1]
                # once, in Help, where "Suggest a fix" (a page that needs a passage) was
                self.assertEqual(footer.count('<a href="my-suggestions.html">My suggestions</a>'), 1)
                self.assertNotIn('href="suggest-a-fix.html"', footer)


class RecitationScriptTests(TestCase):
    """Runs the player's node tests (frontend/test_recitation.js) when node is installed."""

    def test_node_tests_pass(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        script = Path(__file__).parent / "test_recitation.js"
        result = subprocess.run([node, "--test", str(script)], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class AppIconTests(TestCase):
    """The square app icon given to Quran Foundation (Connected Apps listing) by URL: it must
    stay at /static/frontend/icons/app-icon-1024.png, square and at least 512 x 512."""

    def test_icons_are_square_and_large_enough(self):
        import struct

        for name, size in (("app-icon-1024.png", 1024), ("app-icon-512.png", 512)):
            with self.subTest(name=name):
                path = finders.find(f"frontend/icons/{name}")
                self.assertIsNotNone(path, f"{name} is missing")
                with open(path, "rb") as f:
                    head = f.read(24)
                self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", head[16:24]), (size, size))
        self.assertIsNotNone(finders.find("frontend/icons/app-icon.svg"))
