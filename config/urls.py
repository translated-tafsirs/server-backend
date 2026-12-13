"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from apps.accounts.views import (
    quran_login,
    quran_callback,
)
from .api import api
from apps.accounts.judge import judge_login

urlpatterns = [

    path("admin/", admin.site.urls),

    # TEMPORARY: password sign-in for the judges; only with JUDGE_LOGIN=true
    path("judge-login/", judge_login, name="judge_login"),

    path(
        "auth/quran/login/",
        quran_login,
        name="quran_login",
    ),

    path(
        "auth/quran/callback/",
        quran_callback,
        name="quran_callback",
    ),

    path("api/v1/", api.urls),

    path("", include("frontend.urls")),
]

# Unknown addresses: the designed 404 page, or JSON under /api/ (frontend/views.py)
handler404 = "frontend.views.not_found"
