"""Read-only inventory of QUL datasets, empty records and strict ingestion errors."""
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from apps.quran.qul_import import load_snapshot, read_json, readable_text


class Command(BaseCommand):
    help = 'Audit every Tafsir JSON without writing to the database; fail if any source is invalid.'

    def add_arguments(self, parser):
        parser.add_argument('--data-dir', type=Path, default=settings.BASE_DIR / 'data')
        parser.add_argument('--source', action='append', help='Filter by dataset stem; repeatable')
        parser.add_argument('--allow-sparse', action='store_true', help='Audit recognized QUL blank placeholders separately.')
        parser.add_argument('--check-chunks', action='store_true', help='Exercise actual pipeline chunker on every valid passage')

    def handle(self, *args, **options):
        directory = options['data_dir']
        files = sorted(directory.glob('tafsir-*.json'))
        if options['source']:
            available = {p.stem: p for p in files}
            unknown = set(options['source']) - available.keys()
            if unknown:
                raise CommandError(f'Unknown datasets: {sorted(unknown)}')
            files = [available[key] for key in dict.fromkeys(options['source'])]
        if not files:
            raise CommandError(f'No tafsir-*.json datasets found in {directory}')
        chunker = None
        if options['check_chunks']:
            try:
                from tafsir_flow.chunking import DocumentChunker
                from tafsir_flow.settings import TafsirFlowSettings
            except ImportError as exc:
                raise CommandError('Install requirements-translation.txt before chunk auditing.') from exc
            from apps.tafsir.services import SegmentInput, validate_segmentation
            cfg = TafsirFlowSettings.load(settings.BASE_DIR / 'translation_pipeline/config/pipeline.yaml')
            chunker = DocumentChunker(cfg.chunker)
        failures = []
        for path in files:
            try:
                records = read_json(path)
                missing = [key for key, row in records.items() if isinstance(row, dict)
                           and (not isinstance(row.get('text'), str) or not readable_text(row['text']))]
                self.stdout.write(f'{path.stem}: empty/non-readable={len(missing)}; examples={missing[:5]}')
                snapshot = load_snapshot(directory / 'imlaei-script-ayah-by-ayah.json', path, path.stem, allow_sparse=options['allow_sparse'])
                self.stdout.write(f'  PASS entries={len(snapshot.passages)} '
                                  f'links={sum(len(p.ayah_keys) for p in snapshot.passages)} '
                                  f'max_chars={max((len(p.text) for p in snapshot.passages), default=0)} '
                                  f'unavailable_groups={len(snapshot.unavailable)}')
                if chunker is not None:
                    errors = []
                    total_chunks = 0
                    for passage in snapshot.passages:
                        try:
                            chunks = chunker.split(passage.text)
                            validate_segmentation(passage.text, [SegmentInput(c) for c in chunks])
                            if any(len(c) > cfg.chunker.chunk_chars for c in chunks):
                                raise ValueError('Chunk exceeds configured budget')
                            total_chunks += len(chunks)
                        except (ValueError, RuntimeError) as exc:
                            errors.append((passage.group_key, str(exc)))
                    self.stdout.write(f'  Chunk audit: {total_chunks} valid chunks; {len(errors)} invalid passages; examples={errors[:5]}')
                    if errors:
                        raise ValueError('Canonical segmentation audit failed')
            except (OSError, ValueError, TypeError, KeyError) as exc:
                failures.append(path.stem)
                self.stdout.write(f'  FAIL {exc}')
        if failures:
            raise CommandError(f'{len(failures)} of {len(files)} datasets failed: {", ".join(failures)}')
