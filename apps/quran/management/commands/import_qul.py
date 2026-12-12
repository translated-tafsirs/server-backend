"""Provides the Django management command for importing Quran and Tafsir
datasets from QUL into the application database.

With --language ar (the default) it imports an Arabic Tafsir source. With
another language it imports a translation of an already imported source,
read from a file in the same QUL format, as pending translations for review.

Delegates parsing, validation and persistence to the corpus ingestion
modules.
"""

from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_slug, URLValidator
from django.core.exceptions import ValidationError

from apps.quran.models import Ayah
from apps.quran.qul_import import DEFAULT_SURAHS, load_snapshot, load_translation
from apps.quran.services import describe_mismatches, find_conflicts, match_translation, persist_snapshot, persist_translation
from verification.languages import normalize_language


class Command(BaseCommand):
    help = ('Validate and import a QUL Tafsir JSON snapshot. Use --language to import '
            'a translation of an already imported Arabic source.')

    def add_arguments(self, parser):
        parser.add_argument('--quran', help='Quran JSON (Arabic imports only)')
        parser.add_argument('--tafsir', required=True)
        parser.add_argument('--surahs', default=str(DEFAULT_SURAHS))
        parser.add_argument('--source', required=True, help='Stable Tafsir source slug')
        parser.add_argument('--language', default='ar',
                            help='Language of the Tafsir file. Anything but ar imports a translation of --source')
        parser.add_argument('--name', default='', help='Display name (Arabic imports only)')
        parser.add_argument('--author', default='')
        parser.add_argument('--source-url', default='')
        parser.add_argument('--skip-mismatched', action='store_true',
                            help='Translations only: import the groups that match and skip the rest')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        try:
            validate_slug(options['source'])
            language = normalize_language(options['language'])
            if language == 'ar':
                self.import_arabic(options)
            else:
                self.import_translation(options, language)
        except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc

    def report_corrections(self, corrections):
        for line in corrections:
            self.stdout.write(f'Corrected (apps/quran/data/qul_corrections.json): {line}')

    def import_arabic(self, options):
        slug = options['source']
        if not options['quran'] or not options['name'].strip():
            raise ValueError('--quran and --name are required when importing an Arabic Tafsir.')
        if options['skip_mismatched']:
            raise ValueError('--skip-mismatched only applies to translations.')
        if len(slug) > 150 or len(options['name']) > 255 or len(options['author']) > 255:
            raise ValueError('Invalid source name, slug or author length.')
        if options['source_url']:
            URLValidator()(options['source_url'])
            if len(options['source_url']) > 500:
                raise ValueError('Source URL too long.')
        snapshot = load_snapshot(options['quran'], options['tafsir'], slug, options['surahs'])
        self.report_corrections(snapshot.corrections)
        self.stdout.write(f'Validated: {len(snapshot.surahs)} Surahs, {len(snapshot.verses)} Ayahs, '
            f'{len(snapshot.passages)} Tafsir entries, {sum(len(p.ayah_keys) for p in snapshot.passages)} links.')
        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS('Dry run complete. No content was written.'))
            return
        counts = persist_snapshot(snapshot, slug=slug, name=options['name'], author=options['author'], source_url=options['source_url'])
        self.stdout.write(self.style.SUCCESS(f'Import complete. Created: {counts}'))

    def import_translation(self, options, language):
        from apps.content.models import Language

        slug = options['source']
        ignored = [flag for flag, key in (('--quran', 'quran'), ('--name', 'name'), ('--author', 'author'),
                                          ('--source-url', 'source_url')) if options[key]]
        if ignored:
            self.stderr.write(self.style.WARNING(f'Ignored for translations: {", ".join(ignored)}.'))
        if not Language.objects.filter(code=language, is_active=True).exists():
            self.stderr.write(self.style.WARNING(
                f'{language} is not an active language in the admin, so the reader will not offer it yet.'))
        expected = {f'{s}:{a}' for s, a in Ayah.objects.values_list('surah_id', 'number')}
        if not expected:
            raise ValueError('No Quran text is imported. Import the Arabic Tafsir first.')
        snapshot = load_translation(options['tafsir'], expected)
        self.report_corrections(snapshot.corrections)
        matched, mismatched = match_translation(snapshot, slug=slug)
        self.stdout.write(f'Validated: {len(snapshot.passages)} {language} passages, '
                          f'{len(matched)} match {slug}, {len(mismatched)} do not.')
        if mismatched:
            note = describe_mismatches(mismatched)
            if not options['skip_mismatched']:
                raise ValueError(note + ' Use --skip-mismatched to import the rest.')
            self.stderr.write(self.style.WARNING(note + ' They will be skipped.'))
        conflicts = find_conflicts(matched, language)
        if conflicts:
            shown = ', '.join(conflicts[:10]) + (f' and {len(conflicts) - 10} more' if len(conflicts) > 10 else '')
            raise ValueError(f'{len(conflicts)} groups already have a different {language} translation: {shown}. '
                             'Changes go through review, not re-import.')
        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS('Dry run complete. No content was written.'))
            return
        counts = persist_translation(snapshot, slug=slug, language=language,
                                     skip_mismatched=options['skip_mismatched'])
        self.stdout.write(self.style.SUCCESS(f'Import complete. {counts}'))
