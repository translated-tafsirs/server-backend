"""Shows what the reader's recitation player gets from Quran Foundation, so word timings and
reciters can be checked where the credentials are (e.g. on Railway):

    python manage.py check_recitation 36            # Alafasy, surah 36
    python manage.py check_recitation 36 --reciter 3
    python manage.py check_recitation 36 --reciter c4    # a surah-file reciter (as on quran.com)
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
        parser.add_argument("--reciter", default=None, help="a reciter id from the list this prints")

    def handle(self, surah, reciter, **options):
        out = self.stdout.write
        if not client.is_configured():
            out(self.style.ERROR("QF_CLIENT_ID / QF_CLIENT_SECRET are not set: plain CDN audio only."))
            return
        reciter = str(reciter or settings.QF_RECITATION_ID)
        surah_file = reciter.startswith(recitation.CHAPTER_PREFIX)
        number = reciter[len(recitation.CHAPTER_PREFIX):] if surah_file else reciter
        for key in ("qf:reciters", "qf:chapter_reciters", f"qf:recitation:{number}:{surah}",
                    f"qf:surah_file:{number}:{surah}"):
            cache.delete(key)   # ask Quran Foundation afresh

        names = recitation.qf_reciters()
        out(f"Ayah-by-ayah reciters from Quran Foundation: {len(names)}"
            + ("" if names else "  (none: refused or unreachable; see the warning above)"))
        files = recitation.qf_chapter_reciters()
        out(f"Surah-file reciters from Quran Foundation: {len(files)}"
            + ("" if files else "  (none: refused or unreachable; see the warning above)"))
        offered = recitation.reciters()
        out(f"The player offers {len(offered)}:")
        for r in offered:
            out(f"  {r['id']:>5}  {r['name']}" + (f" ({r['style']})" if r['style'] else ""))

        if surah_file:
            if not number.isdigit():
                out(self.style.ERROR(f"No such reciter: {reciter}"))
                return
            rows = recitation.qf_surah_file(surah, int(number))
        elif number.isdigit():
            rows = recitation.qf_chapter(surah, int(number))
        else:
            out(self.style.ERROR(f"No such reciter: {reciter}"))
            return
        timed = sum(1 for r in rows.values() if r["audio_segments"])
        out(f"\nReciter {reciter}, surah {surah}: {len(rows)} ayahs, {timed} with word timings")
        for key in list(rows)[:2]:
            r = rows[key]
            span = f"  ({r['start_ms']}–{r['end_ms']} ms)" if r.get("start_ms") is not None else ""
            out(f"  {key}  {r['audio_url']}{span}")
            out(f"         timings: {r['audio_segments'][:4]}{' ...' if len(r['audio_segments']) > 4 else ''}")

        served = recitation.passage(surah, 1, 1, reciter)
        a = served["ayahs"][0] if served["ayahs"] else {}
        out(f"\nThe player gets for {surah}:1: {served['reciter']} from {a.get('source')}"
            f"{' (fallback)' if served['fallback'] else ''}, {len(a.get('segments') or [])} word timings")
        if not timed:
            out(self.style.WARNING("No word timings: words won't light up. If Quran Foundation refused, "
                                   "your client may need the content.audio.read scope."))
