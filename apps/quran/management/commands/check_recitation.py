"""Shows what the reader's recitation player gets from Quran Foundation, so word timings and
reciters can be checked where the credentials are (e.g. on Railway):

    python manage.py check_recitation 36            # Alafasy, surah 36
    python manage.py check_recitation 36 --reciter 3
"""

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand

from apps.content import client
from apps.quran import recitation


class Command(BaseCommand):
    help = "Check Quran Foundation recitation audio and word timings for a surah."

    def add_arguments(self, parser):
        parser.add_argument("surah", type=int)
        parser.add_argument("--reciter", type=int, default=None)

    def handle(self, surah, reciter, **options):
        out = self.stdout.write
        if not client.is_configured():
            out(self.style.ERROR("QF_CLIENT_ID / QF_CLIENT_SECRET are not set: plain CDN audio only."))
            return
        reciter = reciter or settings.QF_RECITATION_ID
        for key in ("qf:reciters", f"qf:recitation:{reciter}:{surah}"):
            cache.delete(key)   # ask Quran Foundation afresh

        names = recitation.qf_reciters()
        out(f"Reciters from Quran Foundation: {len(names)}" + ("" if names else "  (none: refused or unreachable; see the warning above)"))
        for r in names[:8]:
            out(f"  {r['id']:>4}  {r['name']}" + (f" ({r['style']})" if r['style'] else ""))

        rows = recitation.qf_chapter(surah, reciter)
        timed = sum(1 for r in rows.values() if r["audio_segments"])
        out(f"\nRecitation {reciter}, surah {surah}: {len(rows)} ayah files, {timed} with word timings")
        for key in list(rows)[:2]:
            r = rows[key]
            out(f"  {key}  {r['audio_url']}")
            out(f"         timings: {r['audio_segments'][:4]}{' ...' if len(r['audio_segments']) > 4 else ''}")

        served = recitation.passage(surah, 1, 1, reciter)
        a = served["ayahs"][0] if served["ayahs"] else {}
        out(f"\nThe player gets for {surah}:1: {served['reciter']} from {a.get('source')}"
            f"{' (fallback)' if served['fallback'] else ''}, {len(a.get('segments') or [])} word timings")
        if not timed:
            out(self.style.WARNING("No word timings: words won't light up. If Quran Foundation refused, "
                                   "your client may need an audio scope (set QF_CONTENT_SCOPE)."))
