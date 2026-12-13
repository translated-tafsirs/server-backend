"""Tests for languages and the Content API integration. The Content API
is mocked: no credentials or network access are needed.
"""

from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.quran.models import Surah

from . import client, services
from .models import Language

QF = {
    "QF_CLIENT_ID": "client-id",
    "QF_CLIENT_SECRET": "client-secret",
    "QF_AUTH_URL": "https://auth.test",
    "QF_API_URL": "https://api.test",
    "QF_CONTENT_SCOPE": "",
    "QF_CACHE_SECONDS": 60,
}

RESOURCES = {
    "translations": [
        {"id": 20, "name": "Saheeh International", "language_name": "english"},
        {"id": 115, "name": "Abubakar Gumi", "language_name": "hausa"},
        {"id": 32, "name": "Gumi (older)", "language_name": "hausa"},
    ]
}


def response(status=200, body=None, text=""):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = body or {}
    r.text = text
    return r


def verses_page(numbers, next_page):
    return {
        "verses": [
            {
                "verse_key": f"1:{n}",
                "verse_number": n,
                "text_uthmani": f"arabic {n}",
                "translations": [
                    {"text": f"Text {n}<sup foot_note=1>1</sup> <i>x</i>"}
                ],
            }
            for n in numbers
        ],
        "pagination": {"next_page": next_page},
    }


TOKEN = response(body={"access_token": "tok", "expires_in": 3600})


@override_settings(**QF)
class ClientTests(TestCase):

    def setUp(self):
        cache.clear()

    @override_settings(QF_CLIENT_ID="", QF_CLIENT_SECRET="")
    def test_not_configured(self):
        with self.assertRaises(client.ContentAPINotConfigured):
            client.get("/chapters")

    @patch("apps.content.client.requests")
    def test_sends_token_headers_and_caches_token(self, requests):
        requests.post.return_value = TOKEN
        requests.get.return_value = response(body={"ok": True})

        self.assertEqual(client.get("/chapters"), {"ok": True})
        client.get("/chapters")

        self.assertEqual(requests.post.call_count, 1)
        post = requests.post.call_args
        self.assertEqual(post.args[0], "https://auth.test/oauth2/token")
        self.assertEqual(post.kwargs["data"]["grant_type"], "client_credentials")
        self.assertEqual(post.kwargs["auth"], ("client-id", "client-secret"))

        get = requests.get.call_args
        self.assertEqual(get.args[0], "https://api.test/content/api/v4/chapters")
        self.assertEqual(get.kwargs["headers"]["x-auth-token"], "tok")
        self.assertEqual(get.kwargs["headers"]["x-client-id"], "client-id")

    @patch("apps.content.client.requests")
    def test_falls_back_to_granular_scope(self, requests):
        requests.post.side_effect = [
            response(400, text='{"error":"invalid_scope"}'),
            TOKEN,
        ]
        requests.get.return_value = response(body={})

        client.get("/chapters")

        scopes = [c.kwargs["data"]["scope"] for c in requests.post.call_args_list]
        self.assertEqual(scopes, ["content", client.GRANULAR_SCOPE])

    @patch("apps.content.client.requests")
    def test_retries_once_with_new_token_on_401(self, requests):
        requests.post.return_value = TOKEN
        requests.get.side_effect = [response(401), response(body={"a": 1})]

        self.assertEqual(client.get("/chapters"), {"a": 1})
        self.assertEqual(requests.post.call_count, 2)

    @patch("apps.content.client.requests")
    def test_upstream_error(self, requests):
        requests.post.return_value = TOKEN
        requests.get.return_value = response(500)

        with self.assertRaises(client.ContentAPIError):
            client.get("/chapters")


@override_settings(**QF)
class ServiceTests(TestCase):

    def setUp(self):
        cache.clear()

    def test_clean_translation(self):
        self.assertEqual(
            services.clean_translation(
                "Praise<sup foot_note=7>1</sup> to &quot;Allah&quot; <b>Lord</b>"
            ),
            'Praise to "Allah" Lord',
        )

    @patch("apps.content.services.client.get")
    def test_resolve_by_language_name_picks_lowest_id(self, get):
        get.return_value = RESOURCES
        hausa = Language.objects.get(code="ha")
        self.assertEqual(
            services.resolve_translation(hausa),
            {"id": 32, "name": "Gumi (older)"},
        )

    @patch("apps.content.services.client.get")
    def test_resolve_configured_id(self, get):
        get.return_value = RESOURCES
        english = Language.objects.get(code="en")
        self.assertEqual(
            services.resolve_translation(english),
            {"id": 20, "name": "Saheeh International"},
        )

    @patch("apps.content.services.client.get")
    def test_resolve_none_when_no_translation(self, get):
        get.return_value = RESOURCES
        self.assertIsNone(
            services.resolve_translation(Language.objects.get(code="ja"))
        )

    @patch("apps.content.services.client.get")
    def test_chapter_verses_follows_pages_and_caches(self, get):
        get.side_effect = [verses_page([1, 2], 2), verses_page([3], None)]

        verses = services.chapter_verses(1, 20)
        services.chapter_verses(1, 20)

        self.assertEqual(get.call_count, 2)
        self.assertEqual([v["number"] for v in verses], [1, 2, 3])
        self.assertEqual(verses[0]["translation"], "Text 1 x")
        self.assertEqual(get.call_args_list[0].args[1]["translations"], 20)


