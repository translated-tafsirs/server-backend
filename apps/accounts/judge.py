"""TEMPORARY: username and password sign-in for the judges.

Remove after judging (this file, templates/accounts/judge_login.html,
test_judge_login.py, the URL in config/urls.py and JUDGE_LOGIN in settings).

- Works only while the JUDGE_LOGIN environment variable is "true"; otherwise
  the address is a normal 404.
- Linked from nowhere: /judge-login/.
- Any active account with a password can sign in (create them in the Django
  admin), except staff and superuser accounts, which use /admin/. Quran ID
  accounts have no usable password, so they cannot.
- A refused staff account gets the same answer as a wrong password, so the
  page doesn't reveal which accounts are staff.
- After 5 failed attempts for a username, or from one address, it waits 15
  minutes.
"""

from django.conf import settings
from django.contrib.auth import authenticate, login
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie

MAX_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60


def client_address(request):
    # Behind Railway's proxy the visitor's address is the first forwarded one
    if getattr(settings, "BEHIND_PROXY", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def failure_keys(request, username):
    return [
        f"judge-login:user:{username.lower()}",
        f"judge-login:addr:{client_address(request)}",
    ]


def locked(keys):
    return any((cache.get(key) or 0) >= MAX_FAILURES for key in keys)


def record_failure(keys):
    for key in keys:
        cache.set(key, (cache.get(key) or 0) + 1, LOCKOUT_SECONDS)


def safe_next(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return "/surahs.html"


@never_cache
@csrf_protect
@ensure_csrf_cookie
def judge_login(request):

    if not getattr(settings, "JUDGE_LOGIN", False):
        raise Http404

    error = ""
    username = ""

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        keys = failure_keys(request, username)

        if locked(keys):
            error = "Too many failed attempts. Please wait 15 minutes and try again."
        else:
            user = authenticate(request, username=username, password=password)
            if user is not None and user.is_active and not (user.is_staff or user.is_superuser):
                for key in keys:
                    cache.delete(key)
                login(request, user)
                return redirect(safe_next(request))
            record_failure(keys)
            error = "That username and password don't match an account."

    elif request.method != "GET":
        return render(request, "accounts/judge_login.html", {"error": "", "next": ""}, status=405)

    return render(
        request,
        "accounts/judge_login.html",
        {"error": error, "username": username, "next": safe_next(request)},
        status=429 if error.startswith("Too many") else 200,
    )
