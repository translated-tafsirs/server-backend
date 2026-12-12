"""Persist a validated snapshot without changing already imported source content."""

"""Persists validated QUL corpus snapshots into the Django database.

Coordinates Quran and Tafsir ingestion while preserving existing source
content and relational integrity.
"""

from django.db import transaction

from apps.quran.models import Surah, Ayah
from apps.tafsir.models import TafsirSource, TafsirEntry, TafsirEntryAyah


@transaction.atomic
def persist_snapshot(snapshot, *, slug, name, author='', source_url=''):
    # Import is intended to run as a single administrative operation, not concurrently.
    existing_surahs = Surah.objects.in_bulk()
    new_surahs = []
    for key, row in snapshot.surahs.items():
        number = int(key)
        values = dict(name_arabic=row['name_arabic'], name_english=row['name_simple'], ayah_count=row['verses_count'])
        current = existing_surahs.get(number)
        if current is None:
            new_surahs.append(Surah(number=number, **values))
        elif current.ayah_count != values['ayah_count']:
            raise ValueError(f'Existing Surah {number} has a different verse count.')
    Surah.objects.bulk_create(new_surahs, batch_size=500)

    ayahs = {obj.verse_key: obj for obj in Ayah.objects.all()}
    new_ayahs = []
    for key, text in snapshot.verses.items():
        if key in ayahs:
            if ayahs[key].arabic_text != text:
                raise ValueError(f'Existing Quran text differs at {key}; refusing overwrite.')
        else:
            s, a = map(int, key.split(':'))
            new_ayahs.append(Ayah(surah_id=s, number=a, arabic_text=text))
    Ayah.objects.bulk_create(new_ayahs, batch_size=500)
    ayahs = {obj.verse_key: obj for obj in Ayah.objects.all()}

    source, _ = TafsirSource.objects.get_or_create(slug=slug, defaults={
        'name': name, 'author': author, 'language': 'ar', 'source_url': source_url,
        'metadata': {'provider': 'QUL', 'tafsir_sha256': snapshot.tafsir_sha256,
                     'quran_sha256': snapshot.quran_sha256, 'quran_script': 'imlaei'},
    })
    if source.language != 'ar':
        raise ValueError(f'Existing source {slug} is not Arabic.')
    old_hash = source.metadata.get('tafsir_sha256')
    if old_hash and old_hash != snapshot.tafsir_sha256:
        raise ValueError(f'Source {slug} already has a different snapshot; use an explicit revision workflow.')
    unavailable = {key: list(members) for key, members in snapshot.unavailable}
    if source.metadata.get('unavailable_groups', {}) != unavailable:
        if source.entries.exists() or 'unavailable_groups' in source.metadata:
            raise ValueError('Existing availability differs; use an explicit corpus revision workflow.')
    if unavailable:
        source.metadata = {**source.metadata, 'unavailable_groups': unavailable,
                           'availability_policy': 'qul-placeholder-v1'}
        source.save(update_fields=['metadata'])
    old_entries = {e.group_key: e for e in source.entries.all()}
    incoming_keys = {p.group_key for p in snapshot.passages}
    if set(old_entries) - incoming_keys:
        raise ValueError('Existing source contains groups absent from the import.')
    new_entries = []
    for passage in snapshot.passages:
        entry = old_entries.get(passage.group_key)
        if entry is None:
            new_entries.append(TafsirEntry(source=source, group_key=passage.group_key,
                source_arabic=passage.text, metadata={'source_html': passage.html}))
        elif entry.source_arabic != passage.text or entry.metadata.get('source_html') != passage.html:
            raise ValueError(f'Existing Tafsir differs at {passage.group_key}; refusing overwrite.')
    TafsirEntry.objects.bulk_create(new_entries, batch_size=200)
    entries = {e.group_key: e for e in source.entries.all()}
    existing_links = {}
    for link in TafsirEntryAyah.objects.filter(entry__source=source).select_related('ayah'):
        existing_links.setdefault(link.entry_id, {})[link.position] = link.ayah.verse_key
    new_links = []
    for passage in snapshot.passages:
        entry = entries[passage.group_key]
        expected = dict(enumerate(passage.ayah_keys, 1))
        current = existing_links.get(entry.pk, {})
        if any(expected.get(pos) != key for pos, key in current.items()):
            raise ValueError(f'Existing Ayah mapping differs at {passage.group_key}.')
        for position, key in expected.items():
            if position not in current:
                new_links.append(TafsirEntryAyah(entry=entry, ayah=ayahs[key], position=position))
    TafsirEntryAyah.objects.bulk_create(new_links, batch_size=500)
    return {'surahs': len(new_surahs), 'ayahs': len(new_ayahs), 'entries': len(new_entries), 'links': len(new_links)}
