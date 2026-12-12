"""Provides the Django management command for importing Quran and Tafsir
datasets from QUL into the application database.

Delegates parsing, validation and persistence to the corpus ingestion
modules.
"""

from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_slug, URLValidator
from django.core.exceptions import ValidationError

from apps.quran.qul_import import DEFAULT_SURAHS, load_snapshot
from apps.quran.services import persist_snapshot


class Command(BaseCommand):
    help = 'Validate and import a QUL Quran and Tafsir JSON snapshot.'

    def add_arguments(self, parser):
        parser.add_argument('--quran', required=True)
        parser.add_argument('--tafsir', required=True)
        parser.add_argument('--surahs', default=str(DEFAULT_SURAHS))
        parser.add_argument('--source', required=True, help='Stable Tafsir source slug')
        parser.add_argument('--name', required=True)
        parser.add_argument('--author', default='')
        parser.add_argument('--source-url', default='')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--allow-sparse', action='store_true', help='Record known QUL blank placeholders as unavailable; never translate them.')

    def handle(self, *args, **options):
        slug = options['source']
        try:
            validate_slug(slug)
            if len(slug) > 150 or not options['name'].strip() or len(options['name']) > 255 or len(options['author']) > 255:
                raise ValueError('Invalid source name, slug or author length.')
            if options['source_url']:
                URLValidator()(options['source_url'])
                if len(options['source_url']) > 500:
                    raise ValueError('Source URL too long.')
            snapshot = load_snapshot(options['quran'], options['tafsir'], slug, options['surahs'], allow_sparse=options['allow_sparse'])
            self.stdout.write(f'Validated: {len(snapshot.surahs)} Surahs, {len(snapshot.verses)} Ayahs, '
                f'{len(snapshot.passages)} Tafsir entries, {sum(len(p.ayah_keys) for p in snapshot.passages)} links.')
            if snapshot.unavailable:
                self.stdout.write(f'Unavailable source groups: {len(snapshot.unavailable)} (recorded, not translated).')
            if options['dry_run']:
                self.stdout.write(self.style.SUCCESS('Dry run complete. No content was written.'))
                return
            counts = persist_snapshot(snapshot, slug=slug, name=options['name'], author=options['author'], source_url=options['source_url'])
        except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f'Import complete. Created: {counts}'))
