from django.urls import path

from . import views

urlpatterns = [
    path("", views.page, name="home"),
    path("<slug:name>.html", views.page, name="page"),
]
