"""Deployment settings: behind Railway's HTTPS proxy, POST requests from
the site must pass Django's CSRF origin check.
"""

import os
import runpy
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings


SETTINGS = Path(__file__).with_name("settings.py")

RAILWAY_HOST = "tafsir-test.up.railway.app"


def load_settings(**env):
    base = {
        "SECRET_KEY": "x", "DB_NAME": "x", "DB_USER": "x",
        "DB_PASSWORD": "x", "DB_HOST": "x", "DB_PORT": "5432",
    }
    keep = {
        k: v for k, v in os.environ.items()
        if k not in ("RAILWAY_PUBLIC_DOMAIN", "RAILWAY_ENVIRONMENT",
                     "BEHIND_PROXY", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS")
    }
    with mock.patch.dict(os.environ, {**keep, **base, **env}, clear=True):
        with mock.patch("dotenv.load_dotenv"):
            return runpy.run_path(str(SETTINGS))


class DeploySettingsTests(TestCase):

    def test_railway_domain_is_allowed_and_trusted(self):

        s = load_settings(
            RAILWAY_PUBLIC_DOMAIN=RAILWAY_HOST,
            RAILWAY_ENVIRONMENT="production",
        )

        self.assertIn(RAILWAY_HOST, s["ALLOWED_HOSTS"])
        self.assertIn(f"https://{RAILWAY_HOST}", s["CSRF_TRUSTED_ORIGINS"])
        self.assertEqual(
            s["SECURE_PROXY_SSL_HEADER"],
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )

    def test_extra_origins_from_environment(self):

        s = load_settings(
            ALLOWED_HOSTS="tafsir.example",
            CSRF_TRUSTED_ORIGINS="https://tafsir.example",
            BEHIND_PROXY="true",
        )

        self.assertIn("tafsir.example", s["ALLOWED_HOSTS"])
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], ["https://tafsir.example"])
        self.assertIn("SECURE_PROXY_SSL_HEADER", s)

    def test_local_development_does_not_trust_the_header(self):

        s = load_settings()

        self.assertNotIn("SECURE_PROXY_SSL_HEADER", s)
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], [])


@override_settings(
    DEBUG=False,
    ALLOWED_HOSTS=[RAILWAY_HOST],
    CSRF_TRUSTED_ORIGINS=[f"https://{RAILWAY_HOST}"],
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
)
class RailwayPostTests(TestCase):

    def setUp(self):

        self.user = get_user_model().objects.create_user(username="applicant")
        self.client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST=RAILWAY_HOST,
            HTTP_X_FORWARDED_PROTO="https",
        )
        self.client.force_login(self.user)
        self.client.get("/become-a-reviewer.html")
        self.token = self.client.cookies["csrftoken"].value

    def apply(self, origin=f"https://{RAILWAY_HOST}"):
        return self.client.post(
            "/api/v1/accounts/reviewer/apply",
            {"languages": ["en"]},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token,
            HTTP_ORIGIN=origin,
            HTTP_REFERER=f"https://{RAILWAY_HOST}/become-a-reviewer.html",
        )

    def test_reviewer_application_passes_csrf(self):

        response = self.apply()

        self.assertNotEqual(response.status_code, 403, response.content)
        self.assertTrue(
            get_user_model().objects.get(pk=self.user.pk)
            .reviewer_profile.languages.filter(language="en").exists()
        )

    def test_other_origins_are_still_refused(self):

        response = self.apply(origin="https://evil.example")

        self.assertEqual(response.status_code, 403)

    @override_settings(SECURE_PROXY_SSL_HEADER=None, CSRF_TRUSTED_ORIGINS=[])
    def test_without_these_settings_the_post_is_refused(self):

        # the original Railway bug: Django thinks the request was plain HTTP,
        # so the browser's https:// origin does not match, and the origin is
        # not listed as trusted either
        response = self.apply()

        self.assertEqual(response.status_code, 403)