@override_settings(**QF)
class ApiTests(TestCase):

    def setUp(self):
        cache.clear()
        Surah.objects.create(
            number=1, name_arabic="الفاتحة", name_english="Al-Fatihah",
            ayah_count=3,
        )

    def test_languages_from_database(self):
        Language.objects.filter(code="ja").update(is_active=False)

        data = self.client.get("/api/v1/languages").json()

        codes = [l["code"] for l in data]
        self.assertEqual(codes, ["en", "ha", "sd", "sw", "zh"])
        sindhi = data[2]
        self.assertEqual(sindhi["direction"], "rtl")
        self.assertEqual(sindhi["native_name"], "سنڌي")
        self.assertEqual(sindhi["translated_entries"], 0)

    def test_language_code_is_normalised(self):
        language = Language.objects.create(code="ZH-hant", name="Chinese (Traditional)")
        self.assertEqual(language.code, "zh-Hant")

    @patch("apps.quran.recitation.qul_index", return_value={})
    @patch("apps.content.services.client.get")
    def test_chapter_verses_range(self, get, _index):
        get.side_effect = [RESOURCES, verses_page([1, 2, 3], None)]

        r = self.client.get(
            "/api/v1/content/chapters/1/verses?language=en&from_ayah=2&to_ayah=3"
        )

        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["translation"], {"id": 20, "name": "Saheeh International"})
        self.assertEqual([v["verse_key"] for v in body["verses"]], ["1:2", "1:3"])
        self.assertEqual([v["audio_url"] for v in body["verses"]], [
            "https://cdn.islamic.network/quran/audio/128/ar.alafasy/2.mp3",
            "https://cdn.islamic.network/quran/audio/128/ar.alafasy/3.mp3",
        ])

    @patch("apps.quran.recitation.qul_index", return_value={"1:1": {
        "audio_url": "https://example.test/qul.mp3", "audio_segments": [[1, 0, 300]],
        "audio_source": "qul"}})
    @patch("apps.content.services.client.get")
    def test_qul_timings(self, get, _index):
        get.side_effect = [RESOURCES, verses_page([1], None)]
        response = self.client.get("/api/v1/content/chapters/1/verses?language=en")
        self.assertEqual(response.status_code, 200)
        verse = response.json()["verses"][0]
        self.assertEqual(verse["audio_url"], "https://example.test/qul.mp3")
        self.assertEqual(verse["audio_segments"], [[1, 0, 300]])
        self.assertEqual(verse["audio_source"], "qul")

    def test_unknown_language_and_chapter(self):
        self.assertEqual(
            self.client.get("/api/v1/content/chapters/1/verses?language=xx").status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/v1/content/chapters/115/verses").status_code,
            404,
        )

    @override_settings(QF_CLIENT_ID="", QF_CLIENT_SECRET="")
    def test_not_configured_is_503(self):
        r = self.client.get("/api/v1/content/chapters/1/verses")
        self.assertEqual(r.status_code, 503)

    @patch("apps.content.services.client.get")
    def test_upstream_failure_is_502(self, get):
        get.side_effect = client.ContentAPIError("down")
        r = self.client.get("/api/v1/content/chapters/1/verses?language=ha")
        self.assertEqual(r.status_code, 502)


@override_settings(**QF)
class FirstVerseTests(TestCase):

    def setUp(self):
        cache.clear()

    @patch("apps.quran.recitation.qul_index", return_value={})
    @patch("apps.content.services.client.get")
    def test_one_call_and_cached(self, get, _index):
        get.side_effect = [RESOURCES, verses_page([1], 2)]

        for _ in range(2):
            r = self.client.get("/api/v1/content/chapters/1/first-verse?language=en")
            self.assertEqual(r.status_code, 200)

        body = r.json()
        self.assertEqual(body["verses"], [{"verse_key": "1:1", "number": 1, "text_uthmani": "arabic 1",
                                           "translation": "Text 1 x",
                                           "audio_url": "https://cdn.islamic.network/quran/audio/128/ar.alafasy/1.mp3",
                                           "audio_segments": [], "audio_source": "alquran_cloud"}])
        self.assertEqual(body["translation"]["name"], "Saheeh International")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[1].args[1]["per_page"], 1)

    @patch("apps.content.services.client.get")
    def test_uses_a_cached_chapter(self, get):
        get.side_effect = [verses_page([1, 2], None)]
        services.chapter_verses(1, 20)
        self.assertEqual(services.first_verse(1, 20)["verse_key"], "1:1")
        self.assertEqual(get.call_count, 1)

    def test_unknown_chapter_and_language(self):
        self.assertEqual(self.client.get("/api/v1/content/chapters/0/first-verse").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/content/chapters/1/first-verse?language=xx").status_code, 404)

    @patch("apps.content.services.client.get")
    def test_upstream_failure_is_502(self, get):
        get.side_effect = client.ContentAPIError("down")
        r = self.client.get("/api/v1/content/chapters/1/first-verse?language=ha")
        self.assertEqual(r.status_code, 502)
