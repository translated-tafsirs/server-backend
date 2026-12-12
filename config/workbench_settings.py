"""Explicit opt-in settings for the loopback-only development workbench."""
from .settings import *  # noqa: F403

ROOT_URLCONF = 'config.workbench_urls'
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
DEBUG = False
WORKBENCH_ENABLED = True
# This isolated server uses plain HTTP on loopback, never deploy these settings.
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_NAME = 'workbench_csrftoken'
SESSION_COOKIE_NAME = 'workbench_sessionid'
