"""Private development URL configuration; not mounted in production URLs."""
from django.urls import path
from apps.tafsir.workbench import workbench

urlpatterns = [path('', workbench, name='workbench')]
