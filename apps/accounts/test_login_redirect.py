"""Tests that sign-in remembers a same-site page to return to."""

from unittest.mock import patch

from django.http import HttpResponse
from django.test import TestCase, override_settings


@override_settings(
    QURAN_ID_CLIENT_ID="id",
    QURAN_ID_CLIENT_SECRET="secret",
)
@patch(
    "apps.accounts.views.oauth.quran.authorize_redirect",
    return_value=HttpResponse("redirect"),
)
class LoginNextTests(TestCase):

    def test_same_site_next_is_stored(self, _redirect):
        self.client.get("/auth/quran/login/?next=/read.html?s=1%26a=2")
        self.assertEqual(
            self.client.session["quran_next"], "/read.html?s=1&a=2"
        )

    def test_external_next_is_ignored(self, _redirect):
        self.client.get("/auth/quran/login/?next=https://evil.example/")
        self.assertNotIn("quran_next", self.client.session)
