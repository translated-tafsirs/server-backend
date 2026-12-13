"""TEMPORARY: the judges' username and password sign-in (apps/accounts/judge.py).
Remove with it after judging."""

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

URL = "/judge-login/"


@override_settings(JUDGE_LOGIN=True)
class JudgeLoginTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.judge = User.objects.create_user(username="judge_one", password="a-long-judge-password")
        cls.quran = User.objects.create(username="quran_user", password=make_password(None))
        cls.inactive = User.objects.create_user(username="judge_off", password="a-long-judge-password", is_active=False)
        cls.staff = User.objects.create_user(username="judge_staff", password="a-long-judge-password", is_staff=True)
        cls.admin = User.objects.create_superuser(username="judge_admin", password="a-long-judge-password")

    def setUp(self):
        cache.clear()

    def post(self, username, password, client=None, **extra):
        return (client or self.client).post(URL, {"username": username, "password": password, **extra})

    def signed_in(self, client=None):
        return "_auth_user_id" in (client or self.client).session

    @override_settings(JUDGE_LOGIN=False)
    def test_off_by_default_is_a_404(self):
        self.assertEqual(self.client.get(URL).status_code, 404)
        self.assertEqual(self.post("judge_one", "a-long-judge-password").status_code, 404)
        self.assertFalse(self.signed_in())

    def test_form_shows(self):
        response = self.client.get(URL)
        self.assertContains(response, 'name="password"')
        self.assertContains(response, "noindex")

    def test_correct_password_signs_in_and_returns(self):
        response = self.post("judge_one", "a-long-judge-password", next="/review-queue.html")
        self.assertRedirects(response, "/review-queue.html", fetch_redirect_response=False)
        self.assertTrue(self.signed_in())
        self.assertEqual(self.client.get("/api/v1/accounts/me").json()["username"], "judge_one")

    def test_wrong_password_fails(self):
        response = self.post("judge_one", "nope")
        self.assertContains(response, "match an account")
        self.assertFalse(self.signed_in())

    def test_quran_id_and_inactive_accounts_cannot_sign_in(self):
        self.assertContains(self.post("quran_user", ""), "match an account")
        self.assertContains(self.post("judge_off", "a-long-judge-password"), "match an account")
        self.assertFalse(self.signed_in())

    def test_staff_and_admin_accounts_cannot_sign_in(self):
        # the same answer as a wrong password, and it counts as a failed attempt
        for name in ("judge_staff", "judge_admin"):
            with self.subTest(account=name):
                response = self.post(name, "a-long-judge-password")
                self.assertContains(response, "match an account")
                self.assertFalse(self.signed_in())
        # a normal account still works afterwards
        cache.clear()
        self.assertEqual(self.post("judge_one", "a-long-judge-password").status_code, 302)

    def test_locks_after_five_failures(self):
        for _ in range(5):
            self.post("judge_one", "wrong")
        response = self.post("judge_one", "a-long-judge-password")
        self.assertEqual(response.status_code, 429)
        self.assertFalse(self.signed_in())

    def test_locks_an_address_trying_many_usernames(self):
        for n in range(5):
            self.post(f"guess{n}", "wrong")
        self.assertEqual(self.post("judge_one", "a-long-judge-password").status_code, 429)

    def test_next_must_stay_on_the_site(self):
        response = self.post("judge_one", "a-long-judge-password", next="https://evil.example/x")
        self.assertRedirects(response, "/surahs.html", fetch_redirect_response=False)

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post("judge_one", "a-long-judge-password", client=client).status_code, 403)
        client.get(URL)
        token = client.cookies["csrftoken"].value
        response = self.post("judge_one", "a-long-judge-password", client=client, csrfmiddlewaretoken=token)
        self.assertEqual(response.status_code, 302)
