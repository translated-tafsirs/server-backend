"""Tests for Quran ID sign-in: return page, host, scope, names and failures.
Quran ID itself is mocked."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.test import TestCase, override_settings

from . import authentication

QURAN_ID = {
    "QURAN_ID_CLIENT_ID": "id",
    "QURAN_ID_CLIENT_SECRET": "secret",
    "QURAN_ID_ISSUER": "https://issuer.test",
    "QURAN_ID_REDIRECT_URI": "http://testserver/auth/quran/callback/",
    "QURAN_ID_SCOPE": "",
}


@override_settings(**QURAN_ID)
@patch("apps.accounts.views.sign_in_scope", return_value="openid")
@patch(
    "apps.accounts.views.oauth.quran.authorize_redirect",
    return_value=HttpResponse("redirect"),
)
class LoginTests(TestCase):

    def test_same_site_next_is_stored(self, _redirect, _scope):
        self.client.get("/auth/quran/login/?next=/read.html?s=1%26a=2")
        self.assertEqual(
            self.client.session["quran_next"], "/read.html?s=1&a=2"
        )

    def test_external_next_is_ignored(self, _redirect, _scope):
        self.client.get("/auth/quran/login/?next=https://evil.example/")
        self.assertNotIn("quran_next", self.client.session)

    def test_requests_the_chosen_scope(self, redirect, scope):
        scope.return_value = "openid profile"
        self.client.get("/auth/quran/login/")
        self.assertEqual(redirect.call_args.kwargs["scope"], "openid profile")

    @override_settings(
        QURAN_ID_REDIRECT_URI="http://localhost:8000/auth/quran/callback/",
        ALLOWED_HOSTS=["localhost", "127.0.0.1", "testserver"],
    )
    def test_other_host_is_sent_to_the_redirect_uri_host(self, redirect, _scope):
        response = self.client.get(
            "/auth/quran/login/?next=/surahs.html", HTTP_HOST="127.0.0.1:8000"
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            "http://localhost:8000/auth/quran/login/?next=/surahs.html",
        )
        redirect.assert_not_called()

    @override_settings(QURAN_ID_CLIENT_ID="", QURAN_ID_CLIENT_SECRET="")
    def test_not_configured_goes_back_to_sign_in(self, _redirect, _scope):
        response = self.client.get("/auth/quran/login/")
        self.assertRedirects(
            response, "/sign-in.html?error=unavailable",
            fetch_redirect_response=False,
        )


@override_settings(**QURAN_ID)
class ScopeTests(TestCase):

    @patch.object(authentication.oauth.quran, "load_server_metadata")
    def test_profile_when_supported(self, metadata):
        metadata.return_value = {"scopes_supported": ["openid", "profile"]}
        self.assertEqual(authentication.sign_in_scope(), "openid profile")

    @patch.object(authentication.oauth.quran, "load_server_metadata")
    def test_openid_only_when_profile_unsupported(self, metadata):
        metadata.return_value = {"scopes_supported": ["openid"]}
        self.assertEqual(authentication.sign_in_scope(), "openid")

    @patch.object(authentication.oauth.quran, "load_server_metadata")
    def test_openid_only_when_discovery_fails(self, metadata):
        metadata.side_effect = OSError("down")
        self.assertEqual(authentication.sign_in_scope(), "openid")

    @override_settings(QURAN_ID_SCOPE="openid email")
    def test_setting_overrides(self):
        self.assertEqual(authentication.sign_in_scope(), "openid email")

    def test_names_from_claims(self):
        names = authentication.names_from_claims
        self.assertEqual(names({"given_name": "Aisha", "family_name": "Khan"}), ("Aisha", "Khan"))
        self.assertEqual(names({"name": "Yusuf Ali Musa"}), ("Yusuf", "Ali Musa"))
        self.assertEqual(names({"name": "  "}), ("", ""))
        self.assertEqual(names({}), ("", ""))


def token(**claims):
    return {
        "id_token": "x",
        "scope": "openid profile",
        "userinfo": {
            "iss": "https://issuer.test", "sub": "subject-1", "nonce": "n",
            **claims,
        },
    }


@override_settings(**QURAN_ID)
@patch("apps.accounts.views.sign_in_scope", return_value="openid profile")
class CallbackTests(TestCase):

    def callback(self):
        return self.client.get("/auth/quran/callback/?code=c&state=s")

    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_name_from_id_token_is_saved_and_shown(self, authorize, _scope):
        authorize.return_value = token(given_name="Aisha", family_name="Khan")

        response = self.callback()

        self.assertEqual(response.status_code, 302)
        me = self.client.get("/api/v1/accounts/me").json()
        self.assertEqual(me["display_name"], "Aisha Khan")

    @patch("apps.accounts.views.oauth.quran.userinfo")
    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_name_from_userinfo_when_token_has_none(self, authorize, userinfo, _scope):
        authorize.return_value = token()
        userinfo.return_value = {"name": "Yusuf Musa"}

        self.callback()

        user = get_user_model().objects.get(quran_subject="subject-1")
        self.assertEqual((user.first_name, user.last_name), ("Yusuf", "Musa"))

    @patch("apps.accounts.views.oauth.quran.userinfo", side_effect=OSError("down"))
    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_no_name_keeps_sign_in_working(self, authorize, _userinfo, _scope):
        authorize.return_value = token()

        self.callback()

        me = self.client.get("/api/v1/accounts/me").json()
        self.assertIsNone(me["display_name"])

    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_returns_to_the_remembered_page(self, authorize, _scope):
        authorize.return_value = token(given_name="Aisha")
        session = self.client.session
        session["quran_next"] = "/read.html?s=1&a=2"
        session.save()

        response = self.callback()

        self.assertEqual(response["Location"], "/read.html?s=1&a=2")

    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_state_mismatch_goes_back_to_sign_in(self, authorize, _scope):
        authorize.side_effect = Exception("MismatchingStateError")

        response = self.callback()

        self.assertRedirects(
            response, "/sign-in.html?error=failed",
            fetch_redirect_response=False,
        )

    @patch("apps.accounts.views.oauth.quran.authorize_access_token")
    def test_wrong_issuer_is_denied(self, authorize, _scope):
        bad = token()
        bad["userinfo"]["iss"] = "https://other.test"
        authorize.return_value = bad

        response = self.callback()

        self.assertRedirects(
            response, "/sign-in.html?error=denied",
            fetch_redirect_response=False,
        )
