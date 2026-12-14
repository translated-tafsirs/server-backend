"""The About page's video: a YouTube video given in ABOUT_VIDEO_URL.

Any usual YouTube link works (watch?v=, youtu.be/, /embed/, /shorts/, /live/,
with or without www. or m.), or the bare 11-character video ID. Anything else
gives None, and the page keeps its placeholder.
"""

import re
from urllib.parse import parse_qs, urlsplit

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
HOSTS = {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"}
PATHS = ("embed", "shorts", "live", "v")


def youtube_id(value):
    value = (value or "").strip()
    if VIDEO_ID.fullmatch(value):
        return value
    try:
        parts = urlsplit(value if "//" in value else "https://" + value)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower().removeprefix("www.")
    segments = [s for s in parts.path.split("/") if s]
    found = None
    if host == "youtu.be" and segments:
        found = segments[0]
    elif host in HOSTS:
        if segments == ["watch"]:
            found = (parse_qs(parts.query).get("v") or [None])[0]
        elif len(segments) >= 2 and segments[0] in PATHS:
            found = segments[1]
    return found if found and VIDEO_ID.fullmatch(found) else None
